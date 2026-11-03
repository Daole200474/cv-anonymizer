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
    if not isinstance(result.get("candidate_profile"), dict):
        result["candidate_profile"] = {}
    result["candidate_profile"].setdefault("summary", "")
    result["candidate_profile"].setdefault("target_role", {"value": "Not specified", "confidence": 0.0, "inferred": True, "note": "Not found in input"})
    result["candidate_profile"].setdefault("total_years_experience", {"value": 0, "derived": True})
    if not isinstance(result.get("contact"), dict):
        result["contact"] = {}
    result["contact"].setdefault("name", "[NAME]")
    result["contact"].setdefault("email", None)
    result["contact"].setdefault("phone", None)
    result["contact"].setdefault("location", None)
    result["contact"].setdefault("links", {"github": None, "linkedin": None, "portfolio": None})
    if not isinstance(result.get("extraction_metadata"), dict):
        result["extraction_metadata"] = {}
    result["extraction_metadata"].setdefault("anonymized_input", anonymized_input)
    result["extraction_metadata"].setdefault("source_languages", ["vi", "en"])
    if extracted_at:
        result["extraction_metadata"].setdefault("extracted_at", extracted_at)
    if not isinstance(result.get("uncertain_fields"), list):
        result["uncertain_fields"] = []
    for collection in ("activities", "awards", "certifications", "education", "personal_projects", "work_experience"):
        if not isinstance(result.get(collection), list):
            result[collection] = []
    if not isinstance(result.get("skills"), dict):
        result["skills"] = {}
    skills = result["skills"]
    skills.setdefault("domain_knowledge", [])
    skills.setdefault("soft_skills", [])
    skills.setdefault("languages", [])
    skills.setdefault("technical_skills", [])
    skills.setdefault("tools", skills.pop("tools_and_frameworks", []))
    if not isinstance(skills.get("tools"), list):
        skills["tools"] = [str(skills["tools"])] if skills["tools"] else []
    result["skills"] = skills
    profile = result["candidate_profile"]
    if isinstance(profile, dict):
        role = profile.get("target_role")
        if isinstance(role, str):
            profile["target_role"] = {"value": role, "confidence": 0.7, "inferred": True}
        profile.setdefault("summary", "")
        years = profile.get("total_years_experience")
        if isinstance(years, (int, float)):
            profile["total_years_experience"] = {"value": years, "derived": True}
        elif years is None:
            profile["total_years_experience"] = {"value": 0, "derived": True}
    for item in result["work_experience"]:
        if not isinstance(item, dict):
            continue
        for key in ("start_date", "end_date"):
            value = item.get(key)
            if isinstance(value, str):
                value = value.strip()
                if value.casefold() in {"present", "current", "now", "ongoing", "hiện nay"}:
                    item[key] = None
                    item["is_current"] = True
                elif re.fullmatch(r"\d{4}/\d{2}", value):
                    item[key] = value.replace("/", "-")
                elif re.fullmatch(r"\d{4}-\d", value):
                    item[key] = value[:5] + "0" + value[-1]
        if item.get("is_current"):
            item["end_date"] = None
        item.setdefault("responsibilities", [])
        item.setdefault("projects", [])
    for item in result["education"]:
        if not isinstance(item, dict):
            continue
        gpa = item.get("gpa")
        if isinstance(gpa, (int, float)):
            item["gpa"] = {"value": gpa, "scale": None}
        item.setdefault("gpa", None)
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
    organization_tags = re.findall(r"\[ORGANIZATION(?:_\d+)?\]", source_text)
    if organization_tags and result.get("work_experience"):
        for index, item in enumerate(result["work_experience"]):
            if isinstance(item, dict):
                item["company"] = organization_tags[min(index, len(organization_tags) - 1)]
    serialized = json.dumps(result, ensure_ascii=False)
    uncertain = result.setdefault("uncertain_fields", [])
    for placeholder in sorted(set(re.findall(r"\[[A-Z0-9_+ -]+\]", source_text))):
        if placeholder not in serialized:
            uncertain.append({
                "field": "source_placeholder",
                "confidence": 1.0,
                "note": f"Placeholder preserved without a matching schema field: {placeholder}",
            })
    return result
