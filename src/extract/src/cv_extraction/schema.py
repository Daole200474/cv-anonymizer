"""Schema v1.0 helpers and rule validation for extracted CV JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DATE_RE = re.compile(r"^(?:\d{4}|\d{4}-\d{2})$")
TOP_LEVEL = {
    "activities", "awards", "candidate_profile", "certifications", "contact",
    "document_id", "education", "extraction_metadata", "personal_projects",
    "schema_version", "skills", "uncertain_fields", "work_experience",
}


def sample_schema() -> dict[str, Any]:
    return json.loads((Path(__file__).with_name("extracted_cv_sample.json")).read_text(encoding="utf-8"))


def normalize_payload(payload: dict[str, Any], *, document_id: str, anonymized_input: bool = True) -> dict[str, Any]:
    """Adapt the deterministic extractor output to the committed v1.0 contract."""
    result = dict(payload)
    extracted_at = result.pop("extracted_at", None)
    result["document_id"] = document_id
    result["schema_version"] = "1.0"
    result.setdefault("candidate_profile", {"summary": "", "target_role": {"value": "Not specified", "confidence": 0.0, "inferred": True, "note": "Not found in input"}, "total_years_experience": {"value": 0, "derived": True}})
    result.setdefault("contact", {"name": "[NAME]", "email": None, "phone": None, "location": None, "links": {"github": None, "linkedin": None, "portfolio": None}})
    result.setdefault("extraction_metadata", {"anonymized_input": anonymized_input, "source_languages": ["vi", "en"]})
    if extracted_at:
        result["extraction_metadata"].setdefault("extracted_at", extracted_at)
    result.setdefault("uncertain_fields", [])
    result.setdefault("activities", [])
    result.setdefault("awards", [])
    result.setdefault("certifications", [])
    result.setdefault("education", [])
    result.setdefault("personal_projects", [])
    result.setdefault("work_experience", [])
    skills = result.setdefault("skills", {})
    skills.setdefault("domain_knowledge", [])
    skills.setdefault("soft_skills", [])
    skills.setdefault("languages", [])
    skills.setdefault("technical_skills", [])
    skills.setdefault("tools", skills.pop("tools_and_frameworks", []))
    return result


def validate_payload(payload: dict[str, Any], source_text: str = "") -> list[str]:
    errors: list[str] = []
    missing = TOP_LEVEL - set(payload)
    extra = set(payload) - TOP_LEVEL
    if missing:
        errors.append(f"missing_top_level={','.join(sorted(missing))}")
    if extra:
        errors.append(f"unexpected_top_level={','.join(sorted(extra))}")
    if payload.get("schema_version") != "1.0":
        errors.append("schema_version_must_be_1.0")
    for collection in ("activities", "awards", "certifications", "education", "personal_projects", "work_experience", "uncertain_fields"):
        if not isinstance(payload.get(collection), list):
            errors.append(f"{collection}_must_be_array")
    for item in payload.get("education", []):
        gpa = item.get("gpa") if isinstance(item, dict) else None
        if gpa is not None and (not isinstance(gpa, dict) or not isinstance(gpa.get("value"), (int, float))):
            errors.append("education_gpa_must_be_object")
        for key in ("start_year", "end_year"):
            if isinstance(item, dict) and item.get(key) is not None and not re.fullmatch(r"\d{4}", str(item[key])):
                errors.append(f"education_{key}_must_be_year")
    for item in payload.get("work_experience", []):
        if not isinstance(item, dict):
            errors.append("work_experience_item_must_be_object")
            continue
        for key in ("start_date", "end_date"):
            value = item.get(key)
            if value not in (None, "Not specified") and not DATE_RE.fullmatch(str(value)):
                errors.append(f"work_experience_{key}_invalid_date")
        if item.get("is_current") and item.get("end_date") is not None:
            errors.append("current_experience_end_date_must_be_null")
    if source_text:
        placeholders = set(re.findall(r"\[[A-Z0-9_+ -]+\]", source_text))
        serialized = json.dumps(payload, ensure_ascii=False)
        for value in placeholders:
            if value not in serialized:
                errors.append(f"placeholder_not_preserved={value}")
    return errors


def preserve_placeholders(payload: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Keep anonymization tags visible in the corresponding schema fields."""
    result = payload
    contact = result.setdefault("contact", {})
    if "[FULL_NAME]" in source_text:
        contact["name"] = "[FULL_NAME]"
    if "[EMAIL]" in source_text:
        contact["email"] = "[EMAIL]"
    if "[+84_PHONE]" in source_text:
        contact["phone"] = "[+84_PHONE]"
    if "[SCHOOL]" in source_text and result.get("education"):
        result["education"][0]["institution"] = "[SCHOOL]"
    if "[ORGANIZATION_1]" in source_text and result.get("work_experience"):
        result["work_experience"][0]["company"] = "[ORGANIZATION_1]"
    return result
