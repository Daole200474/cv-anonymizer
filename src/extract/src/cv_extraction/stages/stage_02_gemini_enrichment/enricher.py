"""Optional Gemini enrichment for the deterministic extraction result."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from cv_extraction.schema import TOP_LEVEL, normalize_payload, preserve_placeholders, validate_payload
from src.common.key_rotator import get_global_rotator


SCHEMA_RULES = """
Return exactly these top-level keys and no others:
document_id, schema_version, candidate_profile, contact, skills, work_experience,
personal_projects, education, certifications, extraction_metadata, uncertain_fields.

Required JSON shape:
{
  "document_id": "string", "schema_version": "1.0",
  "candidate_profile": {"target_role": {"value": "string", "confidence": 0.0, "inferred": true, "note": "string"}, "total_years_experience": {"value": 0.0, "derived": true}},
  "contact": {"name": null, "email": null, "phone": null, "location": null},
  "skills": {"technical_skills": [], "tools": [], "languages": [{"language": "", "proficiency": null, "scale": null, "evidence": null}]},
  "work_experience": [{"id": "exp-1", "company": null, "role": null, "start_date": null, "end_date": null, "date_granularity": null, "is_current": false, "employment_type": null, "responsibilities": [{"lang": "", "text": ""}], "projects": [{"id": "", "name": "", "role": null, "start_date": null, "end_date": null, "team_size": null, "technologies": [], "responsibilities": [{"lang": "", "text": ""}]}]}],
  "personal_projects": [{"id": "", "name": "", "role": null, "start_date": null, "end_date": null, "team_size": null, "technologies": [], "responsibilities": [{"lang": "", "text": ""}]}],
  "education": [{"institution": null, "degree": null, "major": null, "start_year": null, "end_year": null, "gpa": {"value": 0.0, "scale": null}}],
  "certifications": [{"name": "", "issuer": null, "year": null, "score": null}],
  "extraction_metadata": {"anonymized_input": true, "source_languages": [], "extracted_at": "", "llm_enriched": true},
  "uncertain_fields": [{"field": "", "confidence": 0.0, "note": ""}]
}

Extraction rules:
- The input is already anonymized. Never recover, guess, or replace PII. Preserve tags
  exactly. Canonical tags are [FULL_NAME], [EMAIL], [+84_PHONE], [SCHOOL], and
  [ORGANIZATION]. If several occurrences of one entity type must be distinguished,
  numbered variants such as [ORGANIZATION_1] are allowed and must be documented in
  uncertain_fields; never invent a real identity.
- Extract only evidence present in the CV text. Missing values are null, [] or
  "Not specified"; never invent a company, school, date, language, score, project,
  GPA, certification, or job title.
- Keep every distinct supported item; do not summarize a list into one item and do
  not drop projects nested under a work experience.
- candidate_profile.target_role is an object. Set inferred=true and add an uncertain
  field when the role is inferred from skills or responsibilities rather than stated.
  total_years_experience must be calculated only from dated work entries; set derived=true.
- technical_skills are capabilities and methods; tools are named software, frameworks,
  databases, platforms, or standards. Never put equipment (laptop), salary, location,
  benefits, personality, or generic duties in tools.
- Do not return summary, domain_knowledge, soft_skills, awards, activities, or contact.links;
  they are outside the scoring contract. languages must be objects and proficiency must be
  null unless explicitly supported.
- Each work experience and project must preserve dates as YYYY or YYYY-MM. For
  Present/current/ongoing set is_current=true and end_date=null. Never use a year as GPA.
- Each education item has institution, degree, major, start_year, end_year, and GPA
  object or null. GPA values must come from an explicit GPA/score statement.
- Keep certifications and projects as arrays of objects. Do not
  move a work project into personal_projects unless the CV labels it as personal.
- uncertain_fields is required for inferred role, estimated experience, ambiguous dates,
  low-confidence OCR, or any value that cannot be directly supported. Use confidence
  between 0 and 1 and explain the reason.
- Before returning JSON, check every non-empty value against the source text or an exact
  deterministic derivation from it. Return JSON only, with no Markdown fences or commentary.
""".strip()


def _json_from_text(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        # Some providers prepend a short sentence despite responseMimeType.
        # Recover only the outer JSON object; never evaluate arbitrary text.
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise
        value = json.loads(text[start : end + 1])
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


def enrich_payload(payload: dict[str, Any], source_text: str, *, deterministic_evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ask Gemini to improve fields while preserving the existing JSON contract."""
    rotator = get_global_rotator()
    if not rotator.has_keys():
        raise RuntimeError("No LLM API keys set; configure LLM_API_KEYS in .env")
    model = os.getenv("LLM_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-2.0-flash"
    fallback_models = [
        item.strip()
        for item in (
            os.getenv("LLM_FALLBACK_MODELS") or "gemini-2.0-flash-lite,gemini-1.5-flash"
        ).split(",")
        if item.strip() and item.strip() != model
    ]
    prompt = (
        "You are a deterministic CV extraction engine. Return ONLY one valid JSON object.\n\n"
        f"{SCHEMA_RULES}\n\n"
        "Use the deterministic coordinate evidence as the primary section assignment. The baseline"
        " JSON is only a schema draft. Correct it from the CV text, but do not delete supported"
        " evidence just because a section is difficult to read.\n\n"
        f"BASELINE JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
        f"DETERMINISTIC COORDINATE EVIDENCE:\n{json.dumps(deterministic_evidence or {}, ensure_ascii=False)}\n\n"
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
    retry_attempts = max(int(os.getenv("LLM_RETRY_ATTEMPTS", "4")), rotator.total_keys)
    for candidate_model in [model, *fallback_models]:
        candidate_model_name = candidate_model.strip().lower()
        for attempt in range(retry_attempts):
            active_key = rotator.get_current_key()
            request = urllib.request.Request(
                f"{base_url}/models/{candidate_model_name}:generateContent?key={active_key}",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    response_data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                details = exc.read().decode("utf-8", errors="replace")[:1000]
                last_error = RuntimeError(f"Gemini HTTP {exc.code}: {details}")
                if exc.code == 429 or (exc.code == 403 and "quota" in details.lower()):
                    rotator.rotate_on_quota_exceeded(active_key)
                elif exc.code not in {500, 503}:
                    raise last_error from exc
                if attempt < retry_attempts - 1:
                    time.sleep(min(8, 2 ** attempt))
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = RuntimeError(
                    f"Gemini request timed out/failed after {timeout:g}s: {exc}"
                )
                if attempt < retry_attempts - 1:
                    time.sleep(min(8, 2 ** attempt))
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
