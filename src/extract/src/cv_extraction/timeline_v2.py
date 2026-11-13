"""Canonical CV extraction contract.

The deterministic extractor may still produce an internal legacy shape. This
module is the single boundary that converts that data into the public runtime
contract consumed by scoring and UI code.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid5, NAMESPACE_OID


TOP_LEVEL = {
    "document_id", "extraction_metadata", "candidate_profile",
    "contact", "education", "work_experience", "personal_projects", "skills",
    "certifications", "uncertain_fields",
}


def _items(value: object) -> list[object]:
    return value if isinstance(value, list) else ([] if value is None else [value])


def _text_list(value: object) -> list[str]:
    return [str(item).strip() for item in _items(value) if str(item).strip()]


def _date(value: object) -> str | None:
    text = str(value or "").strip().replace("/", "-")
    if not text or text.casefold() in {"present", "current", "now", "ongoing", "hiện nay", "not specified"}:
        return None
    if len(text) == 6 and text[4] == "-":
        text = text[:5] + "0" + text[-1]
    return text if len(text) in {4, 7} and text[:4].isdigit() else None


def _responsibilities(value: object) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for item in _items(value):
        if isinstance(item, dict):
            text, lang = str(item.get("text") or "").strip(), str(item.get("lang") or "").strip()
        else:
            text, lang = str(item).strip(), ""
        if text:
            result.append({"text": text, "lang": lang})
    return result


def _opaque_id(value: object) -> str:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return str(uuid5(NAMESPACE_OID, str(value or "anonymous-cv")))


def _work_entries(value: object) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for index, raw in enumerate(_items(value), start=1):
        item = raw if isinstance(raw, dict) else {}
        projects = [project for project in _items(item.get("projects")) if isinstance(project, dict)]
        base = {
            "id": str(item.get("id") or f"exp-{index}"),
            "company": item.get("company") if item.get("company") not in {"", "Not specified"} else None,
            "role": item.get("role") if item.get("role") not in {"", "Not specified"} else None,
            "start_date": _date(item.get("start_date")),
            "end_date": _date(item.get("end_date")),
            "is_current": bool(item.get("is_current")),
            "employment_type": item.get("employment_type") if item.get("employment_type") not in {"", "Not specified"} else None,
            "team_size": item.get("team_size") if isinstance(item.get("team_size"), int) else None,
            "technologies": _text_list(item.get("technologies")),
            "responsibilities": _responsibilities(item.get("responsibilities")),
        }
        if not projects:
            entries.append({**base, "project_name": None, "overview": None})
            continue
        for project_index, project in enumerate(projects, start=1):
            entries.append({
                **base,
                "id": str(project.get("id") or f"exp-{index}-project-{project_index}"),
                "project_name": project.get("name") or project.get("project_name") or None,
                "overview": project.get("description") or project.get("overview") or None,
                "role": project.get("role") or base["role"],
                "technologies": _text_list(project.get("technologies")) or base["technologies"],
                "responsibilities": _responsibilities(project.get("responsibilities")) or base["responsibilities"],
            })
    return entries


def normalize_timeline_v2(payload: dict[str, Any], *, document_id: str | None = None, reader: str = "pymupdf") -> dict[str, Any]:
    """Normalize a deterministic or Gemini-enriched payload into the CV contract."""
    profile = payload.get("candidate_profile") if isinstance(payload.get("candidate_profile"), dict) else {}
    skills = payload.get("skills") if isinstance(payload.get("skills"), dict) else {}
    target_role = profile.get("target_role")
    years = profile.get("total_years_experience")
    target_value = target_role.get("value") if isinstance(target_role, dict) else target_role
    years_value = years.get("value") if isinstance(years, dict) else years
    metadata = payload.get("extraction_metadata") if isinstance(payload.get("extraction_metadata"), dict) else {}
    return {
        "document_id": _opaque_id(document_id or payload.get("document_id")),
        "extraction_metadata": {
            "anonymized_input": True,
            "extracted_at": str(metadata.get("extracted_at") or payload.get("extracted_at") or datetime.now(UTC).isoformat().replace("+00:00", "Z")),
            "reader": str(metadata.get("reader") or reader),
            "llm_enriched": bool(metadata.get("llm_enriched", False)),
        },
        "candidate_profile": {
            "target_role": {"value": target_value or None, "inferred": bool(isinstance(target_role, dict) and target_role.get("inferred")), "confidence": float(target_role.get("confidence", 0.0)) if isinstance(target_role, dict) else 0.0},
            "total_years_experience": {"value": years_value if isinstance(years_value, (int, float)) else None, "derived": bool(isinstance(years, dict) and years.get("derived"))},
        },
        "contact": {"name": None, "email": None, "phone": None, "location": None},
        "education": [item for item in _items(payload.get("education")) if isinstance(item, dict)],
        "work_experience": _work_entries(payload.get("work_experience")),
        "personal_projects": [item for item in _items(payload.get("personal_projects")) if isinstance(item, dict)],
        "skills": {"technical_skills": _text_list(skills.get("technical_skills")), "tools": _text_list(skills.get("tools")) or _text_list(skills.get("tools_and_frameworks")), "languages": _items(skills.get("languages"))},
        "certifications": [item for item in _items(payload.get("certifications")) if isinstance(item, dict)],
        "uncertain_fields": [item for item in _items(payload.get("uncertain_fields")) if isinstance(item, dict)],
    }


def validate_timeline_v2(payload: object) -> list[str]:
    if not isinstance(payload, dict):
        return ["payload_must_be_object"]
    errors: list[str] = []
    if set(payload) != TOP_LEVEL:
        errors.append("top_level_keys_invalid")
    try:
        UUID(str(payload.get("document_id")))
    except (ValueError, TypeError, AttributeError):
        errors.append("document_id_invalid")
    if any(value is not None for value in (payload.get("contact") or {}).values()):
        errors.append("contact_must_be_null")
    if not isinstance(payload.get("work_experience"), list):
        errors.append("work_experience_must_be_array")
    return errors
