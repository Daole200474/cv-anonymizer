"""Canonical, privacy-safe CV extraction contract."""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from src.common.achievement_labels import (
    SAFE_ACHIEVEMENT_LABELS_BY_GROUP,
    normalize_safe_achievement_label,
)
from src.common.competency_taxonomy import normalize_cv_competencies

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
    "chat gpt": "ChatGPT", "chatgpt": "ChatGPT",
    "githubcopilot": "GitHub Copilot", "github copilot": "GitHub Copilot",
    "google gemini": "Gemini", "gemini": "Gemini",
    "claude": "Claude", "claude code": "Claude Code",
    "cursor ai": "Cursor", "cursor ide": "Cursor", "cursor": "Cursor",
    "jira software": "Jira", "jira": "Jira", "jira tool": "Jira",
    "postman api": "Postman", "postman": "Postman", "sql lite": "SQLite",
    "sqlite": "SQLite", "github": "GitHub", "gitlab": "GitLab",
    "reactjs": "React", "react.js": "React", "react js": "React",
    "nodejs": "Node.js", "node js": "Node.js", "node": "Node.js",
    "nextjs": "Next.js", "next js": "Next.js", "vuejs": "Vue.js", "vue": "Vue.js", "vue js": "Vue.js",
    "angularjs": "Angular", "angular.js": "Angular",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "ms sql": "SQL Server", "mssql": "SQL Server",
    "microsoft sql server": "SQL Server", "mongo": "MongoDB", "mongodb": "MongoDB",
    "golang": "Go", "csharp": "C#", "dotnet": ".NET", ".net core": ".NET", "asp.net core": "ASP.NET Core",
    "springboot": "Spring Boot", "spring-boot": "Spring Boot",
    "tailwindcss": "Tailwind CSS", "tailwind": "Tailwind CSS",
    "k8s": "Kubernetes", "docker-compose": "Docker Compose",
    "gitlab ci": "GitLab CI/CD", "github actions": "GitHub Actions",
}
SKILL_ALIASES = {
    "test case creation": "Test case design", "test cases": "Test case design",
    "test case": "Test case design", "writing test cases": "Test case design",
    "regression test": "Regression Testing", "e2e-testing": "E2E Testing", "end-to-end testing": "E2E Testing",
    "manual test": "Manual Testing", "automation test": "Test Automation",
    "automated testing": "Test Automation", "automation testing": "Test Automation",
    "api test": "API Testing", "restful api": "REST APIs", "rest api": "REST APIs", "restful apis": "REST APIs",
    "ui/ux testing": "UI Testing", "functional test": "Functional Testing",
    "integration test": "Integration Testing",
}

