"""Optional Gemini enrichment for the deterministic extraction result."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from cv_extraction.contract.schema import TOP_LEVEL, normalize_payload, preserve_placeholders, validate_payload
from src.common.key_rotator import get_global_rotator


SCHEMA_RULES = """
Return exactly these top-level keys and no others:
document_id, extraction_metadata, candidate_profile, education, work_experience,
projects, skills, certifications, awards, publications, evidence, uncertain_fields.

Required JSON shape:
{
  "document_id": "string",
  "candidate_profile": {"target_role": {"value": null, "confidence": 0.0, "inferred": false, "evidence_ids": []}, "total_years_experience": {"value": null, "derived": false, "basis": null, "evidence_ids": []}},
  "education": [{"id": "", "degree": null, "major": null, "start_year": null, "end_year": null, "gpa": null, "evidence_ids": []}],
  "work_experience": [{"id": "", "role": null, "start_date": null, "end_date": null, "is_current": false, "date_precision": "unknown", "employment_type": null, "responsibilities": [], "evidence_ids": []}],
  "projects": [{"id": "", "source_type": "work", "work_experience_id": "", "label": null, "role": null, "overview": null, "domains": [], "start_date": null, "end_date": null, "is_current": false, "date_precision": "unknown", "team_size": null, "technologies": [], "responsibilities": [], "evidence_ids": []}],
  "skills": {"technical_skills": [], "tools": [], "languages": [{"language": "", "proficiency": null, "cefr": null, "score": null, "evidence_ids": []}]},
  "certifications": [], "awards": [], "publications": [], "evidence": [],
  "extraction_metadata": {"anonymized_input": true, "extracted_at": "", "reader": "", "llm_enriched": true},
  "uncertain_fields": [{"path": "", "confidence": 0.0, "reason_code": "", "note": "", "scoring_allowed": false, "evidence_ids": []}]
}

Extraction rules:
- The input is already anonymized. Never recover, guess, copy, or replace PII or
  anonymization tags. Do not return contact, company, institution, client, profile
  link, or a placeholder such as [SCHOOL] or [ORGANIZATION] in any field.
- Extract only evidence present in the CV text. Missing values are null, [] or
  "Not specified"; never invent a company, school, date, language, score, project,
  GPA, certification, or job title.
- Keep every distinct supported item. Put every project in root projects[]. Use
  source_type=work and a valid work_experience_id for company-work projects; use
  source_type=personal and work_experience_id=null for capstones and personal work.
- candidate_profile.target_role is an object. Set inferred=true and add an uncertain
  field when the role is inferred from skills or responsibilities rather than stated.
  total_years_experience must be calculated only from dated work entries; set derived=true.
- technical_skills are capabilities and methods; tools are named software, frameworks,
  databases, platforms, or standards. Each item must use name, canonical_name and
  evidence_ids. Never put equipment, salary, location, benefits, personality, or
  generic duties in tools.
- Each languages item must use language, proficiency, cefr, score and evidence_ids.
  Preserve an explicitly stated proficiency such as "Intermediate" or "Advanced"
  in proficiency. Set cefr only when the source explicitly gives a CEFR level; do
  not invent a CEFR conversion or a test score.
- awards and publications are allowed only when explicit and non-identifying. Do not
  return summary, domain_knowledge, soft_skills, activities, contact or links.
- Each work experience and project must preserve dates as YYYY or YYYY-MM. For
  Present/current/ongoing set is_current=true and end_date=null. Never use a year as GPA.
- Education has degree, major, start_year, end_year, GPA and evidence_ids; never
  institution. GPA values must come from an explicit GPA/score statement.
- uncertain_fields is required for inferred role, estimated experience, ambiguous dates,
  low-confidence OCR, or any value that cannot be directly supported. Use path,
  confidence, reason_code, note, scoring_allowed and evidence_ids.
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
