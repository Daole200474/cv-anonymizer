from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _terms(values: list[str]) -> set[str]:
    return {str(value).casefold().strip() for value in values if str(value).strip()}


def score_cv(cv: dict[str, Any], jd: dict[str, Any]) -> dict[str, Any]:
    skills = cv.get("skills", {})
    candidate = _terms(skills.get("technical_skills", []) + skills.get("tools", []) + skills.get("domain_knowledge", []))
    required = _terms(jd.get("required_skills", []))
    preferred = _terms(jd.get("preferred_skills", []))
    required_hit = sorted(candidate & required)
    preferred_hit = sorted(candidate & preferred)
    required_missing = sorted(required - candidate)
    experience = cv.get("work_experience", [])
    years_field = cv.get("candidate_profile", {}).get("total_years_experience", 0)
    years = years_field.get("value", 0) if isinstance(years_field, dict) else years_field
    years = years or 0
    min_years = float(jd.get("minimum_years_experience", 0) or 0)
    experience_score = min(1.0, float(years) / min_years) if min_years else (1.0 if experience else 0.0)
    skill_score = (len(required_hit) / len(required)) if required else 1.0
    preferred_score = (len(preferred_hit) / len(preferred)) if preferred else 1.0
    education_score = 1.0 if cv.get("education") else 0.0
    weights = jd.get("weights", {"required_skills": 0.5, "preferred_skills": 0.15, "experience": 0.25, "education": 0.1})
    total = round(100 * (weights.get("required_skills", 0) * skill_score + weights.get("preferred_skills", 0) * preferred_score + weights.get("experience", 0) * experience_score + weights.get("education", 0) * education_score), 2)
    evidence = [f"required skill: {x}" for x in required_hit] + [f"preferred skill: {x}" for x in preferred_hit]
    missing = [f"required skill not found: {x}" for x in required_missing]
    return {
        "document_id": cv.get("document_id"), "score": total,
        "criteria": {"required_skills": round(skill_score * 100, 2), "preferred_skills": round(preferred_score * 100, 2), "experience": round(experience_score * 100, 2), "education": round(education_score * 100, 2)},
        "evidence": evidence, "missing": missing,
        "comment": {"summary": f"Match score: {total}/100.", "strengths": evidence[:5], "gaps": missing[:5], "interview_questions": [f"Please clarify evidence for {x}." for x in required_missing[:3]]},
    }


def score_directory(cv_dir: Path, jd_path: Path) -> list[dict[str, Any]]:
    jd = json.loads(jd_path.read_text(encoding="utf-8"))
    results = [score_cv(json.loads(path.read_text(encoding="utf-8")), jd) for path in sorted(cv_dir.glob("*.json")) if path.name != "manifest.json"]
    return sorted(results, key=lambda item: (-item["score"], item.get("document_id", "")))
