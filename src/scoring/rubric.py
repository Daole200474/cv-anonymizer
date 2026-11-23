"""Explainable deterministic CV-to-JD scoring and advisory level estimation."""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

from .jd import validate_jd

_EXTRACT_SRC = Path(__file__).resolve().parents[1] / "extract" / "src"
if str(_EXTRACT_SRC) not in sys.path:
    sys.path.insert(0, str(_EXTRACT_SRC))
from cv_extraction.contract.schema import validate_payload as validate_cv_payload  # noqa: E402

CRITERIA = ("skills", "tools", "experience", "projects", "education_certifications", "languages")
JD_CRITERION_KEYS = {"education": "education_certifications", "certifications": "education_certifications"}
LEVEL_FRAMEWORK_PATH = Path(__file__).resolve().parents[2] / "data" / "rubrics" / "candidate-level-framework.json"
# Token-level legacy aliases only used by the Tier-4 token-subset fallback and
# experience scoping. The broader phrase/synonym table is data-driven and lives
# in data/rubrics/matching-aliases.json.
_TOKEN_ALIASES = {"testing": "test", "tested": "test", "tests": "test", "apis": "api", "restful": "rest"}
_MATCHING_ALIASES_PATH = Path(__file__).resolve().parents[2] / "data" / "rubrics" / "matching-aliases.json"


def _load_matching_tables() -> tuple[dict[str, str], dict[str, set[str]]]:
    """Load alias/capability-group tables; degrade to empty when the file is absent."""
    def simple_norm(value: Any) -> str:
        return " ".join(str(value or "").casefold().strip().split())

    try:
        data = json.loads(_MATCHING_ALIASES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, {}
    aliases = {
        simple_norm(key): simple_norm(target)
        for key, target in data.get("aliases", {}).items()
        if simple_norm(key) and simple_norm(target)
    }
    groups = {
        simple_norm(name): {simple_norm(member) for member in members if simple_norm(member)}
        for name, members in data.get("capability_groups", {}).items()
        if simple_norm(name)
    }
    return aliases, groups
_CEFR_RANK = {"a1": 1, "a2": 2, "b1": 3, "b2": 4, "c1": 5, "c2": 6}
_PROFICIENCY_TO_CEFR = {
    "beginner": "a1",
    "elementary": "a2",
    "pre intermediate": "a2",
    "intermediate": "b1",
    "upper intermediate": "b2",
    "advanced": "c1",
    "fluent": "c1",
    "native": "c2",
}
_LEADERSHIP = ("lead", "leader", "quản lý", "trưởng nhóm", "tech lead", "team lead", "manager", "pm", "project manager")
_CROSS_DEPARTMENT = ("liên phòng ban", "liên bộ phận", "cross-department", "cross-functional", "đa bộ phận")
_TESTING_TERMS = {"test", "testing", "automation", "automated", "quality", "qa"}
_DOMAIN_STOPWORDS = {"and", "or", "with", "using", "via", "by"}


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().strip().split())


def _tokens(value: Any) -> set[str]:
    return {_TOKEN_ALIASES.get(token, token) for token in re.findall(r"[a-z0-9+#.]+", _norm(value))}


_ALIAS_TABLE, _CAPABILITY_GROUPS = _load_matching_tables()
_ALIAS_PATTERN = re.compile(
    "|".join(
        f"(?<![a-z0-9+#.]){re.escape(key)}(?![a-z0-9+#.])"
        for key in sorted(_ALIAS_TABLE, key=len, reverse=True)
    )
) if _ALIAS_TABLE else None
_MEMBER_GROUP: dict[str, set[str]] = {}
for _group_name, _group_members in _CAPABILITY_GROUPS.items():
    for _member in _group_members | {_group_name}:
        _MEMBER_GROUP.setdefault(_member, set()).add(_group_name)


def _canonical_phrase(value: Any) -> str:
    """Resolve phrase-level aliases/synonyms (for example 'SQL Server' to 'sql')."""
    text = _norm(value)
    if not text or _ALIAS_PATTERN is None:
        return text
    return _norm(_ALIAS_PATTERN.sub(lambda match: _ALIAS_TABLE[match.group(0)], text))


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _scoring_allowed(cv: dict[str, Any], path: str) -> bool:
    for item in cv.get("uncertain_fields", []):
        if not isinstance(item, dict) or item.get("scoring_allowed") is not False:
            continue
        blocked = _norm(item.get("path"))
        if blocked and (path == blocked or path.startswith(f"{blocked}.") or path.startswith(f"{blocked}[")):
            return False
    return True


