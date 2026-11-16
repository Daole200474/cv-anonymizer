"""Explainable deterministic CV-to-JD scoring."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from .jd import validate_jd

_EXTRACT_SRC = Path(__file__).resolve().parents[1] / "extract" / "src"
if str(_EXTRACT_SRC) not in sys.path:
    sys.path.insert(0, str(_EXTRACT_SRC))
from cv_extraction.schema import validate_payload as validate_cv_payload  # noqa: E402

CRITERIA = ("skills", "tools", "experience", "projects", "education_certifications", "languages")
JD_CRITERION_KEYS = {"education": "education_certifications", "certifications": "education_certifications"}


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().strip().split())


def _values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [_norm(value)] if _norm(value) else []
    if isinstance(value, dict):
        return _values(
            value.get("value") or value.get("name") or value.get("label")
            or value.get("role") or value.get("project_name") or value.get("overview")
        )
    if not isinstance(value, list):
        return []
    output: list[str] = []
    for item in value:
        output.extend(_values(item))
    return list(dict.fromkeys(output))


def _responsibility_values(cv: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for experience in _values_as_dicts(cv.get("work_experience")):
        values.extend(_values(experience.get("responsibilities")))
    for project in _values_as_dicts(cv.get("projects")):
        values.extend(_values(project.get("responsibilities")))
    return list(dict.fromkeys(values))


def _values_as_dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _scoring_allowed(cv: dict[str, Any], path: str) -> bool:
    """Fail closed for an explicitly uncertain field."""
    for item in cv.get("uncertain_fields", []):
        if isinstance(item, dict) and item.get("scoring_allowed") is False:
            blocked = _norm(item.get("path"))
            if blocked and (path == blocked or path.startswith(f"{blocked}.") or path.startswith(f"{blocked}[")):
                return False
    return True


def _candidate_groups(cv: dict[str, Any]) -> dict[str, list[str]]:
    skills = cv.get("skills") or {}
    profile = cv.get("candidate_profile") or {}
    projects = [
        project for index, project in enumerate(_values_as_dicts(cv.get("projects")))
        if _scoring_allowed(cv, f"projects[{index}]")
    ]
    technical_skills = [
        item for index, item in enumerate(_values_as_dicts(skills.get("technical_skills")))
        if _scoring_allowed(cv, f"skills.technical_skills[{index}]")
    ]
    tools = [
        item for index, item in enumerate(_values_as_dicts(skills.get("tools")))
        if _scoring_allowed(cv, f"skills.tools[{index}]")
    ]
    project_values = [
        *[value for project in projects for value in _values(project.get("label"))],
        *[value for project in projects for value in _values(project.get("role"))],
        *[value for project in projects for value in _values(project.get("domains"))],
        *[value for project in projects for value in _values(project.get("technologies"))],
        *[value for project in projects for value in _values(project.get("responsibilities"))],
    ]
    project_tools = [
        value for project in projects for value in _values(project.get("technologies"))
    ]
    return {
        # Scoring uses only explicit technical evidence; optional display fields
        # such as soft skills and domain knowledge are intentionally excluded.
        "skills": _values(technical_skills) + _responsibility_values(cv),
        "tools": _values(tools) + project_tools + _responsibility_values(cv),
        "experience": _values(profile.get("total_years_experience")) + _values(cv.get("work_experience")),
        "projects": project_values,
        "education_certifications": _values(cv.get("education")) + _values(cv.get("certifications")),
        "languages": _values(skills.get("languages")) + _values(cv.get("languages")),
    }


def _match(requirements: list[str], candidate: list[str]) -> tuple[list[str], list[str]]:
    matched, missing = [], []
    for requirement in requirements:
        if any(requirement == item or requirement in item or item in requirement for item in candidate):
            matched.append(requirement)
        else:
            missing.append(requirement)
    return matched, missing


def _criterion_score(required: list[str], preferred: list[str], candidate: list[str], *, required_multiplier: float, preferred_multiplier: float) -> dict[str, Any]:
    required_hit, required_missing = _match(required, candidate)
    preferred_hit, preferred_missing = _match(preferred, candidate)
    denominator = len(required) * required_multiplier + len(preferred) * preferred_multiplier
    if not denominator:
        return {
            "score": None,
            "status": "not_specified",
            "required": {"matched": [], "missing": []},
            "preferred": {"matched": [], "missing": []},
            "evidence": [],
            "missing": [],
        }
    score = round((len(required_hit) * required_multiplier + len(preferred_hit) * preferred_multiplier) / denominator * 100, 2)
    return {
        "score": score,
        "status": "scored",
        "required": {"matched": required_hit, "missing": required_missing},
        "preferred": {"matched": preferred_hit, "missing": preferred_missing},
        "evidence": required_hit + preferred_hit,
        "missing": required_missing + preferred_missing,
    }


def _requirement_value(requirement: dict[str, Any]) -> str | None:
    criterion = requirement["criterion"]
    if criterion == "projects":
        return requirement.get("domain") or requirement.get("canonical_name") or requirement.get("name")
    if criterion == "languages":
        return requirement.get("language")
    if criterion == "education":
        return requirement.get("degree") or requirement.get("major") or requirement.get("name")
    return requirement.get("canonical_name") or requirement.get("name")


def _jd_groups(jd: dict[str, Any]) -> dict[str, dict[str, list[str]]]:
    groups = {criterion: {"required": [], "preferred": []} for criterion in CRITERIA}
    for requirement in jd["requirements"]:
        if requirement["criterion"] == "experience":
            continue
        criterion = JD_CRITERION_KEYS.get(requirement["criterion"], requirement["criterion"])
        value = _requirement_value(requirement)
        if value:
            groups[criterion][requirement["priority"]].append(_norm(value))
    return groups


def score_cv(cv: dict[str, Any], jd: dict[str, Any]) -> dict[str, Any]:
    cv_errors = validate_cv_payload(cv)
    if cv_errors:
        raise ValueError("CV_CONTRACT_INVALID: " + "; ".join(cv_errors))
    jd = validate_jd(jd)
    candidates = _candidate_groups(cv)
    groups = _jd_groups(jd)
    policy = jd["scoring_policy"]
    criteria: dict[str, Any] = {}
    for criterion in CRITERIA:
        criteria[criterion] = _criterion_score(
            groups[criterion]["required"], groups[criterion]["preferred"], candidates[criterion],
            required_multiplier=policy["required_multiplier"],
            preferred_multiplier=policy["preferred_multiplier"],
        )
    experience_requirements = [item for item in jd["requirements"] if item["criterion"] == "experience"]
    min_years = max((item["minimum_years"] for item in experience_requirements if item["priority"] == "required"), default=None)
    preferred_years = max((item["minimum_years"] for item in experience_requirements if item["priority"] == "preferred"), default=None)
    years_value = (cv.get("candidate_profile", {}).get("total_years_experience") or {})
    years = years_value.get("value") if isinstance(years_value, dict) else years_value
    if min_years is not None and float(min_years) > 0:
        try:
            experience_score = 100.0 if float(years or 0) >= float(min_years) else float(years or 0) / float(min_years) * 100
        except (TypeError, ValueError, ZeroDivisionError):
            experience_score = 0.0
        criteria["experience"]["score"] = round(max(0.0, min(100.0, experience_score)), 2)
        criteria["experience"]["status"] = "scored"
    elif preferred_years is not None and float(preferred_years) > 0:
        score = 100.0 if float(years or 0) >= float(preferred_years) else float(years or 0) / float(preferred_years) * 100
        criteria["experience"]["score"] = round(max(0.0, min(100.0, score)), 2)
        criteria["experience"]["status"] = "scored"
    active = [key for key in CRITERIA if criteria[key]["score"] is not None]
    active_weight = sum(jd["weights"][key] for key in active)
    effective_weights = {
        key: round(jd["weights"][key] / active_weight, 6) if key in active and active_weight else 0.0
        for key in CRITERIA
    }
    total = round(
        sum(criteria[key]["score"] * effective_weights[key] for key in active), 2
    ) if active else None
    missing = [f"{key}: {item}" for key in CRITERIA for item in criteria[key]["missing"]]
    evidence = [f"{key}: {item}" for key in CRITERIA for item in criteria[key]["evidence"]]
    uncertain = cv.get("uncertain_fields") if isinstance(cv.get("uncertain_fields"), list) else []
    return {
        "document_id": cv.get("document_id"), "jd_id": jd["jd_id"], "score": total,
        "weights": jd["weights"], "effective_weights": effective_weights,
        "active_criteria": active, "active_weight": round(active_weight, 6),
        "criteria": criteria, "evidence": evidence,
        "missing": missing, "uncertain": uncertain,
        "comment": {
            "summary": f"JD match score: {total}/100." if total is not None else "No JD criteria were specified.",
            "strengths": evidence[:5],
            "gaps": [f"Không thấy trong CV: {item}" for item in missing[:5]],
            "interview_questions": [f"Hãy xác minh bằng chứng cho {item}." for item in missing[:3]],
        },
    }


def score_directory(cv_dir: Path, jd: dict[str, Any] | Path) -> list[dict[str, Any]]:
    normalized_jd = validate_jd(json.loads(jd.read_text(encoding="utf-8"))) if isinstance(jd, Path) else validate_jd(jd)
    results = []
    for path in sorted(cv_dir.glob("*.json")):
        if path.name != "manifest.json":
            results.append(score_cv(json.loads(path.read_text(encoding="utf-8")), normalized_jd))
    return sorted(results, key=lambda item: (-(item["score"] if item["score"] is not None else -1), str(item.get("document_id") or "")))