_MONTH_MAP = {
    "jan": "01", "january": "01", "feb": "02", "february": "02", "mar": "03", "march": "03",
    "apr": "04", "april": "04", "may": "05", "jun": "06", "june": "06",
    "jul": "07", "july": "07", "aug": "08", "august": "08", "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10", "nov": "11", "november": "11", "dec": "12", "december": "12",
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
    if not text or text.casefold() in {"present", "current", "now", "ongoing", "hiện nay", "hiện tại", "nay", "till now", "to present"}:
        return None
    clean = text.strip().rstrip(".,;")
    # 1. YYYY or YYYY-MM / YYYY/MM / YYYY.MM
    norm = re.sub(r"[/.]", "-", clean)
    if re.fullmatch(r"\d{4}-\d", norm):
        norm = norm[:5] + "0" + norm[-1]
    if DATE_RE.fullmatch(norm):
        if "-" in norm:
            yr, mo = int(norm[:4]), int(norm[5:7])
            return f"{yr:04d}-{mo:02d}" if 1950 <= yr <= 2100 and 1 <= mo <= 12 else None
        yr = int(norm)
        return f"{yr:04d}" if 1950 <= yr <= 2100 else None
    # 2. MM/YYYY or M-YYYY (e.g. "03/2023", "3/2023", "11-2024")
    m_my = re.fullmatch(r"(?:tháng\s*)?(0?[1-9]|1[0-2])\s*[-/.]\s*((?:19|20)\d{2})", clean, re.I)
    if m_my:
        return f"{int(m_my.group(2)):04d}-{int(m_my.group(1)):02d}"
    # 3. DD/MM/YYYY -> YYYY-MM
    m_dmy = re.fullmatch(r"(?:0?[1-9]|[12]\d|3[01])\s*[-/.]\s*(0?[1-9]|1[0-2])\s*[-/.]\s*((?:19|20)\d{2})", clean)
    if m_dmy:
        return f"{int(m_dmy.group(2)):04d}-{int(m_dmy.group(1)):02d}"
    # 4. Month YYYY or YYYY Month (e.g. "Jan 2023", "September, 2024")
    m_mon = re.fullmatch(r"([A-Za-z]{3,9})\.?,?\s+((?:19|20)\d{2})", clean)
    if m_mon and m_mon.group(1).casefold() in _MONTH_MAP:
        return f"{int(m_mon.group(2)):04d}-{_MONTH_MAP[m_mon.group(1).casefold()]}"
    m_ym = re.fullmatch(r"((?:19|20)\d{2})\s+([A-Za-z]{3,9})\.?", clean)
    if m_ym and m_ym.group(2).casefold() in _MONTH_MAP:
        return f"{int(m_ym.group(1)):04d}-{_MONTH_MAP[m_ym.group(2).casefold()]}"
    # 5. Q1..Q4 YYYY -> first month of quarter
    m_q = re.fullmatch(r"Q([1-4])\s*[-/]?\s*((?:19|20)\d{2})", clean, re.I)
    if m_q:
        q_month = (int(m_q.group(1)) - 1) * 3 + 1
        return f"{int(m_q.group(2)):04d}-{q_month:02d}"
    return None


def _compute_merged_work_years(work_items: list[dict[str, Any]]) -> tuple[float | None, list[str]]:
    """Deterministically merge overlapping dated work intervals into non-duplicated total years."""
    now = datetime.now(UTC)
    cur_ym = now.year * 12 + (now.month - 1)
    intervals: list[tuple[int, int]] = []
    ev_ids: list[str] = []
    for item in work_items:
        start_s = item.get("start_date")
        end_s = item.get("end_date")
        is_cur = bool(item.get("is_current"))
        if not start_s:
            continue
        s_parts = str(start_s).split("-")
        s_ym = int(s_parts[0]) * 12 + (int(s_parts[1]) - 1 if len(s_parts) > 1 else 0)
        if is_cur:
            e_ym = cur_ym
        elif end_s:
            e_parts = str(end_s).split("-")
            e_ym = int(e_parts[0]) * 12 + (int(e_parts[1]) - 1 if len(e_parts) > 1 else 11)
        else:
            continue
        if e_ym < s_ym:
            continue
        intervals.append((s_ym, min(e_ym, cur_ym)))
        ev_ids.extend(item.get("evidence_ids") or [])
    if not intervals:
        return None, []
    intervals.sort()
    merged: list[list[int]] = [[intervals[0][0], intervals[0][1]]]
    for s_ym, e_ym in intervals[1:]:
        if s_ym <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], e_ym)
        else:
            merged.append([s_ym, e_ym])
    total_months = sum((end_m - start_m + 1) for start_m, end_m in merged)
    return round(total_months / 12.0, 2), _ids(ev_ids)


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

    excluded_achievement_groups: list[str] = []

    def safe_achievements(collection: str) -> list[dict[str, Any]]:
        merged_by_label: dict[str, dict[str, Any]] = {}
        excluded = False
        for raw in _items(draft.get(collection)):
            item = raw if isinstance(raw, dict) else {"name": raw}
            raw_name = _safe_label(item.get("name") or item.get("title"))
            if not raw_name:
                continue
            canonical = normalize_safe_achievement_label(collection, raw_name)
            if canonical is None:
                excluded = True
                continue
            ev_ids = _ids(item.get("evidence_ids"))
            if canonical in merged_by_label:
                existing = merged_by_label[canonical]
                existing["evidence_ids"] = list(dict.fromkeys([*existing["evidence_ids"], *ev_ids]))
            else:
                index = len(merged_by_label) + 1
                merged_by_label[canonical] = {
                    "id": f"{collection}-{index}",
                    "name": canonical,
                    "year": None,
                    "score": None,
                    "evidence_ids": ev_ids,
                }
        if excluded:
            excluded_achievement_groups.append(collection)
        return list(merged_by_label.values())

    target_value = _text(target.get("value")) if isinstance(target, dict) else _text(target)
    if target_value and target_value.casefold() == "not specified":
        target_value = None
    target_confidence = _number(target.get("confidence")) if isinstance(target, dict) else None
    years_value = _number(years.get("value")) if isinstance(years, dict) else _number(years)
    years_derived = bool(years.get("derived")) if isinstance(years, dict) else False
    years_basis = _text(years.get("basis")) if isinstance(years, dict) else None
    years_ev = _ids(years.get("evidence_ids")) if isinstance(years, dict) else []
    computed_years, computed_ev = _compute_merged_work_years(work)
    if computed_years is not None and (years_value is None or years_derived or years_value == 0):
        years_value = computed_years
        years_derived = True
        years_basis = years_basis or "merged_dated_work_experience"
        if not years_ev and computed_ev:
            years_ev = computed_ev
    extracted_at = metadata.get("extracted_at") or draft.get("extracted_at") or datetime.now(UTC).isoformat().replace("+00:00", "Z")
    technical, tools = normalize_cv_competencies({"technical_skills": _named(skills.get("technical_skills"), SKILL_ALIASES), "tools": _named(skills.get("tools", skills.get("tools_and_frameworks")), TOOL_ALIASES)})
    awards_items = safe_achievements("awards")
    publications_items = safe_achievements("publications")
    uncertain_items = _uncertain(draft.get("uncertain_fields"))
    for group_name in excluded_achievement_groups:
        if not any(u.get("path") == group_name and u.get("reason_code") == "UNANONYMIZED_ACHIEVEMENT_EXCLUDED" for u in uncertain_items):
            uncertain_items.append({
                "path": group_name,
                "confidence": 1.0,
                "reason_code": "UNANONYMIZED_ACHIEVEMENT_EXCLUDED",
                "note": "Non-safe award or publication text was excluded; only de-identified safe labels are allowed.",
                "scoring_allowed": False,
                "evidence_ids": [],
            })
    return {
        "document_id": document_id,
        "extraction_metadata": {"anonymized_input": bool(metadata.get("anonymized_input", anonymized_input)), "extracted_at": str(extracted_at), "reader": _text(metadata.get("reader")) or "unknown", "llm_enriched": bool(metadata.get("llm_enriched", False))},
        "candidate_profile": {
            "target_role": {"value": target_value, "inferred": bool(target.get("inferred")) if isinstance(target, dict) else False, "confidence": max(0.0, min(1.0, float(target_confidence or 0))), "evidence_ids": _ids(target.get("evidence_ids")) if isinstance(target, dict) else []},
            "total_years_experience": {"value": years_value, "derived": years_derived, "basis": years_basis, "evidence_ids": years_ev},
        },
        "education": education, "work_experience": work, "projects": projects,
        "skills": {"technical_skills": technical, "tools": tools, "languages": languages},
        "certifications": credentials("certifications"), "awards": awards_items, "publications": publications_items, "evidence": _evidence(draft.get("evidence")), "uncertain_fields": uncertain_items,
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
    for group in ("awards", "publications"):
        allowed_labels = set(SAFE_ACHIEVEMENT_LABELS_BY_GROUP[group])
        seen_labels: set[str] = set()
        for index, item in enumerate(payload.get(group, [])):
            if not isinstance(item, dict):
                errors.append(f"{group}_{index}_must_be_object")
                continue
            label = item.get("name")
            if not isinstance(label, str) or label not in allowed_labels:
                errors.append(f"{group}_{index}_must_use_safe_label")
            elif label in seen_labels:
                errors.append(f"{group}_{index}_duplicate_safe_label")
            else:
                seen_labels.add(label)
            if item.get("year") is not None or item.get("score") is not None:
                errors.append(f"{group}_{index}_must_not_include_year_or_score")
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
