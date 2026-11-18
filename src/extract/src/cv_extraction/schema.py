"""Canonical, privacy-safe CV extraction contract."""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

DATE_RE = re.compile(r"^(?:\d{4}|\d{4}-\d{2})$")
NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
REDACTED_TAG_RE = re.compile(r"\[[A-Z0-9_+ -]+\]")
TOP_LEVEL = {
    "document_id", "extraction_metadata", "candidate_profile", "education",
    "work_experience", "projects", "skills", "certifications", "awards",
    "publications", "evidence", "uncertain_fields",
}
REQUIRED_TOP_LEVEL = TOP_LEVEL
FORBIDDEN_KEYS = {
    "contact", "company", "institution", "client", "codename", "links",
    "personal_projects", "schema_version", "full_name", "email", "phone",
    "address", "profile_url",
}
TOOL_ALIASES = {
    "jira software": "Jira", "jira": "Jira", "jira tool": "Jira",
    "postman api": "Postman", "postman": "Postman", "sql lite": "SQLite",
    "sqlite": "SQLite", "github": "GitHub", "gitlab": "GitLab",
}
SKILL_ALIASES = {
    "test case creation": "Test case design", "test cases": "Test case design",
    "regression test": "Regression Testing", "e2e-testing": "E2E Testing",
}


def _items(value: Any) -> list[Any]:
    return [] if value is None else (value if isinstance(value, list) else [value])


def _text(value: Any) -> str | None:
    text = REDACTED_TAG_RE.sub("", str(value or "")).strip()
    text = " ".join(text.split())
    return text or None


def _number(value: Any) -> float | int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    match = NUMBER_RE.search(str(value))
    if not match:
        return None
    parsed = float(match.group(0).replace(",", "."))
    return int(parsed) if parsed.is_integer() else parsed


def _year(value: Any) -> int | None:
    value = _number(value)
    return int(value) if value is not None and 1900 <= int(value) <= 2200 else None


def _date(value: Any) -> str | None:
    text = _text(value)
    if not text or text.casefold() in {"present", "current", "now", "ongoing", "hiện nay", "nay"}:
        return None
    text = text.replace("/", "-")
    if re.fullmatch(r"\d{4}-\d", text):
        text = text[:5] + "0" + text[-1]
    return text if DATE_RE.fullmatch(text) else None


def _precision(start: str | None, end: str | None, supplied: Any = None) -> str:
    if str(supplied or "").casefold() in {"month", "yyyy-mm"} or any("-" in item for item in (start, end) if item):
        return "month"
    return "year" if start or end else "unknown"


def _ids(value: Any) -> list[str]:
    return list(dict.fromkeys(str(item).strip() for item in _items(value) if str(item).strip()))


def _responsibilities(value: Any) -> list[dict[str, Any]]:
    result = []
    for raw in _items(value):
        item = raw if isinstance(raw, dict) else {"text": raw}
        text = _text(item.get("text", item.get("description")))
        if text:
            result.append({"text": text, "lang": _text(item.get("lang")), "evidence_ids": _ids(item.get("evidence_ids"))})
    return result


def _named(value: Any, aliases: dict[str, str] | None = None) -> list[dict[str, Any]]:
    values: dict[str, dict[str, Any]] = {}
    for raw in _items(value):
        item = raw if isinstance(raw, dict) else {"name": raw}
        name = _text(item.get("canonical_name") or item.get("name") or item.get("value"))
        if name:
            canonical = (aliases or {}).get(name.casefold(), name)
            values.setdefault(canonical.casefold(), {"name": name, "canonical_name": canonical, "evidence_ids": _ids(item.get("evidence_ids"))})
    return list(values.values())


