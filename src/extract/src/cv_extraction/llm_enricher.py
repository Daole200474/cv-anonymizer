"""Optional Gemini enrichment for the deterministic extraction result."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from .schema import TOP_LEVEL, normalize_payload, preserve_placeholders, validate_payload


SCHEMA_RULES = """
Return exactly these top-level keys and no others:
document_id, schema_version, candidate_profile, contact, skills, work_experience,
personal_projects, education, certifications, awards, activities, extraction_metadata,
uncertain_fields.

Rules:
- The input is already anonymized. Never recover, guess, or replace PII. Preserve tags
  exactly, including [NAME], [EMAIL], [+84_PHONE], [SCHOOL], and [ORGANIZATION_1].
- Extract only evidence present in the CV text. Missing values are null, [] or
  "Not specified"; never invent a company, school, date, language, score, or project.
- candidate_profile.target_role is an object with value, confidence, inferred, and note.
  candidate_profile.total_years_experience is an object with numeric value and derived.
- skills.technical_skills contains capabilities; skills.tools contains named tools,
  frameworks, databases, or platforms; skills.domain_knowledge contains domains;
  skills.soft_skills contains behaviors; skills.languages contains language objects.
  Do not put equipment, salary, location, or benefits in skills.tools.
- Each work_experience item has company, role, start_date, end_date, is_current,
  responsibilities, and projects. Dates must be YYYY or YYYY-MM. For Present/current,
  set is_current=true and end_date=null.
- Each education item has institution, degree, major, start_year, end_year, and gpa.
  GPA is null or {"value": number, "scale": number|null}; never convert a year into GPA.
- Keep certifications, awards, activities, and personal_projects as arrays of objects.
- uncertain_fields is an array of objects with field, confidence, and note whenever a
  value is inferred, ambiguous, or only partially supported.
""".strip()


def _json_from_text(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("LLM response must be a JSON object")
    return value


def _merge_evidence(baseline: dict[str, Any], model: dict[str, Any]) -> dict[str, Any]:
    """Merge model output without allowing an empty/partial response to erase evidence."""
    merged = dict(baseline)
    for key, value in model.items():
        previous = baseline.get(key)
        if isinstance(previous, dict) and isinstance(value, dict):
            nested = dict(previous)
            for child, child_value in value.items():
                if child_value not in (None, "", [], {}):
                    nested[child] = child_value
            merged[key] = nested
        elif value not in (None, "", [], {}):
            merged[key] = value
    return merged


def enrich_payload(payload: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Ask Gemini to improve fields while preserving the existing JSON contract."""
    api_key = os.getenv("LLM_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set")
    model = os.getenv("LLM_MODEL", "gemini-3.6-flash")
    fallback_models = [
        item.strip()
        for item in os.getenv("LLM_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.7-flash,gemini-3.8-flash").split(",")
        if item.strip() and item.strip() != model
    ]
    prompt = (
        "You are a deterministic CV extraction engine. Return ONLY one valid JSON object.\n\n"
        f"{SCHEMA_RULES}\n\n"
        "Use the baseline only as a candidate draft: correct it from the CV text, but do not"
        " delete a supported baseline value just because a section is difficult to read.\n\n"
        f"BASELINE JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
        f"CV TEXT:\n{source_text}"
    )
    body = json.dumps({
        "systemInstruction": {
            "parts": [{"text": "You are a careful CV information extraction engine."}]
        },
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")
    base_url = os.getenv(
        "LLM_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "300"))
    last_error: Exception | None = None
    response_data: dict[str, Any] | None = None
    selected_model = model
    retry_attempts = max(1, int(os.getenv("LLM_RETRY_ATTEMPTS", "4")))
    for candidate_model in [model, *fallback_models]:
        request = urllib.request.Request(
            f"{base_url}/models/{candidate_model}:generateContent?key={api_key}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(retry_attempts):
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    response_data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                details = exc.read().decode("utf-8", errors="replace")[:1000]
                last_error = RuntimeError(f"Gemini HTTP {exc.code}: {details}")
                if exc.code not in {429, 500, 503}:
                    raise last_error from exc
                if attempt < retry_attempts - 1:
                    time.sleep(2 ** attempt)
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = RuntimeError(
                    f"Gemini request timed out/failed after {timeout:g}s: {exc}"
                )
                if attempt < retry_attempts - 1:
                    time.sleep(2 ** attempt)
        if response_data is not None:
            selected_model = candidate_model
            break
    if response_data is None:
        raise last_error or RuntimeError("Gemini request failed")
    parts = response_data["candidates"][0]["content"]["parts"]
    content = "\n".join(str(part.get("text", "")) for part in parts)
    enriched = _json_from_text(content)
    enriched = {key: value for key, value in enriched.items() if key in TOP_LEVEL or key == "extracted_at"}
    # Fill omitted keys from the deterministic baseline, while allowing an explicit
    # empty list/null from the model to mean that the source has no such evidence.
    merged = _merge_evidence(payload, enriched)
    merged["document_id"] = payload.get("document_id")
    merged["extracted_at"] = payload.get("extracted_at")
    normalized = normalize_payload(merged, document_id=str(payload.get("document_id")), anonymized_input=True)
    normalized = preserve_placeholders(normalized, source_text)
    errors = validate_payload(normalized, source_text)
    if errors:
        raise RuntimeError(f"LLM extraction validation failed: {'; '.join(errors)}")
    normalized["extraction_metadata"]["llm_enriched"] = True
    normalized["extraction_metadata"]["llm_model"] = selected_model
    return normalized