def _record(value: Any, path: str, source: dict[str, Any] | None = None) -> dict[str, Any] | None:
    value = _norm(value)
    if not value:
        return None
    return {"value": value, "path": path, "evidence_ids": list((source or {}).get("evidence_ids") or [])}


def _add(items: list[dict[str, Any]], value: Any, path: str, source: dict[str, Any] | None = None) -> None:
    item = _record(value, path, source)
    if item:
        items.append(item)


def _work_duration_years(job: dict[str, Any]) -> float | None:
    """Return a dated work-record duration; never infer it from unrelated total experience."""
    start, end = _month(job.get("start_date")), _month(job.get("end_date"))
    if job.get("is_current") and start:
        end = date.today().replace(day=1)
    if not start or not end or end < start:
        return None
    return round(((end.year - start.year) * 12 + end.month - start.month + 1) / 12, 2)


def _candidate_evidence(cv: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Collect field-level, non-PII evidence. Block extraction fields marked unsafe."""
    groups = {key: [] for key in CRITERIA}
    skills = cv.get("skills") if isinstance(cv.get("skills"), dict) else {}
    for index, item in enumerate(_dicts(skills.get("technical_skills"))):
        path = f"skills.technical_skills[{index}]"
        if _scoring_allowed(cv, path):
            _add(groups["skills"], item.get("canonical_name") or item.get("name"), path, item)
    for index, item in enumerate(_dicts(skills.get("tools"))):
        path = f"skills.tools[{index}]"
        if _scoring_allowed(cv, path):
            _add(groups["tools"], item.get("canonical_name") or item.get("name"), path, item)
    for index, job in enumerate(_dicts(cv.get("work_experience"))):
        path = f"work_experience[{index}]"
        if not _scoring_allowed(cv, path):
            continue
        _add(groups["experience"], job.get("role"), f"{path}.role", job)
        context = [str(job.get("role") or "")]
        for child_index, item in enumerate(_dicts(job.get("responsibilities"))):
            child_path = f"{path}.responsibilities[{child_index}]"
            _add(groups["skills"], item.get("text"), child_path, item)
            _add(groups["tools"], item.get("text"), child_path, item)
            context.append(str(item.get("text") or ""))
        duration = _work_duration_years(job)
        if duration is not None:
            groups["experience"].append({
                "value": duration,
                "path": path,
                "evidence_ids": list(job.get("evidence_ids") or []),
                "context": " ".join(context),
                "source": "dated_work_record",
            })
    profile = cv.get("candidate_profile") if isinstance(cv.get("candidate_profile"), dict) else {}
    years = profile.get("total_years_experience") if isinstance(profile.get("total_years_experience"), dict) else {}
    if _scoring_allowed(cv, "candidate_profile.total_years_experience"):
        try:
            groups["experience"].append({"value": float(years["value"]), "path": "candidate_profile.total_years_experience", "evidence_ids": list(years.get("evidence_ids") or [])})
        except (KeyError, TypeError, ValueError):
            pass
    for index, project in enumerate(_dicts(cv.get("projects"))):
        path = f"projects[{index}]"
        if not _scoring_allowed(cv, path):
            continue
        for field in ("label", "role", "overview"):
            _add(groups["projects"], project.get(field), f"{path}.{field}", project)
        for child_index, value in enumerate(project.get("domains", []) or []):
            _add(groups["projects"], value, f"{path}.domains[{child_index}]", project)
        for child_index, item in enumerate(_dicts(project.get("technologies"))):
            child_path = f"{path}.technologies[{child_index}]"
            value = item.get("canonical_name") or item.get("name")
            _add(groups["projects"], value, child_path, item)
            _add(groups["tools"], value, child_path, item)
        for child_index, item in enumerate(_dicts(project.get("responsibilities"))):
            child_path = f"{path}.responsibilities[{child_index}]"
            _add(groups["projects"], item.get("text"), child_path, item)
            _add(groups["skills"], item.get("text"), child_path, item)
            _add(groups["tools"], item.get("text"), child_path, item)
    for index, item in enumerate(_dicts(cv.get("education"))):
        path = f"education[{index}]"
        if _scoring_allowed(cv, path):
            _add(groups["education_certifications"], item.get("degree"), f"{path}.degree", item)
            _add(groups["education_certifications"], item.get("major"), f"{path}.major", item)
    for index, item in enumerate(_dicts(cv.get("certifications"))):
        path = f"certifications[{index}]"
        if not _scoring_allowed(cv, path):
            continue
        _add(groups["education_certifications"], item.get("name"), f"{path}.name", item)
        test_name = _norm(item.get("name"))
        if "ielts" in test_name or "toeic" in test_name:
            language = _record("english", path, item)
            if language:
                language.update({"test_type": "ielts" if "ielts" in test_name else "toeic", "score": item.get("score"), "cefr": None})
                groups["languages"].append(language)
    for index, item in enumerate(_dicts(skills.get("languages"))):
        path = f"skills.languages[{index}]"
        language = _record(item.get("language"), path, item)
        if language and _scoring_allowed(cv, path):
            language.update({
                "test_type": None,
                "score": item.get("score"),
                "cefr": _norm(item.get("cefr")) or None,
                "proficiency": _norm(item.get("proficiency")) or None,
            })
            groups["languages"].append(language)
    return groups


def _matches(requirement: str, candidate: Any) -> bool:
    """Tiered, deterministic near-identical matcher.

    1. Capability group: requirement and candidate belong to one shared
       capability family (for example 'issue tracking tool' matches 'Jira').
    2. Canonical phrase: alias/synonym resolution (for example 'sql server'
       becomes 'sql') and containment after that resolution.
    3. Exact / substring containment on the normalised phrases.
    4. Token-subset fallback (at least two tokens) for free-form phrases.
    """
    expected, observed = _norm(requirement), _norm(candidate)
    if not expected or not observed:
        return False
    expected_groups = _MEMBER_GROUP.get(expected)
    if expected_groups:
        observed_groups = _MEMBER_GROUP.get(observed)
        if observed_groups is None:
            observed_groups = _MEMBER_GROUP.get(_canonical_phrase(observed))
        if observed_groups and expected_groups.intersection(observed_groups):
            return True
    canonical_expected, canonical_observed = _canonical_phrase(expected), _canonical_phrase(observed)
    if canonical_expected == canonical_observed:
        return True
    if canonical_expected in canonical_observed or canonical_observed in canonical_expected:
        return True
    if expected == observed or expected in observed or observed in expected:
        return True
    wanted, found = _tokens(expected), _tokens(observed)
    return len(wanted) >= 2 and wanted.issubset(found)


def _label(requirement: dict[str, Any]) -> str:
    for field in ("canonical_name", "name", "domain", "language", "degree", "major"):
        if requirement.get(field):
            return str(requirement[field])
    return f"{requirement.get('minimum_years')} years experience" if requirement.get("minimum_years") is not None else requirement["id"]


def _generic_result(requirement: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    label = _label(requirement)
    alternatives = requirement.get("alternatives") or []
    minimum_matches = requirement.get("minimum_matches")
    if alternatives:
        matched_alternatives: list[str] = []
        evidence: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        for alternative in alternatives:
            matched = [item for item in items if _matches(alternative, item.get("value"))]
            if not matched:
                continue
            matched_alternatives.append(str(alternative))
            for item in matched:
                path = str(item.get("path") or "")
                if path not in seen_paths:
                    evidence.append(item)
                    seen_paths.add(path)
        required = int(minimum_matches or len(alternatives))
        status = "matched" if len(matched_alternatives) >= required else "not_matched"
        gap = None if status == "matched" else (
            f"Có {len(matched_alternatives)}/{required} lựa chọn phù hợp: "
            f"{', '.join(matched_alternatives) if matched_alternatives else 'chưa có bằng chứng'}"
        )
        return {
            "id": requirement["id"], "criterion": requirement["criterion"],
            "priority": requirement["priority"], "requirement": label,
            "status": status, "evidence": evidence, "gap": gap,
            "matched_alternatives": matched_alternatives,
            "minimum_matches": required,
        }
    evidence = [item for item in items if _matches(label, item.get("value"))]
    return {"id": requirement["id"], "criterion": requirement["criterion"], "priority": requirement["priority"], "requirement": label, "status": "matched" if evidence else "not_evidenced", "evidence": evidence, "gap": None if evidence else f"Không thấy bằng chứng cho: {label}"}


def _scoped_experience_matches(requirement: dict[str, Any], item: dict[str, Any]) -> bool:
    """Match a narrow experience requirement to one dated work record.

    A JD can name multiple equivalent domain technologies (for example Python or
    JavaScript). At least one domain term and one specialty term must appear in
    the same work record. This deliberately avoids converting total QA years
    into proof of a narrower coding specialty.
    """
    context = _tokens(item.get("context"))
    domain = _tokens(requirement.get("domain")).difference(_DOMAIN_STOPWORDS)
    specialty = _tokens(requirement.get("canonical_name") or requirement.get("name"))
    if not context or not domain or not domain.intersection(context):
        return False
    testing_specialty = specialty.intersection(_TESTING_TERMS)
    return bool(testing_specialty.intersection(context)) if testing_specialty else bool(specialty.intersection(context))


def _experience_result(requirement: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    alternatives = requirement.get("alternatives") or []
    if alternatives:
        return _experience_choice_result(requirement, items)
    minimum = requirement.get("minimum_years")
    scoped = requirement.get("experience_scope") == "evidence_scoped"
    values = [item for item in items if isinstance(item.get("value"), (int, float))]
    if scoped:
        values = [item for item in values if item.get("source") == "dated_work_record" and _scoped_experience_matches(requirement, item)]
    label = _label(requirement)
    if not values:
        status, gap = "not_evidenced", f"Không thấy bằng chứng cho: {label}"
    else:
        observed = round(sum(float(item["value"]) for item in values), 2) if scoped else max(float(item["value"]) for item in values)
        status = "matched" if minimum is None or observed >= float(minimum) else "not_matched"
        gap = None if status == "matched" else f"Có {observed:g} năm bằng chứng phù hợp, thấp hơn yêu cầu {float(minimum):g} năm"
    return {"id": requirement["id"], "criterion": "experience", "priority": requirement["priority"], "requirement": label, "status": status, "evidence": values, "gap": gap}


def _experience_choice_result(requirement: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    """Score ``N years in A or B`` using dated records for each named option."""
    minimum = float(requirement.get("minimum_years") or 0)
    alternatives = [str(value) for value in requirement.get("alternatives") or []]
    required = int(requirement.get("minimum_matches") or len(alternatives))
    matched_alternatives: list[str] = []
    evidence: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for alternative in alternatives:
        matching = [
            item for item in items
            if item.get("source") == "dated_work_record" and _matches(alternative, item.get("context"))
        ]
        observed = round(sum(float(item["value"]) for item in matching), 2)
        if observed < minimum:
            continue
        matched_alternatives.append(alternative)
        for item in matching:
            path = str(item.get("path") or "")
            if path not in seen_paths:
                evidence.append(item)
                seen_paths.add(path)
    status = "matched" if len(matched_alternatives) >= required else "not_matched"
    gap = None if status == "matched" else (
        f"Có {len(matched_alternatives)}/{required} lựa chọn đủ {minimum:g} năm: "
        f"{', '.join(matched_alternatives) if matched_alternatives else 'chưa có bằng chứng'}"
    )
    return {
        "id": requirement["id"], "criterion": "experience", "priority": requirement["priority"],
        "requirement": _label(requirement), "status": status, "evidence": evidence, "gap": gap,
        "matched_alternatives": matched_alternatives, "minimum_matches": required,
    }


def _language_cefr(item: dict[str, Any]) -> str | None:
    """Use an explicit CEFR value first, then a conservative named-level mapping."""
    explicit = _norm(item.get("cefr"))
    if explicit in _CEFR_RANK:
        return explicit
    return _PROFICIENCY_TO_CEFR.get(_norm(item.get("proficiency")))


def _language_result(requirement: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    label = requirement.get("language") or _label(requirement)
    evidence = [item for item in items if _matches(label, item.get("value"))]
    min_score, score_type, min_cefr = requirement.get("minimum_score"), _norm(requirement.get("score_type")), _norm(requirement.get("minimum_cefr"))
    if not evidence:
        status, gap = "not_evidenced", f"Không thấy bằng chứng cho: {label}"
    elif min_score is not None:
        scored = [item for item in evidence if _norm(item.get("test_type")) == score_type and isinstance(item.get("score"), (int, float))]
        if not scored:
            status, gap = "not_evidenced", f"Chưa có {score_type.upper()} với điểm số rõ ràng"
        else:
            evidence, observed = scored, max(float(item["score"]) for item in scored)
            status = "matched" if observed >= float(min_score) else "not_matched"
            gap = None if status == "matched" else f"{score_type.upper()} {observed:g} thấp hơn yêu cầu {float(min_score):g}"
    elif min_cefr:
        ranked = [(item, _language_cefr(item)) for item in evidence]
        ranked = [(item, cefr) for item, cefr in ranked if cefr is not None]
        if not ranked:
            status, gap = "not_evidenced", f"Chưa có mức ngoại ngữ hoặc CEFR rõ ràng cho {label}"
        else:
            observed = max(_CEFR_RANK[cefr] for _, cefr in ranked)
            status = "matched" if observed >= _CEFR_RANK.get(min_cefr, 99) else "not_matched"
            gap = None if status == "matched" else f"CEFR thấp hơn yêu cầu {min_cefr.upper()}"
    else:
        status, gap = "matched", None
    return {"id": requirement["id"], "criterion": "languages", "priority": requirement["priority"], "requirement": label, "status": status, "evidence": evidence, "gap": gap}


def _evaluate(requirement: dict[str, Any], candidates: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    if requirement["criterion"] == "experience":
        return _experience_result(requirement, candidates["experience"])
    if requirement["criterion"] == "languages":
        return _language_result(requirement, candidates["languages"])
    return _generic_result(requirement, candidates[JD_CRITERION_KEYS.get(requirement["criterion"], requirement["criterion"])])


def _criteria(results: list[dict[str, Any]], policy: dict[str, Any]) -> dict[str, dict[str, Any]]:
    output = {}
    for criterion in CRITERIA:
        related = [item for item in results if JD_CRITERION_KEYS.get(item["criterion"], item["criterion"]) == criterion]
        if not related:
            output[criterion] = {"score": None, "status": "not_specified", "required": {"matched": [], "missing": []}, "preferred": {"matched": [], "missing": []}, "evidence": [], "missing": []}
            continue
        denominator = sum(float(policy["required_multiplier"] if item["priority"] == "required" else policy["preferred_multiplier"]) for item in related)
        numerator = sum(float(policy["required_multiplier"] if item["priority"] == "required" else policy["preferred_multiplier"]) for item in related if item["status"] == "matched")
        output[criterion] = {
            "score": round(numerator / denominator * 100, 2), "status": "scored",
            "required": {"matched": [item["requirement"] for item in related if item["priority"] == "required" and item["status"] == "matched"], "missing": [item["requirement"] for item in related if item["priority"] == "required" and item["status"] != "matched"]},
            "preferred": {"matched": [item["requirement"] for item in related if item["priority"] == "preferred" and item["status"] == "matched"], "missing": [item["requirement"] for item in related if item["priority"] == "preferred" and item["status"] != "matched"]},
            "evidence": [evidence for item in related if item["status"] == "matched" for evidence in item["evidence"]],
            "missing": [item["requirement"] for item in related if item["status"] != "matched"],
        }
    return output


def _month(value: Any) -> date | None:
    match = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", str(value or ""))
    return date(int(match.group(1)), int(match.group(2) or 1), 1) if match else None


def _estimate_level(cv: dict[str, Any]) -> dict[str, Any]:
    """Return advisory level only; absent CV evidence never becomes a negative result."""
    try:
        levels = json.loads(LEVEL_FRAMEWORK_PATH.read_text(encoding="utf-8"))["ranking_levels"]
    except (OSError, json.JSONDecodeError, KeyError):
        return {"status": "unavailable", "level": None, "confidence": None, "evidence": [], "not_evidenced": [], "criteria": []}
    profile = cv.get("candidate_profile") if isinstance(cv.get("candidate_profile"), dict) else {}
    try:
        years = float((profile.get("total_years_experience") or {}).get("value"))
    except (TypeError, ValueError, AttributeError):
        years = None
    projects = _dicts(cv.get("projects"))
    today = date.today()
    leaders = [float(item["team_size"]) for item in projects if isinstance(item.get("team_size"), (int, float)) and any(token in _norm(item.get("role")) for token in _LEADERSHIP)]
    medium = managed = cross = 0
    for item in projects:
        start, end = _month(item.get("start_date")), _month(item.get("end_date"))
        end = today if item.get("is_current") and start else end
        is_medium = bool(start and end and 6 <= (end.year - start.year) * 12 + end.month - start.month <= 12)
        role = _norm(item.get("role"))
        text = _norm(" ".join(
            [str(item.get(key) or "") for key in ("label", "overview", "role")]
            + [str(value) for value in item.get("domains", []) or []]
        ))
        medium += int(is_medium)
        managed += int(is_medium and any(token in role for token in _LEADERSHIP))
        cross += int(any(token in text for token in _CROSS_DEPARTMENT))
    assessed = []
    for level in levels:
        criteria = level.get("cv_scorable_criteria", {})
        checks = []
        def check(name: str, threshold: Any, observed: Any) -> None:
            if threshold is not None:
                checks.append({"criterion": name, "threshold": threshold, "observed": observed, "status": "not_evidenced" if observed is None else ("matched" if observed >= threshold else "not_matched")})
        check("experience", criteria.get("derived_years"), years)
        check("leadership_team_size", criteria.get("min_team_size"), max(leaders) if leaders else None)
        check("medium_term_projects", criteria.get("minimum_medium_term_project_evidence"), medium if medium else None)
        check("managed_medium_term_projects", criteria.get("min_projects_managed"), managed if managed else None)
        check("cross_department_projects", criteria.get("minimum_cross_department_project_evidence"), cross if cross else None)
        matched = [item for item in checks if item["status"] == "matched"]
        contradicted = [item for item in checks if item["status"] == "not_matched"]
        missing = [item for item in checks if item["status"] == "not_evidenced"]
        if matched and not contradicted:
            assessed.append((level, checks, matched, missing))
    if not assessed:
        return {"status": "not_determined", "level": None, "confidence": 0.0, "evidence": [], "not_evidenced": [], "criteria": []}
    level, checks, matched, missing = max(assessed, key=lambda item: item[0].get("rank_order", -1))
    return {"status": "advisory", "level": level.get("title"), "level_id": level.get("level_id"), "confidence": round(len(matched) / (len(matched) + len(missing)), 2), "evidence": matched, "not_evidenced": missing, "criteria": checks}


def score_cv(cv: dict[str, Any], jd: dict[str, Any]) -> dict[str, Any]:
    errors = validate_cv_payload(cv)
    if errors:
        raise ValueError("CV_CONTRACT_INVALID: " + "; ".join(errors))
    jd = validate_jd(jd)
    candidates = _candidate_evidence(cv)
    results = [_evaluate(item, candidates) for item in jd["requirements"]]
    criteria = _criteria(results, jd["scoring_policy"])
    active = [key for key in CRITERIA if criteria[key]["score"] is not None]
    active_weight = sum(jd["weights"][key] for key in active)
    effective = {key: round(jd["weights"][key] / active_weight, 6) if key in active and active_weight else 0.0 for key in CRITERIA}
    total = round(sum(criteria[key]["score"] * effective[key] for key in active), 2) if active else None
    matched, gaps = [item for item in results if item["status"] == "matched"], [item for item in results if item["status"] != "matched"]
    evidence = [f"{JD_CRITERION_KEYS.get(item['criterion'], item['criterion'])}: {item['requirement']}" for item in matched]
    missing = [f"{JD_CRITERION_KEYS.get(item['criterion'], item['criterion'])}: {item['requirement']}" for item in gaps]
    return {"document_id": cv.get("document_id"), "jd_id": jd["jd_id"], "overall_fit_percent": total, "score": total, "axis_scores": {key: criteria[key]["score"] for key in CRITERIA}, "weights": jd["weights"], "effective_weights": effective, "active_criteria": active, "active_weight": round(active_weight, 6), "criteria": criteria, "requirement_results": results, "evidence": evidence, "evidence_items": [evidence_item for item in matched for evidence_item in item["evidence"]], "missing": missing, "gaps": [{"id": item["id"], "status": item["status"], "message": item["gap"]} for item in gaps], "uncertain": cv.get("uncertain_fields") if isinstance(cv.get("uncertain_fields"), list) else [], "estimated_level": _estimate_level(cv), "comment": {"summary": f"JD match score: {total}/100." if total is not None else "No JD criteria were specified.", "strengths": evidence[:5], "gaps": [item["gap"] for item in gaps if item["gap"]][:5], "interview_questions": [f"Hãy xác minh: {item['requirement']}." for item in gaps[:3]]}}


def score_directory(cv_dir: Path, jd: dict[str, Any] | Path) -> list[dict[str, Any]]:
    normalized_jd = validate_jd(json.loads(jd.read_text(encoding="utf-8"))) if isinstance(jd, Path) else validate_jd(jd)
    results = [score_cv(json.loads(path.read_text(encoding="utf-8")), normalized_jd) for path in sorted(cv_dir.glob("*.json")) if path.name != "manifest.json"]
    return sorted(results, key=lambda item: (-(item["score"] if item["score"] is not None else -1), str(item.get("document_id") or "")))
