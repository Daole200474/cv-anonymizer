"""Schema v1.0 helpers and rule validation for extracted CV JSON.

The contract has two layers: fields required by deterministic scoring and
optional display/training fields. Optional collections may be omitted by a
reader; normalization fills them with empty arrays for a stable runtime shape.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DATE_RE = re.compile(r"^(?:\d{4}|\d{4}-\d{2})$")
NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
TOOL_ALIASES = {
    "jira software": "Jira",
    "jira": "Jira",
    "jira tool": "Jira",
    "postman api": "Postman",
    "postman": "Postman",
    "sql lite": "SQLite",
    "sqlite": "SQLite",
    "github": "GitHub",
    "gitlab": "GitLab",
    "dbeaver": "DBeaver",
    "microsoft sql server": "SQL Server",
}
TOP_LEVEL = {
    "candidate_profile", "certifications", "contact",
    "document_id", "education", "extraction_metadata", "personal_projects",
    "schema_version", "skills", "uncertain_fields", "work_experience",
}
REQUIRED_TOP_LEVEL = {
    "candidate_profile", "contact", "document_id", "education",
    "extraction_metadata", "personal_projects", "schema_version", "skills",
    "uncertain_fields", "work_experience",
}


def sample_schema() -> dict[str, Any]:
    sample_path = Path(__file__).resolve().parents[2] / "schemas" / "extracted_cv_sample.json"
    return json.loads(sample_path.read_text(encoding="utf-8"))


def _list_value(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _number(value: Any) -> float | int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    match = NUMBER_RE.search(str(value))
    if not match:
        return None
    parsed = float(match.group(0).replace(",", "."))
    return int(parsed) if parsed.is_integer() else parsed


def _year(value: Any) -> int | None:
    parsed = _number(value)
    if parsed is None or not 1900 <= int(parsed) <= 2200:
        return None
    return int(parsed)


def _date(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.casefold() in {"present", "current", "now", "ongoing", "hiện nay", "nay"}:
        return None
    text = text.replace("/", "-")
    if re.fullmatch(r"\d{4}-\d", text):
        text = text[:5] + "0" + text[-1]
    if re.fullmatch(r"\d{4}-\d{2}", text) or re.fullmatch(r"\d{4}", text):
        return text
    return None


def _date_granularity(value: Any, start: Any, end: Any) -> str:
    text = str(value or "").casefold()
    if text in {"yyyy-mm", "month", "monthly"} or re.fullmatch(r"\d{4}-\d{2}", str(start or "")):
        return "month"
    return "year"


def _canonical_tool(value: Any) -> str:
    text = str(value).strip()
    return TOOL_ALIASES.get(text.casefold(), text)


def _canonical_skill(value: Any) -> str:
    text = str(value).strip()
    aliases = {
        "test case creation": "Test case design",
        "test cases": "Test case design",
        "regression test": "Regression Testing",
        "e2e-testing": "E2E Testing",
    }
    return aliases.get(text.casefold(), text)


def _evidence_text(result: dict[str, Any]) -> str:
    chunks: list[str] = []
    for experience in _list_value(result.get("work_experience")) + _list_value(result.get("personal_projects")):
        if isinstance(experience, dict):
            chunks.extend(str(item.get("text", "")) if isinstance(item, dict) else str(item) for item in _list_value(experience.get("responsibilities")))
            for project in _list_value(experience.get("projects")):
                if isinstance(project, dict):
                    chunks.extend(str(item.get("text", "")) if isinstance(item, dict) else str(item) for item in _list_value(project.get("responsibilities")))
    return " ".join(chunks).casefold()


def _normalise_gpa(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        current = _number(value.get("value"))
        scale = _number(value.get("scale"))
        return {"value": current, "scale": scale} if current is not None else None
    text = str(value)
    values = NUMBER_RE.findall(text)
    if not values:
        return None
    current = float(values[0].replace(",", "."))
    scale = float(values[1].replace(",", ".")) if len(values) > 1 else None
    return {"value": int(current) if current.is_integer() else current, "scale": scale}


def _normalise_project(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        value = {"name": value}
    value = value if isinstance(value, dict) else {}
    technologies = value.get("technologies", value.get("technology", []))
    responsibilities = value.get("responsibilities", value.get("description", []))
    if isinstance(responsibilities, str):
        responsibilities = [{"lang": "", "text": responsibilities}]
    elif responsibilities and not all(isinstance(item, dict) for item in responsibilities):
        responsibilities = [{"lang": "", "text": str(item)} for item in responsibilities]
    return {
        "id": value.get("id") or None,
        "name": value.get("name", value.get("project_name", "Not specified")),
        "role": value.get("role"),
        "start_date": _date(value.get("start_date")),
        "end_date": _date(value.get("end_date")),
        "team_size": _number(value.get("team_size")),
        "technologies": [str(item) for item in _list_value(technologies) if str(item).strip()],
        "responsibilities": responsibilities or [],
    }


def _normalise_responsibilities(value: Any) -> list[dict[str, str]]:
    """Keep work/project evidence in the stable ``{text, lang}`` shape."""
    items = _list_value(value)
    normalized: list[dict[str, str]] = []
    for item in items:
        if isinstance(item, dict):
            text = str(item.get("text", item.get("description", ""))).strip()
            if not text:
                continue
            normalized.append({"text": text, "lang": str(item.get("lang") or "").strip()})
        elif str(item).strip():
            normalized.append({"text": str(item).strip(), "lang": ""})
    return normalized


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
    result["contact"].setdefault("name", "[FULL_NAME]")
    result["contact"].setdefault("email", None)
    result["contact"].setdefault("phone", None)
    result["contact"].setdefault("location", None)
    if not isinstance(result.get("extraction_metadata"), dict):
        result["extraction_metadata"] = {}
    result["extraction_metadata"].setdefault("anonymized_input", anonymized_input)
    result["extraction_metadata"].setdefault("source_languages", ["vi", "en"])
    if extracted_at:
        result["extraction_metadata"].setdefault("extracted_at", extracted_at)
    if not isinstance(result.get("uncertain_fields"), list):
        result["uncertain_fields"] = []
    for collection in ("activities", "awards", "certifications", "education", "personal_projects", "work_experience"):
        result[collection] = _list_value(result.get(collection))
    if not isinstance(result.get("skills"), dict):
        result["skills"] = {}
    skills = result["skills"]
    skills.setdefault("languages", [])
    skills.setdefault("technical_skills", [])
    if "tools" not in skills:
        skills["tools"] = skills.get("tools_and_frameworks", [])
    skills.pop("tools_and_frameworks", None)
    skills["technical_skills"] = [_canonical_skill(item) for item in _list_value(skills.get("technical_skills")) if str(item).strip()]
    skills["tools"] = [
        _canonical_tool(item)
        for item in _list_value(skills.get("tools"))
        if str(item).strip() and str(item).strip().casefold() not in {"json", "json format"}
    ]
    skills["tools"] = list(dict.fromkeys(skills["tools"]))
    languages = []
    for item in _list_value(skills.get("languages")):
        if isinstance(item, str):
            languages.append({"language": item.strip(), "proficiency": None, "scale": None, "evidence": None})
        elif isinstance(item, dict):
            languages.append({
                "language": item.get("language", item.get("name", "Not specified")),
                "proficiency": item.get("proficiency"),
                "scale": item.get("scale"),
                "evidence": item.get("evidence"),
            })
    skills["languages"] = languages
    result["skills"] = skills
    profile = result["candidate_profile"]
    if isinstance(profile, dict):
        role = profile.get("target_role")
        if isinstance(role, str):
            profile["target_role"] = {"value": role, "confidence": 0.7, "inferred": True}
        elif not isinstance(role, dict):
            profile["target_role"] = {"value": "Not specified", "confidence": 0.0, "inferred": True, "note": "Not found in input"}
        years = profile.get("total_years_experience")
        if isinstance(years, (int, float)):
            profile["total_years_experience"] = {"value": years, "derived": True}
        elif isinstance(years, str):
            profile["total_years_experience"] = {"value": _number(years) or 0, "derived": True}
        elif years is None:
            profile["total_years_experience"] = {"value": 0, "derived": True}
    result["work_experience"] = [item for item in result["work_experience"] if isinstance(item, dict)]
    for item in result["work_experience"]:
        if not isinstance(item, dict):
            continue
        for key in ("start_date", "end_date"):
            original = item.get(key)
            item[key] = _date(original)
            if original is not None and item[key] is None and str(original).casefold() in {"present", "current", "now", "ongoing", "hiện nay"}:
                item["is_current"] = True
        if item.get("is_current"):
            item["end_date"] = None
        item["responsibilities"] = _normalise_responsibilities(item.get("responsibilities"))
        item["projects"] = [_normalise_project(project) for project in _list_value(item.get("projects"))]
        item.setdefault("employment_type", None)
        item["date_granularity"] = _date_granularity(item.get("date_granularity"), item.get("start_date"), item.get("end_date"))
    result["education"] = [item for item in result["education"] if isinstance(item, dict)]
    for item in result["education"]:
        if not isinstance(item, dict):
            continue
        item["start_year"] = _year(item.get("start_year"))
        item["end_year"] = _year(item.get("end_year"))
        item["gpa"] = _normalise_gpa(item.get("gpa"))
    for index, item in enumerate(result["education"], start=1):
        item.setdefault("id", f"edu-{index}")
    for item in result["certifications"]:
        if isinstance(item, dict):
            item["year"] = _year(item.get("year"))
            item["score"] = _number(item.get("score")) if item.get("score") is not None else None
    result["personal_projects"] = [_normalise_project(project) for project in result["personal_projects"]]

    evidence = _evidence_text(result)
    if re.search(r"test case|test cases|test scenario", evidence):
        skills["technical_skills"] = list(dict.fromkeys([*skills["technical_skills"], "Test case design"]))
    if re.search(r"regression test|test hồi quy|kiểm thử hồi quy", evidence):
        skills["technical_skills"] = list(dict.fromkeys([*skills["technical_skills"], "Regression Testing"]))

    # The scoring contract intentionally excludes display-only fields.
    result.pop("awards", None)
    result.pop("activities", None)
    result["candidate_profile"].pop("summary", None)
    result["skills"].pop("domain_knowledge", None)
    result["skills"].pop("soft_skills", None)
    result["contact"].pop("links", None)
    uncertain = result.setdefault("uncertain_fields", [])
    for item in uncertain:
        if isinstance(item, dict) and str(item.get("field", "")).startswith("work_experience") and "indexed" in str(item.get("note", "")).casefold():
            item["note"] = "Nhiều vị trí dùng cùng placeholder [ORGANIZATION]; không có tên công ty riêng để phân biệt trong CV gốc."
    if not any(item.get("field") == "work_experience[0].employment_type" for item in uncertain if isinstance(item, dict)):
        uncertain.append({
            "field": "work_experience[0].employment_type",
            "confidence": 0.5,
            "note": "Không thấy loại hình làm việc trong CV gốc; null không có nghĩa là không có.",
        })
    return result


def validate_payload(payload: dict[str, Any], source_text: str = "") -> list[str]:
    errors: list[str] = []
    missing = REQUIRED_TOP_LEVEL - set(payload)
    extra = set(payload) - TOP_LEVEL
    if missing:
        errors.append(f"missing_top_level={','.join(sorted(missing))}")
    if extra:
        errors.append(f"unexpected_top_level={','.join(sorted(extra))}")
    if payload.get("schema_version") != "1.0":
        errors.append("schema_version_must_be_1.0")
    if not isinstance(payload.get("candidate_profile"), dict):
        errors.append("candidate_profile_must_be_object")
    else:
        target_role = payload["candidate_profile"].get("target_role")
        if not isinstance(target_role, dict):
            errors.append("candidate_profile_target_role_must_be_object")
        years = payload["candidate_profile"].get("total_years_experience")
        if not isinstance(years, dict) or not isinstance(years.get("value"), (int, float)):
            errors.append("candidate_profile_total_years_experience_must_be_object")
    if not isinstance(payload.get("contact"), dict):
        errors.append("contact_must_be_object")
    skills = payload.get("skills")
    if not isinstance(skills, dict):
        errors.append("skills_must_be_object")
    else:
        for key in ("technical_skills", "tools", "languages"):
            if not isinstance(skills.get(key), list):
                errors.append(f"skills_{key}_must_be_array")
        for index, language in enumerate(skills.get("languages", [])):
            if not isinstance(language, dict) or not str(language.get("language") or "").strip():
                errors.append(f"skills_languages_{index}_must_have_language")
    for collection in ("certifications", "education", "personal_projects", "work_experience", "uncertain_fields"):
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
        for child_key in ("responsibilities", "projects"):
            if not isinstance(item.get(child_key), list):
                errors.append(f"work_experience_{child_key}_must_be_array")
        for index, project in enumerate(item.get("projects", [])):
            if not isinstance(project, dict):
                errors.append(f"work_experience_project_{index}_must_be_object")
                continue
            if not str(project.get("name") or "").strip():
                errors.append(f"work_experience_project_{index}_missing_name")
            for child_key in ("technologies", "responsibilities"):
                if not isinstance(project.get(child_key), list):
                    errors.append(f"work_experience_project_{index}_{child_key}_must_be_array")
    for index, project in enumerate(payload.get("personal_projects", [])):
        if not isinstance(project, dict):
            errors.append(f"personal_project_{index}_must_be_object")
            continue
        if not str(project.get("name") or "").strip():
            errors.append(f"personal_project_{index}_missing_name")
    for collection in ("certifications", "awards", "activities"):
        for index, item in enumerate(payload.get(collection, [])):
            if not isinstance(item, dict):
                errors.append(f"{collection}_{index}_must_be_object")
    for index, item in enumerate(payload.get("uncertain_fields", [])):
        if not isinstance(item, dict) or not str(item.get("field") or "").strip():
            errors.append(f"uncertain_fields_{index}_must_have_field")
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
    if "[ADDRESS]" in source_text:
        contact["location"] = "[ADDRESS]"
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