def _gpa(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        score, scale = _number(value.get("value")), _number(value.get("scale"))
    else:
        numbers = NUMBER_RE.findall(str(value))
        score, scale = (_number(numbers[0]), _number(numbers[1]) if len(numbers) > 1 else None) if numbers else (None, None)
    return {"value": score, "scale": scale} if score is not None else None


def _safe_label(value: Any) -> str | None:
    label = _text(value)
    return None if label and re.fullmatch(r"\[[A-Z0-9_+ -]+\]", label) else label


def _project(value: Any, source_type: str, index: int, work_id: str | None) -> dict[str, Any]:
    item = value if isinstance(value, dict) else {"label": value}
    start, end = _date(item.get("start_date")), _date(item.get("end_date"))
    current = bool(item.get("is_current"))
    return {
        "id": str(item.get("id") or f"project-{source_type}-{index}"),
        "source_type": source_type, "work_experience_id": work_id if source_type == "work" else None,
        "label": _safe_label(item.get("label") or item.get("name") or item.get("project_name")),
        "role": _text(item.get("role")), "overview": _text(item.get("overview") or item.get("description")),
        "domains": [text for text in (_text(item) for item in _items(item.get("domains"))) if text],
        "start_date": start, "end_date": None if current else end, "is_current": current,
        "date_precision": _precision(start, end, item.get("date_precision") or item.get("date_granularity")),
        "team_size": _number(item.get("team_size")),
        "technologies": _named(item.get("technologies", item.get("technology")), TOOL_ALIASES),
        "responsibilities": _responsibilities(item.get("responsibilities")),
        "evidence_ids": _ids(item.get("evidence_ids")),
    }


def _work(value: Any, index: int) -> dict[str, Any]:
    item = value if isinstance(value, dict) else {}
    start, end = _date(item.get("start_date")), _date(item.get("end_date"))
    current = bool(item.get("is_current"))
    return {
        "id": str(item.get("id") or f"work-{index}"), "role": _text(item.get("role")),
        "start_date": start, "end_date": None if current else end, "is_current": current,
        "date_precision": _precision(start, end, item.get("date_precision") or item.get("date_granularity")),
        "employment_type": _text(item.get("employment_type")),
        "responsibilities": _responsibilities(item.get("responsibilities")),
        "evidence_ids": _ids(item.get("evidence_ids")),
    }


def _evidence(value: Any) -> list[dict[str, Any]]:
    result = []
    for index, raw in enumerate(_items(value), start=1):
        item = raw if isinstance(raw, dict) else {"text": raw}
        text = _text(item.get("text"))
        if text:
            bbox = item.get("bbox")
            result.append({"id": str(item.get("id") or f"evidence-{index}"), "page": item.get("page") if isinstance(item.get("page"), int) and item["page"] >= 1 else None, "text": text, "bbox": bbox if isinstance(bbox, list) and len(bbox) == 4 else None})
    return result


def _uncertain(value: Any) -> list[dict[str, Any]]:
    result = []
    for raw in _items(value):
        item = raw if isinstance(raw, dict) else {}
        path = _text(item.get("path") or item.get("field"))
        if path:
            confidence = _number(item.get("confidence"))
            result.append({"path": path, "confidence": max(0.0, min(1.0, float(confidence if confidence is not None else 0))), "reason_code": _text(item.get("reason_code")) or "UNSPECIFIED", "note": _text(item.get("note")) or "", "scoring_allowed": bool(item.get("scoring_allowed", False)), "evidence_ids": _ids(item.get("evidence_ids"))})
    return result


def normalize_payload(payload: dict[str, Any], *, document_id: str, anonymized_input: bool = True) -> dict[str, Any]:
    """Convert an internal extraction draft into the sole public CV contract."""
    draft = deepcopy(payload) if isinstance(payload, dict) else {}
    metadata = draft.get("extraction_metadata") if isinstance(draft.get("extraction_metadata"), dict) else {}
    profile = draft.get("candidate_profile") if isinstance(draft.get("candidate_profile"), dict) else {}
    target, years = profile.get("target_role"), profile.get("total_years_experience")
    work = [_work(item, index) for index, item in enumerate(_items(draft.get("work_experience")), start=1)]
    projects: list[dict[str, Any]] = []
    for index, raw_work in enumerate(_items(draft.get("work_experience")), start=1):
        if not isinstance(raw_work, dict):
            continue
        children = _items(raw_work.get("projects"))
        if children:
            projects.extend(_project(item, "work", len(projects) + 1, work[index - 1]["id"]) for item in children)
        elif any(raw_work.get(key) for key in ("project_name", "technologies", "overview")):
            projects.append(_project(raw_work, "work", len(projects) + 1, work[index - 1]["id"]))
    for raw in _items(draft.get("projects")) + _items(draft.get("personal_projects")):
        source = raw.get("source_type") if isinstance(raw, dict) else "personal"
        projects.append(_project(raw, "work" if source == "work" else "personal", len(projects) + 1, _text(raw.get("work_experience_id")) if isinstance(raw, dict) else None))
    education = []
    for index, raw in enumerate(_items(draft.get("education")), start=1):
        item = raw if isinstance(raw, dict) else {}
        education.append({"id": str(item.get("id") or f"education-{index}"), "degree": _text(item.get("degree")), "major": _text(item.get("major")), "start_year": _year(item.get("start_year")), "end_year": _year(item.get("end_year")), "gpa": _gpa(item.get("gpa")), "evidence_ids": _ids(item.get("evidence_ids"))})
    skills = draft.get("skills") if isinstance(draft.get("skills"), dict) else {}
    languages = []
    for raw in _items(skills.get("languages")):
        item = raw if isinstance(raw, dict) else {"language": raw}
        language = _text(item.get("language") or item.get("name"))
        if language:
            languages.append({"language": language, "proficiency": _text(item.get("proficiency")), "cefr": _text(item.get("cefr")), "score": _number(item.get("score")), "evidence_ids": _ids(item.get("evidence_ids"))})

    def credentials(collection: str) -> list[dict[str, Any]]:
        result = []
        for index, raw in enumerate(_items(draft.get(collection)), start=1):
            item = raw if isinstance(raw, dict) else {"name": raw}
            name = _safe_label(item.get("name") or item.get("title"))
            if name:
                result.append({"id": str(item.get("id") or f"{collection}-{index}"), "name": name, "year": _year(item.get("year")), "score": _number(item.get("score")), "evidence_ids": _ids(item.get("evidence_ids"))})
        return result

    target_value = _text(target.get("value")) if isinstance(target, dict) else _text(target)
    target_confidence = _number(target.get("confidence")) if isinstance(target, dict) else None
    years_value = _number(years.get("value")) if isinstance(years, dict) else _number(years)
    extracted_at = metadata.get("extracted_at") or draft.get("extracted_at") or datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return {
        "document_id": document_id,
        "extraction_metadata": {"anonymized_input": bool(metadata.get("anonymized_input", anonymized_input)), "extracted_at": str(extracted_at), "reader": _text(metadata.get("reader")) or "unknown", "llm_enriched": bool(metadata.get("llm_enriched", False))},
        "candidate_profile": {
            "target_role": {"value": target_value, "inferred": bool(target.get("inferred")) if isinstance(target, dict) else False, "confidence": max(0.0, min(1.0, float(target_confidence or 0))), "evidence_ids": _ids(target.get("evidence_ids")) if isinstance(target, dict) else []},
            "total_years_experience": {"value": years_value, "derived": bool(years.get("derived")) if isinstance(years, dict) else False, "basis": _text(years.get("basis")) if isinstance(years, dict) else None, "evidence_ids": _ids(years.get("evidence_ids")) if isinstance(years, dict) else []},
        },
        "education": education, "work_experience": work, "projects": projects,
        "skills": {"technical_skills": _named(skills.get("technical_skills"), SKILL_ALIASES), "tools": _named(skills.get("tools", skills.get("tools_and_frameworks")), TOOL_ALIASES), "languages": languages},
        "certifications": credentials("certifications"), "awards": credentials("awards"), "publications": credentials("publications"), "evidence": _evidence(draft.get("evidence")), "uncertain_fields": _uncertain(draft.get("uncertain_fields")),
    }


def _forbidden_paths(value: Any, path: str = "") -> list[str]:
    result = []
    if isinstance(value, dict):
        for key, child in value.items():
            current = f"{path}.{key}" if path else key
            if key in FORBIDDEN_KEYS:
                result.append(current)
            result.extend(_forbidden_paths(child, current))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            result.extend(_forbidden_paths(child, f"{path}[{index}]"))
    return result


def validate_payload(payload: dict[str, Any], source_text: str = "") -> list[str]:
    """Return fail-closed validation errors for the canonical CV JSON."""
    if not isinstance(payload, dict):
        return ["payload_must_be_object"]
    errors: list[str] = []
    missing, extra = REQUIRED_TOP_LEVEL - set(payload), set(payload) - TOP_LEVEL
    if missing:
        errors.append(f"missing_top_level={','.join(sorted(missing))}")
    if extra:
        errors.append(f"unexpected_top_level={','.join(sorted(extra))}")
    errors.extend(f"forbidden_field={path}" for path in _forbidden_paths(payload))
    if not isinstance(payload.get("document_id"), str) or not payload.get("document_id").strip():
        errors.append("document_id_must_be_nonempty_string")
    if not isinstance(payload.get("extraction_metadata"), dict):
        errors.append("extraction_metadata_invalid")
    profile = payload.get("candidate_profile")
    if not isinstance(profile, dict) or not isinstance(profile.get("target_role"), dict) or not isinstance(profile.get("total_years_experience"), dict):
        errors.append("candidate_profile_invalid")
    for name in ("education", "work_experience", "projects", "certifications", "awards", "publications", "evidence", "uncertain_fields"):
        if not isinstance(payload.get(name), list):
            errors.append(f"{name}_must_be_array")
    skills = payload.get("skills")
    if not isinstance(skills, dict) or any(not isinstance(skills.get(key), list) for key in ("technical_skills", "tools", "languages")):
        errors.append("skills_invalid")
    work_ids = {item.get("id") for item in payload.get("work_experience", []) if isinstance(item, dict)}
    for index, item in enumerate(payload.get("projects", [])):
        if not isinstance(item, dict):
            errors.append(f"projects_{index}_must_be_object")
            continue
        source = item.get("source_type")
        if source not in {"work", "personal"}:
            errors.append(f"projects_{index}_source_type_invalid")
        elif source == "work" and item.get("work_experience_id") not in work_ids:
            errors.append(f"projects_{index}_work_experience_reference_invalid")
        elif source == "personal" and item.get("work_experience_id") is not None:
            errors.append(f"projects_{index}_personal_must_not_link_work")
        if item.get("date_precision") not in {"year", "month", "unknown"}:
            errors.append(f"projects_{index}_date_precision_invalid")
    for item in payload.get("uncertain_fields", []):
        if not isinstance(item, dict) or not _text(item.get("path")) or not isinstance(item.get("scoring_allowed"), bool):
            errors.append("uncertain_field_invalid")
    if source_text and REDACTED_TAG_RE.search(str(payload)):
        errors.append("identifier_placeholder_leaked_to_canonical_json")
    return list(dict.fromkeys(errors))


def preserve_placeholders(payload: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Record redaction without restoring an identifier to scoring JSON."""
    result = deepcopy(payload)
    if REDACTED_TAG_RE.search(source_text):
        result.setdefault("uncertain_fields", []).append({"path": "redacted_identifiers", "confidence": 1.0, "reason_code": "REDACTED_IDENTIFIER_EXCLUDED", "note": "Redacted identifiers are intentionally excluded from canonical scoring JSON.", "scoring_allowed": False, "evidence_ids": []})
    return result
