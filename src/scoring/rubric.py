"""Explainable deterministic and local-semantic CV-to-JD scoring and advisory level estimation."""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from .jd import validate_jd
from .evidence_rules import positive_evidence_text, union_experience_years
from .language_certificates import language_certificate_evidence
from src.common.language_capabilities import language_mentions, language_skills, expanded_skills, SKILL_LABELS, expand_language_requirements
from .semantic import (
    DEFAULT_SEMANTIC_THRESHOLD,
    NullSemanticMatcher,
    SemanticMatcher,
    candidate_spans,
    get_default_semantic_matcher,
)

_EXTRACT_SRC = Path(__file__).resolve().parents[1] / "extract" / "src"
if str(_EXTRACT_SRC) not in sys.path:
    sys.path.insert(0, str(_EXTRACT_SRC))
from cv_extraction.contract.schema import validate_payload as validate_cv_payload  # noqa: E402

CRITERIA = ("experience", "skills", "tools", "education", "certifications", "languages")
JD_CRITERION_KEYS = {key: key for key in CRITERIA}
LEVEL_FRAMEWORK_PATH = Path(__file__).resolve().parents[2] / "data" / "rubrics" / "candidate-level-framework.json"
_TOKEN_ALIASES = {
    "testing": "test",
    "tested": "test",
    "tests": "test",
    "tester": "test",
    "apis": "api",
    "restful": "rest",
    "automated": "automation",
    "automating": "automation",
    "developed": "development",
    "developing": "development",
    "databases": "database",
    "services": "service",
    "systems": "system",
    "applications": "application",
}
_MATCHING_ALIASES_PATH = Path(__file__).resolve().parents[2] / "data" / "rubrics" / "matching-aliases.json"
_STOPWORDS = {
    "and", "or", "with", "using", "via", "by", "in", "of", "for", "the", "a", "an", "to", "on",
    "và", "hoặc", "với", "bằng", "trong", "của", "cho", "các", "những", "trên", "có", "về",
}
_TOKEN_RE = re.compile(r"\.[a-z0-9]+|[^\W_]+(?:\.[^\W_]+)*(?:\+\+|#)?", re.UNICODE)


def _resolve_alias_targets(aliases: dict[str, str]) -> dict[str, str]:
    """Flatten whole-term synonym chains once, including deterministic cycles.

    Capability parent/member relationships never enter this graph. Self-aliases
    remain canonical; a cycle of declared synonyms uses its smallest term.
    """
    resolved: dict[str, str] = {}
    for start in aliases:
        if start in resolved:
            continue
        path: list[str] = []
        positions: dict[str, int] = {}
        current = start
        while current in aliases and current not in resolved:
            if current in positions:
                terminal = min(path[positions[current]:])
                break
            positions[current] = len(path)
            path.append(current)
            if aliases[current] == current:
                terminal = current
                break
            current = aliases[current]
        else:
            terminal = resolved.get(current, current)
        for term in reversed(path):
            resolved[term] = terminal
    return resolved


def _load_matching_tables() -> tuple[dict[str, str], dict[str, set[str]], set[str]]:
    """Load alias, capability-group and distinct-entity tables; degrade safely when absent."""

    def simple_norm(value: Any) -> str:
        return _norm(value)

    try:
        data = json.loads(_MATCHING_ALIASES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, {}, set()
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
    distinct = {
        simple_norm(entity)
        for entity in data.get("distinct_entities", [])
        if simple_norm(entity)
    }
    return _resolve_alias_targets(aliases), groups, distinct


_CEFR_RANK = {"a1": 1, "a2": 2, "b1": 3, "b2": 4, "c1": 5, "c2": 6}
_PROFICIENCY_TO_CEFR = {
    "beginner": "a1",
    "basic": "a1",
    "sơ cấp": "a1",
    "cơ bản": "a1",
    "elementary": "a2",
    "pre intermediate": "a2",
    "pre-intermediate": "a2",
    "giao tiếp cơ bản": "a2",
    "intermediate": "b1",
    "working proficiency": "b1",
    "limited working": "b1",
    "trung cấp": "b1",
    "đọc hiểu tài liệu": "b1",
    "giao tiếp khá": "b1",
    "upper intermediate": "b2",
    "upper-intermediate": "b2",
    "professional": "b2",
    "professional working": "b2",
    "khá": "b2",
    "advanced": "c1",
    "fluent": "c1",
    "full professional": "c1",
    "thành thạo": "c1",
    "lưu loát": "c1",
    "native": "c2",
    "bilingual": "c2",
    "bản ngữ": "c2",
}
_FLUENT_PROFICIENCY_LEVELS = {
    "advanced",
    "fluent",
    "full professional",
    "thành thạo",
    "lưu loát",
    "native",
    "bilingual",
    "bản ngữ",
}
_FLUENT_PROFICIENCY_SKILLS = ("communication", "listening", "reading", "speaking", "writing")
_LEADERSHIP = ("lead", "leader", "quản lý", "trưởng nhóm", "tech lead", "team lead", "manager", "pm", "project manager")
_CROSS_DEPARTMENT = ("liên phòng ban", "liên bộ phận", "cross-department", "cross-functional", "đa bộ phận")
_EXP_BOILERPLATE_RE = re.compile(
    r"^(?:(?:hands[- ]on|practical|proven|relevant|solid|working)\s+)?"
    r"(?:experience\s+(?:in|with|of|on)\s+|kinh\s+nghiệm\s+(?:thực\s+tế\s+)?(?:trong\s+(?:lĩnh\s+vực\s+)?|làm\s+việc\s+(?:với\s+|trong\s+)?|về\s+))"
    r"|\s+experience$",
    re.IGNORECASE | re.UNICODE,
)
_OR_SPLIT_RE = re.compile(r"\s+(?:or|hoặc)\s+", re.IGNORECASE | re.UNICODE)
_DOMAIN_STOPWORDS = {"and", "or", "with", "using", "via", "by", "và", "hoặc"}
_EXPERIENCE_GENERIC_TOKENS = {
    "experience", "kinh", "nghiệm", "phát", "triển", "development", "developing",
    "developer", "làm", "việc", "coding",
}
_DEVELOPMENT_ACTION = (
    r"(?:built|build(?:ing)?|develop(?:ed|ing)?|implement(?:ed|ing)?|design(?:ed|ing)?|"
    r"maintain(?:ed|ing)?|worked?\s+on|phát\s+triển|xây\s+dựng|thiết\s+kế|triển\s+khai|bảo\s+trì)"
    r"\s+(?:(?:the|a|an|new|các|một)\s+)?"
    r"(?:(?:services?|systems?|applications?|dịch\s+vụ|hệ\s+thống|ứng\s+dụng)\s+)?"
)
# Tools and certifications are concrete named artifacts -> matched deterministically via tiers 1..4 only.
_SEMANTIC_CRITERIA = {"skills", "education"}
_DEGREE_RANK = {"associate": 1, "bachelor": 2, "master": 3, "phd": 4}
_DEGREE_LEVELS = set(_DEGREE_RANK)
_EDUCATION_MAJOR_EXTRACT_RE = re.compile(
    r"(?:chuyên\s+ngành|ngành|\bin\b|\bof\b)\s+(?P<major>.+)$",
    re.IGNORECASE | re.UNICODE,
)
_EDUCATION_MAJOR_SPLIT_RE = re.compile(
    r"\s*(?:,|;|/|\bor\b|\bhoặc\b|\band\b(?=\s+(?:a\s+)?related\b))\s*",
    re.IGNORECASE | re.UNICODE,
)
_EDUCATION_RELATED_BOILERPLATE_RE = re.compile(
    r"^(?:(?:các\s+)?(?:chuyên\s+ngành|ngành|lĩnh\s+vực)\s+liên\s+quan|liên\s+quan|tương\s+đương|trở\s+lên|(?:a\s+)?related\s+(?:fields?|disciplines?|majors?)|equivalent|or\s+higher)$",
    re.IGNORECASE | re.UNICODE,
)
# Disjoint compound names where the shorter token alone must not match the compound product.
_COMPOUND_EXCLUSIONS = {
    ("software testing life cycle", "agile"),
    ("agile", "software testing life cycle"),
    ("react", "react native"),
    ("java", "javascript"),
    ("c", "c#"),
    ("c", "c++"),
}
_EXCLUSIVE_QUALIFIER_FAMILIES: tuple[tuple[set[str], ...], ...] = (
    ({"manual"}, {"automation"}),
    ({"associate"}, {"bachelor"}, {"master"}, {"phd"}),
    ({"unit"}, {"integration"}, {"regression"}, {"performance", "load", "stress"}, {"security", "penetration"}, {"usability"}, {"compatibility"}),
    ({"ui", "gui"}, {"api"}, {"mobile"}),
    ({"frontend"}, {"backend"}),
    ({"ios"}, {"android"}),
)
# High-specificity requirement tokens that must be explicitly evidenced rather than inferred loosely.
_REQUIRED_MODIFIER_TOKENS = {"automation", "security", "penetration", "performance", "load", "api"}
_MOBILE_SURFACE_TOKENS = {"mobile", "android", "ios", "smartphone", "tablet", "appium", "flutter", "xcode"}
_UI_SURFACE_TOKENS = {
    "ui", "ux", "gui", "web", "website", "webapp", "browser", "browsers",
    "frontend", "screen", "screens", "layout", "interface", "responsive", "giao", "diện",
}
_TESTING_CONTEXT_TOKENS = {
    "test", "testing", "qa", "qc", "bug", "bugs", "defect", "defects", "verify", "verified",
    "verification", "validate", "validation", "checklist", "checklists", "uat", "kiểm", "lỗi",
}


def _has_conflicting_qualifiers(expected_tokens: set[str], observed_tokens: set[str]) -> bool:
    """Block semantic matching when JD and CV name mutually-exclusive qualifiers or drop critical modifiers."""
    if (expected_tokens & _REQUIRED_MODIFIER_TOKENS) and not ((expected_tokens & _REQUIRED_MODIFIER_TOKENS) <= observed_tokens):
        return True
    if "mobile" in expected_tokens and not (observed_tokens & _MOBILE_SURFACE_TOKENS):
        return True
    elif "ui" in expected_tokens and not (observed_tokens & _UI_SURFACE_TOKENS):
        return True
    if "test" in expected_tokens and not (observed_tokens & _TESTING_CONTEXT_TOKENS):
        return True
    for family in _EXCLUSIVE_QUALIFIER_FAMILIES:
        exp_hits = {idx for idx, bucket in enumerate(family) if expected_tokens & bucket}
        obs_hits = {idx for idx, bucket in enumerate(family) if observed_tokens & bucket}
        if exp_hits and obs_hits and not (exp_hits & obs_hits):
            return True
    return False


# Necessary scope evidence for semantic fallback, not new aliases or sufficient
# matches. Related topics still need a model score after these checks pass.
_SEMANTIC_SCOPE_CHECKS = (
    (r"\bdatabase\b|\bschema\b|\bsql\b|co so du lieu|\bcsdl\b",
     r"database|schema|\bsql\b|postgres|mysql|relational|\btables?\b|co so du lieu|\bcsdl\b"),
    (r"(?:database|schema).{0,25}design|design.{0,25}(?:database|schema)",
     r"design|schema|modeling|modelling|normaliz|relationships|thiet ke"),
    (r"quer(?:y|ying) optimization|toi uu.{0,20}truy van",
     r"(?=.*(?:quer|\bsql\b|truy van))(?=.*(?:optim|performance|toi uu))"),
    (r"\bmigration\b",
     r"\bmigrat|\bmov(?:e|ed|ing)\b.{0,50}(?:records|data|sql)|di chuyen|chuyen doi"),
    (r"data structures|\balgorithms?\b",
     r"data structures|\balgorithms?\b|\barrays?\b|hash|\btrees?\b|sorting|searching|cau truc du lieu|thuat toan"),
    (r"\bdesign patterns?\b|\bdesign_pattern\b",
     r"\bpatterns?\b|singleton|observer|factory|strategy|decorator|page object"),
    (r"\bunit\b",
     r"\bunit\b|\bisolated\b|individual.{0,30}(?:functions?|methods?|components?)|don vi|rieng le"),
    (r"\btest\b.{0,20}\bcode\b|\bcode\b.{0,20}\btest\b",
     r"\bscripts?\b|\bcode\b|programmed|coding|lap trinh|viet ma"),
    (r"test planning|test plan|ke hoach kiem thu",
     r"\bplan|strategy|\bscope\b|schedul|timeline|resources|estimat|ke hoach"),
    (r"test case design|design.{0,15}test cases",
     r"design|creat|develop|deriv|author|writ|wrote|thiet ke|xay dung|viet"),
    (r"test.{0,25}techniques?",
     r"technique|boundary|partition|equivalence|decision table|risk.based|pairwise|state transition|black.box|white.box|experience.based"),
    (r"requirement analysis|phan tich yeu cau",
     r"requirements?|specifications?|\bsrs\b|\bbrd\b|user stor|yeu cau"),
    (r"\bcoverage\b",
     r"\bcover|traceab|bao phu|truy vet|all requirements|all branches"),
    (r"code review|(?:merge|pull) request",
     r"code review|review.{0,15}code|(?:merge|pull) request|kiem tra ma|danh gia ma"),
    (r"\brest\b.{0,10}\bapi\b",
     r"\brest\b|\brestful\b|(?=.*\bhttp\b)(?=.*(?:resources?|verbs|stateless))"),
    (r"web operation principles",
     r"\bhttp\b|request.response|browser rendering|client.server|\bdns\b|web protocol"),
    (r"browser differences|cross.browser",
     r"\bbrowsers?\b|chrome|firefox|safari|edge|trinh duyet"),
)
_SEMANTIC_NAMED_METHODS = ("gitflow", "jwt", "oauth2", "openid connect")


def _semantic_scope_supported(requirement: str, candidate: str) -> bool:
    """A similarity score cannot invent a specific method, task or qualifier."""
    for method in _SEMANTIC_NAMED_METHODS:
        tokens = _token_list(_canonical_phrase(method))
        if tokens and _contains_token_sequence(tokens, _token_list(requirement)):
            if not _contains_token_sequence(tokens, _token_list(candidate)):
                return False

    def fold(text: str) -> str:
        return "".join(
            char for char in unicodedata.normalize("NFKD", text.replace("đ", "d"))
            if not unicodedata.combining(char)
        ).casefold()

    expected, observed = fold(requirement), fold(candidate)
    for required_scope, supporting_scope in _SEMANTIC_SCOPE_CHECKS:
        if re.search(required_scope, expected) and not re.search(supporting_scope, observed):
            return False
    if re.search(r"\bai\b.{0,25}(?:coding|programming)|(?:coding|programming).{0,25}\bai\b", expected):
        assistant = re.search(r"\bai\b|copilot|chatgpt|cursor|gemini|claude|codex", observed)
        coding = re.search(r"\bcode\b|coding|programming|ma nguon|viet ma", observed)
        assistive_use = re.search(r"assist|support|\bused?\b|using|\bwith\b|copilot|ho tro|su dung", observed)
        if not (assistant and coding and assistive_use):
            return False
    if re.search(r"(?:software )?testing process|testing life.?cycle", expected):
        explicit_process = re.search(r"process|life.?cycle|\bstlc\b|\bstages?\b|quy trinh|vong doi", observed)
        lifecycle_tasks = all(re.search(pattern, observed) for pattern in (
            r"plan|design|analy", r"execut|perform", r"report|defect|review",
        ))
        if not (explicit_process or lifecycle_tasks):
            return False
    return True


def _norm(value: Any) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).casefold().strip().split())


def _boundary_pattern(keys: list[str]) -> re.Pattern[str] | None:
    if not keys:
        return None
    ordered = sorted(keys, key=len, reverse=True)
    body = "|".join(re.escape(key) for key in ordered)
    return re.compile(rf"(?<![^\W_+#]|(?<=[a-z0-9])\.)(?:{body})(?![^\W_+#]|\.[a-z0-9])", re.UNICODE)


_ALIAS_TABLE, _CAPABILITY_GROUPS, _RAW_DISTINCT_ENTITIES = _load_matching_tables()
_ALIAS_PATTERN = _boundary_pattern(list(set(_ALIAS_TABLE) | set(_ALIAS_TABLE.values())))


def _canonical_phrase(value: Any) -> str:
    """Resolve phrase-level aliases/synonyms on Unicode word boundaries."""
    text = _norm(value)
    if not text or _ALIAS_PATTERN is None:
        return text
    return _norm(_ALIAS_PATTERN.sub(lambda match: _ALIAS_TABLE.get(match.group(0), match.group(0)), text))


_DISTINCT_ENTITIES: set[str] = {_canonical_phrase(item) for item in _RAW_DISTINCT_ENTITIES if _canonical_phrase(item)}
_ENTITY_PATTERN = _boundary_pattern(list(_DISTINCT_ENTITIES))
_CANONICAL_CAPABILITY_GROUPS: dict[str, set[str]] = {}
for _group_name, _members in _CAPABILITY_GROUPS.items():
    _norm_members = {_canonical_phrase(member) for member in _members if _canonical_phrase(member)} | set(_members)
    _CANONICAL_CAPABILITY_GROUPS[_group_name] = _norm_members
    _CANONICAL_CAPABILITY_GROUPS[_canonical_phrase(_group_name)] = _norm_members


def _token_list(value: Any) -> list[str]:
    return [_TOKEN_ALIASES.get(token, token) for token in _TOKEN_RE.findall(_norm(value))]


def _tokens(value: Any) -> set[str]:
    return set(_token_list(value))


def _significant_tokens(value: Any) -> set[str]:
    return {token for token in _token_list(value) if token not in _STOPWORDS}


def _extract_entities(canonical_text: str) -> set[str]:
    if not canonical_text or _ENTITY_PATTERN is None:
        return set()
    return {match.group(0) for match in _ENTITY_PATTERN.finditer(canonical_text)}


def _contains_token_sequence(needle: list[str], haystack: list[str]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    width = len(needle)
    return any(haystack[idx : idx + width] == needle for idx in range(len(haystack) - width + 1))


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
    raw = str(value or "").strip()
    normed = _norm(raw)
    if not normed:
        return None
    return {
        "value": normed,
        "raw_value": raw,
        "path": path,
        "evidence_ids": list((source or {}).get("evidence_ids") or []),
    }


def _add(items: list[dict[str, Any]], value: Any, path: str, source: dict[str, Any] | None = None) -> None:
    item = _record(value, path, source)
    if item:
        items.append(item)


def _work_month_range(job: dict[str, Any]) -> tuple[int, int] | None:
    """Return inclusive dated month bounds, never inferred from total years."""
    start, end = _month(job.get("start_date")), _month(job.get("end_date"))
    if job.get("is_current") and start:
        end = date.today().replace(day=1)
    if not start or not end or end < start:
        return None
    return start.year * 12 + start.month, end.year * 12 + end.month


def _extract_degree_levels(value: Any) -> set[str]:
    """Extract canonical degree tiers (associate/bachelor/master/phd) from a phrase."""
    canon = _canonical_phrase(value)
    if not canon:
        return set()
    return {token for token in _token_list(canon) if token in _DEGREE_RANK}


def _candidate_evidence(cv: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Collect field-level, non-PII evidence. Block extraction fields marked unsafe."""
    groups: dict[str, list[dict[str, Any]]] = {key: [] for key in CRITERIA}
    groups["education_records"] = []
    skills = cv.get("skills") if isinstance(cv.get("skills"), dict) else {}
    for index, item in enumerate(_dicts(skills.get("technical_skills"))):
        path = f"skills.technical_skills[{index}]"
        if _scoring_allowed(cv, path):
            _add(groups["skills"], item.get("canonical_name") or item.get("name"), path, item)
            if item.get("name") and _norm(item.get("name")) != _norm(item.get("canonical_name")):
                _add(groups["skills"], item.get("name"), path, item)
    for index, item in enumerate(_dicts(skills.get("tools"))):
        path = f"skills.tools[{index}]"
        if _scoring_allowed(cv, path):
            _add(groups["tools"], item.get("canonical_name") or item.get("name"), path, item)
            if item.get("name") and _norm(item.get("name")) != _norm(item.get("canonical_name")):
                _add(groups["tools"], item.get("name"), path, item)
    for index, job in enumerate(_dicts(cv.get("work_experience"))):
        path = f"work_experience[{index}]"
        if not _scoring_allowed(cv, path):
            continue
        role = str(job.get("role") or "") if _scoring_allowed(cv, f"{path}.role") else ""
        _add(groups["experience"], role, f"{path}.role", job)
        context = [role]
        responsibilities = []
        for child_index, item in enumerate(_dicts(job.get("responsibilities"))):
            child_path = f"{path}.responsibilities[{child_index}]"
            if not _scoring_allowed(cv, child_path):
                continue
            _add(groups["skills"], item.get("text"), child_path, item)
            _add(groups["tools"], item.get("text"), child_path, item)
            context.append(str(item.get("text") or ""))
            responsibilities.append(str(item.get("text") or ""))
        bounds = _work_month_range(job)
        if bounds is not None:
            groups["experience"].append({
                "value": round((bounds[1] - bounds[0] + 1) / 12, 2),
                "start_month": bounds[0], "end_month": bounds[1],
                "path": path,
                "evidence_ids": list(job.get("evidence_ids") or []),
                "context": " ".join(context),
                "responsibilities": responsibilities,
                "source": "dated_work_record",
                "role": role,
            })
    profile = cv.get("candidate_profile") if isinstance(cv.get("candidate_profile"), dict) else {}
    years = profile.get("total_years_experience") if isinstance(profile.get("total_years_experience"), dict) else {}
    if _scoring_allowed(cv, "candidate_profile.total_years_experience"):
        try:
            groups["experience"].append({
                "value": float(years["value"]),
                "path": "candidate_profile.total_years_experience",
                "evidence_ids": list(years.get("evidence_ids") or []),
            })
        except (KeyError, TypeError, ValueError):
            pass
    for index, item in enumerate(_dicts(cv.get("education"))):
        path = f"education[{index}]"
        if _scoring_allowed(cv, path):
            degree_rec = _record(item.get("degree"), f"{path}.degree", item)
            major_rec = _record(item.get("major"), f"{path}.major", item)
            if degree_rec:
                groups["education"].append(degree_rec)
            if major_rec:
                groups["education"].append(major_rec)
            combined_text = " ".join(part for part in (str(item.get("degree") or "").strip(), str(item.get("major") or "").strip()) if part)
            combined_rec = _record(combined_text, path, item)
            levels = _extract_degree_levels(item.get("degree")) | _extract_degree_levels(item.get("major"))
            if degree_rec or major_rec:
                groups["education_records"].append({
                    "path": path,
                    "degree": degree_rec,
                    "major": major_rec,
                    "combined": combined_rec,
                    "levels": levels,
                    "max_rank": max((_DEGREE_RANK[lvl] for lvl in levels), default=0),
                })
    for index, item in enumerate(_dicts(cv.get("certifications"))):
        path = f"certifications[{index}]"
        if not _scoring_allowed(cv, path):
            continue
        _add(groups["certifications"], item.get("name"), f"{path}.name", item)
        cert_ev = language_certificate_evidence(item)
        if cert_ev is not None:
            language = _record(cert_ev["language"], path, item)
            if language:
                language.update({
                    "test_type": cert_ev["test_type"],
                    "score": cert_ev["score"],
                    "cefr": cert_ev["cefr"],
                    "proficiency": cert_ev.get("proficiency"),
                    "language_skills": list(cert_ev.get("language_skills") or []),
                })
                groups["languages"].append(language)
    for index, item in enumerate(_dicts(skills.get("languages"))):
        path = f"skills.languages[{index}]"
        language = _record(item.get("language"), path, item)
        if language and _scoring_allowed(cv, path):
            raw_lang = str(item.get("language") or "")
            raw_prof = str(item.get("proficiency") or "")
            mentions = language_mentions(raw_lang)
            if len(mentions) == 1:
                language["value"] = _norm(mentions[0][0])
            cert_ev = language_certificate_evidence({"name": f"{raw_lang} {raw_prof}".strip(), "score": item.get("score")})
            inferred_skills = set(language_skills(f"{raw_lang} {raw_prof}"))
            if cert_ev is not None:
                inferred_skills.update(cert_ev.get("language_skills") or [])
            norm_prof = _norm(raw_prof)
            if norm_prof in _FLUENT_PROFICIENCY_LEVELS:
                inferred_skills.update(_FLUENT_PROFICIENCY_SKILLS)
            score = item.get("score")
            if score is None and cert_ev is not None:
                score = cert_ev.get("score")
            cefr = _norm(item.get("cefr")) or (cert_ev.get("cefr") if cert_ev is not None else None)
            proficiency = norm_prof or (cert_ev.get("proficiency") if cert_ev is not None else None)
            language.update({
                "test_type": cert_ev.get("test_type") if cert_ev is not None else None,
                "score": score,
                "cefr": cefr or None,
                "proficiency": proficiency or None,
                "language_skills": sorted(inferred_skills),
            })
            groups["languages"].append(language)
    return groups


def _sql_query_match(candidate: str) -> bool:
    """Naming SQL Server is database evidence, not proof of SQL query writing."""
    if re.search(r"\b(?:t[- ]sql|pl/sql|pl/pgsql)\b", candidate):
        return True
    if "sql injection" in candidate and not re.search(r"queries|querying|query writing", candidate):
        return False
    without_database_names = re.sub(r"\b(?:microsoft\s+)?sql\s+server\b", "", candidate)
    if re.search(r"\bsql\b", without_database_names):
        return True
    query_action = re.search(r"queries|querying|query\s+writing|truy\s*vấn|câu\s*lệnh", candidate)
    relational = re.search(r"postgresql|mysql|sql\s*server|sqlite|mariadb|oracle", candidate)
    return bool(query_action and relational)


def match_detail(
    requirement: str,
    candidate: Any,
    *,
    allow_semantic: bool = True,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> tuple[bool, str | None, float | None]:
    """Five-tier deterministic + guarded local-semantic matcher.

    1. ``exact_or_alias``: exact or canonical synonym equality.
    2. ``capability_group``: one-way parent-to-member subsumption (for example
       JD 'Relational Database' or 'SQL' accepts CV 'PostgreSQL', never 'React' == 'Vue').
    3. ``phrase_boundary``: candidate contains the requirement phrase on token
       boundaries (never substring 'java' inside 'javascript' or reverse containment).
    4. ``token_subset``: at least two significant requirement tokens all appear
       in candidate text while respecting distinct-entity guards.
    5. ``semantic``: frozen local multilingual Bi-Encoder similarity above
       ``semantic_threshold``, guarded by ``distinct_entities`` so specific
       named technologies never cross-match unrelated sibling products.
    """
    expected, observed = _norm(requirement), _norm(positive_evidence_text(str(candidate or "")))
    if not expected or not observed:
        return False, None, None

    canonical_expected = _canonical_phrase(expected)
    canonical_observed = _canonical_phrase(observed)

    if (canonical_expected, canonical_observed) in _COMPOUND_EXCLUSIONS:
        return False, None, None

    # Tier 1: Exact or phrase-alias equality
    if expected == observed or canonical_expected == canonical_observed:
        return True, "exact_or_alias", 1.0

    if canonical_expected == "sql querying":
        matched = _sql_query_match(observed)
        return matched, "capability_group" if matched else None, 1.0 if matched else None

    # Tier 2: One-way capability group (JD parent group -> CV member)
    group_members = _CANONICAL_CAPABILITY_GROUPS.get(expected) or _CANONICAL_CAPABILITY_GROUPS.get(canonical_expected)
    if group_members:
        if observed in group_members or canonical_observed in group_members:
            return True, "capability_group", 1.0
        obs_tokens = _token_list(canonical_observed)
        for member in group_members:
            member_tokens = _token_list(member)
            if member_tokens and _contains_token_sequence(member_tokens, obs_tokens):
                return True, "capability_group", 1.0

    # A broad capability label alone cannot prove one of its specific members,
    # even if the semantic model assigns their related meanings a high score.
    observed_group = _CANONICAL_CAPABILITY_GROUPS.get(canonical_observed)
    if observed_group and canonical_expected in observed_group:
        return False, None, None

    req_entities = _extract_entities(canonical_expected)
    obs_entities = _extract_entities(canonical_observed)
    entities_satisfied = req_entities.issubset(obs_entities)

    # Tier 3: One-way token-boundary phrase containment (candidate contains requirement)
    req_seq = _token_list(canonical_expected)
    obs_seq = _token_list(canonical_observed)
    if entities_satisfied and req_seq and _contains_token_sequence(req_seq, obs_seq):
        return True, "phrase_boundary", 1.0

    # Tier 4: Significant token-subset fallback (>= 2 meaningful tokens)
    wanted = _significant_tokens(canonical_expected)
    found = _significant_tokens(canonical_observed)
    if entities_satisfied and len(wanted) >= 2 and wanted.issubset(found):
        return True, "token_subset", 1.0

    # Hard-Entity Guard before Tier 5 (semantic):
    # - A bare named product/language/certification (e.g. 'React', 'PostgreSQL', 'ISTQB')
    #   cannot be satisfied semantically if its canonical token is absent.
    # - Any requirement naming a specific entity must see that entity in the candidate item.
    # - A single bare distinct tool in CV (e.g. 'Postman') cannot fuzzy-match an unrelated skill
    #   unless linked via capability_groups above.
    if not allow_semantic or not entities_satisfied:
        return False, None, None
    if canonical_expected in _DISTINCT_ENTITIES:
        return False, None, None
    if not req_entities and canonical_observed in _DISTINCT_ENTITIES and len(obs_seq) <= 2:
        return False, None, None
    # Vague-hypernym guard: candidate strictly shorter/vaguer subset of requirement (e.g. 'Testing' vs 'Penetration testing')
    if found and found < wanted:
        return False, None, None
    if _has_conflicting_qualifiers(wanted | _significant_tokens(expected), found | _significant_tokens(observed)):
        return False, None, None
    if not _semantic_scope_supported(canonical_expected, canonical_observed):
        return False, None, None

    matcher = semantic_matcher if semantic_matcher is not None else get_default_semantic_matcher()
    if not matcher.available:
        return False, None, None

    best_sim: float | None = None
    obs_candidates = candidate_spans(observed)
    if canonical_observed != observed:
        for span in candidate_spans(canonical_observed):
            if span not in obs_candidates:
                obs_candidates.append(span)
    exp_queries = [expected]
    if canonical_expected != expected:
        exp_queries.append(canonical_expected)

    # Short single-token acronyms (e.g. 'sdlc', 'uat') lack semantic context and cause false positives in Bi-Encoder matching.
    exp_queries = [q for q in exp_queries if not _is_short_single_token(q)]
    obs_candidates = [span for span in obs_candidates if not _is_short_single_token(span)]
    if not exp_queries or not obs_candidates:
        return False, None, None

    for q_txt in exp_queries:
        for span in obs_candidates:
            if not _semantic_scope_supported(_canonical_phrase(q_txt), _canonical_phrase(span)):
                continue
            score = matcher.similarity(q_txt, span)
            if score is not None and (best_sim is None or score > best_sim):
                best_sim = score

    if best_sim is not None and best_sim >= semantic_threshold:
        return True, "semantic", round(float(best_sim), 4)
    return False, None, None


def _matches(
    requirement: str,
    candidate: Any,
    *,
    allow_semantic: bool = True,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> bool:
    matched, _, _ = match_detail(
        requirement,
        candidate,
        allow_semantic=allow_semantic,
        semantic_matcher=semantic_matcher,
        semantic_threshold=semantic_threshold,
    )
    return matched


def _label(requirement: dict[str, Any]) -> str:
    for field in ("canonical_name", "name", "domain", "language", "degree", "major"):
        if requirement.get(field):
            return str(requirement[field])
    return f"{requirement.get('minimum_years')} years experience" if requirement.get("minimum_years") is not None else requirement["id"]


def _matched_evidence_item(item: dict[str, Any], tier: str | None, similarity: float | None) -> dict[str, Any]:
    out = {
        "value": item["value"],
        "path": item["path"],
        "evidence_ids": list(item.get("evidence_ids") or []),
        "match_tier": tier,
    }
    if similarity is not None and tier == "semantic":
        out["similarity"] = similarity
    return out


def _is_short_single_token(text: str) -> bool:
    """Short single-token acronyms (<= 4 chars) lack semantic context for Bi-Encoder matching."""
    tokens = _token_list(text)
    return len(tokens) == 1 and len(tokens[0]) <= 4


def _needs_semantic_query(query: str) -> bool:
    normed = _norm(query)
    if not normed:
        return False
    canon = _canonical_phrase(normed)
    if _is_short_single_token(normed) and _is_short_single_token(canon):
        return False
    return canon not in _DISTINCT_ENTITIES and canon not in _DEGREE_LEVELS


def _education_allows_semantic(requirement: dict[str, Any], label: str) -> bool:
    """Allow semantic matching only for education majors, never for degree tiers."""
    if requirement.get("degree") and not requirement.get("major"):
        return False
    return _canonical_phrase(label) not in _DEGREE_LEVELS


def _item_allows_semantic(criterion: str, item: dict[str, Any], base_allow: bool) -> bool:
    if not base_allow:
        return False
    if criterion == "education" and str(item.get("path") or "").endswith(".degree"):
        return False
    return True


def _generic_result(
    requirement: dict[str, Any],
    items: list[dict[str, Any]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> dict[str, Any]:
    criterion = requirement.get("criterion", "")
    label = _label(requirement)
    allow_semantic = criterion in _SEMANTIC_CRITERIA and (
        criterion != "education" or _education_allows_semantic(requirement, label)
    )
    alternatives = requirement.get("alternatives") or []
    minimum_matches = requirement.get("minimum_matches")
    if alternatives:
        matched_alternatives: list[str] = []
        evidence: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        for alternative in alternatives:
            alt_str = str(alternative)
            # Pass 1: fast deterministic tiers 1..4
            matched_items: list[dict[str, Any]] = []
            for item in items:
                ok, tier, sim = match_detail(alt_str, item.get("value"), allow_semantic=False)
                if ok:
                    matched_items.append(_matched_evidence_item(item, tier, sim))
            # Pass 2: local Bi-Encoder only when deterministic tiers found nothing
            if not matched_items and allow_semantic and _needs_semantic_query(alt_str):
                for item in items:
                    if not _item_allows_semantic(criterion, item, allow_semantic):
                        continue
                    ok, tier, sim = match_detail(
                        alt_str,
                        item.get("value"),
                        allow_semantic=True,
                        semantic_matcher=semantic_matcher,
                        semantic_threshold=semantic_threshold,
                    )
                    if ok:
                        matched_items.append(_matched_evidence_item(item, tier, sim))
            if not matched_items:
                continue
            matched_alternatives.append(alt_str)
            for item in matched_items:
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
            "id": requirement["id"],
            "criterion": criterion,
            "priority": requirement["priority"],
            "requirement": label,
            "status": status,
            "evidence": evidence,
            "gap": gap,
            "matched_alternatives": matched_alternatives,
            "minimum_matches": required,
        }

    evidence = []
    seen_key: set[tuple[str, str]] = set()
    query_variants = [label]
    if requirement.get("name") and _norm(requirement.get("name")) != _norm(label):
        query_variants.append(str(requirement["name"]))

    # Pass 1: fast deterministic tiers 1..4 across all items
    for item in items:
        for query in query_variants:
            ok, tier, sim = match_detail(query, item.get("value"), allow_semantic=False)
            if ok:
                dedup_key = (str(item.get("path") or ""), str(item.get("value") or ""))
                if dedup_key not in seen_key:
                    evidence.append(_matched_evidence_item(item, tier, sim))
                    seen_key.add(dedup_key)
                break

    # Pass 2: invoke Tier 5 semantic Bi-Encoder only when deterministic tiers did not match
    semantic_items = [item for item in items if _item_allows_semantic(criterion, item, allow_semantic)]
    if not evidence and semantic_items and any(_needs_semantic_query(q) for q in query_variants):
        matcher = semantic_matcher if semantic_matcher is not None else get_default_semantic_matcher()
        if matcher.available:
            warm_texts: list[str] = []
            for q in query_variants:
                warm_texts.append(q)
                canon_q = _canonical_phrase(q)
                if canon_q != _norm(q):
                    warm_texts.append(canon_q)
            for item in semantic_items:
                val = str(item.get("value") or "")
                if val:
                    warm_texts.extend(candidate_spans(val))
            matcher.warm(warm_texts)

        for item in semantic_items:
            best_match: tuple[bool, str | None, float | None] = (False, None, None)
            for query in query_variants:
                if not _needs_semantic_query(query):
                    continue
                ok, tier, sim = match_detail(
                    query,
                    item.get("value"),
                    allow_semantic=True,
                    semantic_matcher=semantic_matcher,
                    semantic_threshold=semantic_threshold,
                )
                if ok and (best_match[2] is None or (sim or 0.0) > best_match[2]):
                    best_match = (True, tier, sim)
            if best_match[0]:
                dedup_key = (str(item.get("path") or ""), str(item.get("value") or ""))
                if dedup_key not in seen_key:
                    evidence.append(_matched_evidence_item(item, best_match[1], best_match[2]))
                    seen_key.add(dedup_key)

    return {
        "id": requirement["id"],
        "criterion": criterion,
        "priority": requirement["priority"],
        "requirement": label,
        "status": "matched" if evidence else "not_evidenced",
        "evidence": evidence,
        "gap": None if evidence else f"Không thấy bằng chứng cho: {label}",
    }


def _strip_experience_boilerplate(value: str) -> str:
    cleaned = _EXP_BOILERPLATE_RE.sub(" ", _norm(value))
    cleaned = _EXP_BOILERPLATE_RE.sub(" ", _norm(cleaned))
    return _norm(re.sub(r"^(?:trong\s+)?(?:lĩnh\s+vực|vai\s+trò|vị\s+trí)\s+", "", cleaned))


def _experience_scope_matches(query: str, item: dict[str, Any]) -> bool:
    """Require affirmative specialty evidence, never a shared generic word."""
    query = _canonical_phrase(_strip_experience_boilerplate(query))
    # A comma list with an explicit OR enumerates eligible specialties.
    branches = [part.strip() for part in _OR_SPLIT_RE.split(query) if part.strip()]
    if len(branches) > 1:
        return any(_experience_scope_matches(option.strip(), item)
                   for branch in branches for option in branch.split(",") if option.strip())
    wanted = _significant_tokens(query).difference(_EXPERIENCE_GENERIC_TOKENS | _DOMAIN_STOPWORDS)
    if not wanted:
        return False
    role = positive_evidence_text(str(item.get("role") or ""))
    responsibilities = [positive_evidence_text(str(line)) for line in item.get("responsibilities") or []]
    lines = [role, *responsibilities]
    if not any(lines):
        lines = [positive_evidence_text(str(item.get("context") or ""))]
    # Mentioning a collaborating backend/frontend is not work in that specialty.
    # An explicit job role or direct development action provides the evidence.
    for side in wanted.intersection({"backend", "frontend"}):
        side_pattern = r"back[- ]?end" if side == "backend" else r"front[- ]?end"
        if not re.search(rf"\b{side_pattern}\b", role, re.IGNORECASE) and not any(
            re.search(rf"{_DEVELOPMENT_ACTION}{side_pattern}\b", line, re.IGNORECASE)
            for line in responsibilities
        ):
            return False
    for line in lines:
        if not line:
            continue
        canonical_line = _canonical_phrase(line)
        found = _significant_tokens(canonical_line)
        if _has_conflicting_qualifiers(wanted, found):
            continue
        entities_satisfied = _extract_entities(query).issubset(_extract_entities(canonical_line))
        if _matches(query, line, allow_semantic=False) or (entities_satisfied and wanted.issubset(found)):
            return True
    return False


def _scoped_experience_matches(
    requirement: dict[str, Any],
    item: dict[str, Any],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> bool:
    """Match dated work to a specialty using source-grounded rules only."""
    specialty = str(requirement.get("canonical_name") or requirement.get("name") or "")
    # An explicit OR names alternative scopes, even if domain contains only one.
    if len(_OR_SPLIT_RE.split(_strip_experience_boilerplate(specialty))) > 1:
        return _experience_scope_matches(specialty, item)
    domain = str(requirement.get("domain") or "")
    if domain and not _experience_scope_matches(domain, item):
        return False
    meaningful = _significant_tokens(_canonical_phrase(_strip_experience_boilerplate(specialty)))
    meaningful.difference_update(_EXPERIENCE_GENERIC_TOKENS | _DOMAIN_STOPWORDS)
    return _experience_scope_matches(specialty, item) if meaningful else bool(domain)


def _duration_credit(observed: float | None, minimum: float | None) -> float:
    """Partial duration credit never substitutes total years for scoped evidence."""
    if observed is None:
        return 0.0
    if minimum is None or float(minimum) <= 0:
        return 1.0
    return min(1.0, max(0.0, observed / float(minimum)))


def _format_years_months(value: float) -> str:
    total_months = max(0, int(round(float(value) * 12)))
    years, months = divmod(total_months, 12)
    parts: list[str] = []
    if years:
        parts.append(f"{years} năm")
    if months:
        parts.append(f"{months} tháng")
    return " ".join(parts) or "0 tháng"


def _experience_result(
    requirement: dict[str, Any],
    items: list[dict[str, Any]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> dict[str, Any]:
    alternatives = requirement.get("alternatives") or []
    if alternatives:
        return _experience_choice_result(
            requirement,
            items,
            semantic_matcher=semantic_matcher,
            semantic_threshold=semantic_threshold,
        )
    minimum = requirement.get("minimum_years")
    scoped = requirement.get("experience_scope") == "evidence_scoped"
    values = [item for item in items if isinstance(item.get("value"), (int, float))]
    if scoped:
        values = [
            item
            for item in values
            if item.get("source") == "dated_work_record"
            and _scoped_experience_matches(
                requirement,
                item,
                semantic_matcher=semantic_matcher,
                semantic_threshold=semantic_threshold,
            )
        ]
    label = _label(requirement)
    observed = None
    if not values:
        status, gap = "not_evidenced", f"Không thấy bằng chứng cho: {label}"
    else:
        observed = union_experience_years(values) if scoped else max(float(item["value"]) for item in values)
        status = "matched" if minimum is None or observed >= float(minimum) else "not_matched"
        gap = None if status == "matched" else f"Có {_format_years_months(observed)} bằng chứng phù hợp, thấp hơn yêu cầu {_format_years_months(float(minimum))}"
    clean_evidence = [
        {"value": item["value"], "path": item["path"], "evidence_ids": list(item.get("evidence_ids") or [])}
        if "responsibilities" in item
        else item
        for item in values
    ]
    return {
        "id": requirement["id"],
        "criterion": "experience",
        "priority": requirement["priority"],
        "requirement": label,
        "status": status,
        "evidence": clean_evidence,
        "gap": gap,
        "fulfillment_ratio": _duration_credit(observed, minimum),
        "experience_comparison": {
            "scope": "evidence_scoped" if scoped else "overall",
            "domain": requirement.get("domain"),
            "minimum_years": minimum,
            "observed_years": observed,
            "source_paths": [item["path"] for item in values if item.get("path")],
        },
    }


def _experience_choice_result(
    requirement: dict[str, Any],
    items: list[dict[str, Any]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> dict[str, Any]:
    """Score ``N years in A or B`` using dated records for each named option."""
    minimum = float(requirement.get("minimum_years") or 0)
    alternatives = [str(value) for value in requirement.get("alternatives") or []]
    required = int(requirement.get("minimum_matches") or len(alternatives))
    matched_alternatives: list[str] = []
    evidence: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    option_durations = []
    for alternative in alternatives:
        matching = []
        for item in items:
            if item.get("source") != "dated_work_record":
                continue
            if _experience_scope_matches(alternative, item):
                matching.append(item)
        observed = union_experience_years(matching)
        option_durations.append({"domain": alternative, "observed_years": observed if matching else None,
                                 "source_paths": [item["path"] for item in matching if item.get("path")]})
        if not matching or observed < minimum:
            continue
        matched_alternatives.append(alternative)
        for item in matching:
            path = str(item.get("path") or "")
            if path not in seen_paths:
                evidence.append({
                    "value": item["value"],
                    "path": path,
                    "evidence_ids": list(item.get("evidence_ids") or []),
                })
                seen_paths.add(path)
    status = "matched" if len(matched_alternatives) >= required else "not_matched"
    gap = None if status == "matched" else (
        f"Có {len(matched_alternatives)}/{required} lựa chọn đủ {_format_years_months(minimum)}: "
        f"{', '.join(matched_alternatives) if matched_alternatives else 'chưa có bằng chứng'}"
    )
    return {
        "id": requirement["id"],
        "criterion": "experience",
        "priority": requirement["priority"],
        "requirement": _label(requirement),
        "status": status,
        "evidence": evidence,
        "gap": gap,
        "matched_alternatives": matched_alternatives,
        "minimum_matches": required,
        "fulfillment_ratio": min(1.0, sum(sorted(
            (_duration_credit(option["observed_years"], minimum) for option in option_durations),
            reverse=True)[:required]) / required),
        "experience_comparison": {"scope": "evidence_scoped", "minimum_years": minimum,
                                  "minimum_matches": required, "options": option_durations},
    }


def _language_cefr(item: dict[str, Any]) -> str | None:
    """Use an explicit CEFR value first, then a conservative named-level mapping."""
    explicit = _norm(item.get("cefr"))
    if explicit in _CEFR_RANK:
        return explicit
    return _PROFICIENCY_TO_CEFR.get(_norm(item.get("proficiency")))


def _language_result(requirement: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    label = requirement.get("language") or _label(requirement)
    evidence = [item for item in items if _matches(label, item.get("value"), allow_semantic=False)]
    language_evidence = list(evidence)
    min_score, score_type, min_cefr = requirement.get("minimum_score"), _norm(requirement.get("score_type")), _norm(requirement.get("minimum_cefr"))
    if not evidence:
        status, gap = "not_evidenced", f"Không thấy bằng chứng cho: {label}"
    elif min_score is not None:
        scored = [
            item for item in evidence
            if (
                _norm(item.get("test_type")) == score_type
                or (score_type == "toefl" and _norm(item.get("test_type")) in {"toefl", "toefl ibt", "toefl itp", "toefl pbt"})
            )
            and isinstance(item.get("score"), (int, float))
        ]
        if not scored:
            status, gap = "not_evidenced", f"Chưa có {score_type.upper()} với điểm số rõ ràng"
        else:
            evidence, observed = scored, max(float(item["score"]) for item in scored)
            status = "matched" if observed >= float(min_score) else "not_matched"
            gap = None if status == "matched" else f"{score_type.upper()} {observed:g} thấp hơn yêu cầu {float(min_score):g}"
    elif (requirement.get("language_level") or {}).get("system") in {"JLPT", "TOPIK", "HSK"}:
        level = requirement["language_level"]
        system = level["system"]
        pattern = r"\bn([1-5])\b" if system == "JLPT" else rf"\b{system}\s*(?:level|cấp|cấp độ)?\s*([1-9])\b"
        ranked = [(item, re.search(pattern, str(item.get("proficiency") or ""), re.I)) for item in evidence]
        ranked = [(item, int(match[1])) for item, match in ranked if match]
        if not ranked:
            status, gap = "not_evidenced", f"Chưa có bằng chứng cùng hệ {system}"
        else:
            required = int(str(level["value"]).upper().lstrip("N"))
            qualifying = [(item, number) for item, number in ranked if number <= required] if system == "JLPT" else [(item, number) for item, number in ranked if number >= required]
            status = "matched" if qualifying else "not_matched"
            evidence = [item for item, _ in qualifying or ranked]
            gap = None if qualifying else f"Chưa đạt {system} {level['value']}"
    elif min_cefr or (requirement.get("language_level") or {}).get("system") == "CEFR":
        min_cefr = min_cefr or _norm(requirement["language_level"]["value"])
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
    needed = set(requirement.get("language_skills") or [])
    available = expanded_skills(set().union(*(set(item.get("language_skills") or []) for item in language_evidence)))
    if status == "matched" and not needed <= available:
        status, gap, evidence = "not_evidenced", "Chưa có bằng chứng ngoại ngữ về: " + ", ".join(
            SKILL_LABELS[skill] for skill in sorted(needed - available)), []
    elif status == "matched" and needed:
        # Keep both numeric and functional evidence if they occupy different CV records.
        paths = {item["path"] for item in evidence}
        evidence += [item for item in language_evidence if item["path"] not in paths
                     and needed & expanded_skills(set(item.get("language_skills") or []))]
    if needed:
        label = str(label) + " · " + ", ".join(SKILL_LABELS[skill] for skill in sorted(needed))
    return {"id": requirement["id"], "criterion": "languages", "priority": requirement["priority"], "requirement": label, "status": status, "evidence": evidence, "gap": gap}


def _split_major_options(raw_text: str) -> list[str]:
    options: list[str] = []
    seen: set[str] = set()
    for part in _EDUCATION_MAJOR_SPLIT_RE.split(raw_text.strip(" .;-:")):
        cleaned = part.strip(" .;-:()")
        if not cleaned or _EDUCATION_RELATED_BOILERPLATE_RE.fullmatch(cleaned):
            continue
        key = _norm(cleaned)
        if key and key not in seen:
            seen.add(key)
            options.append(cleaned)
    return options


_IT_RELATED_EDUCATION_POLICY = "it-related education (project policy)"


def _with_related_education_policy(options: list[str], requirement: dict[str, Any]) -> list[str]:
    """Apply the project's allowed related majors only to an explicit open JD."""
    text = " ".join(str(requirement.get(field) or "") for field in ("major", "name", "canonical_name"))
    permits_related = re.search(
        r"\b(?:or|and|hoặc|hay|và)\s+(?:(?:a|an|the|các|những)\s+)?"
        r"(?:related(?:\s+(?:fields?|disciplines?|majors?))?|(?:chuyên\s+ngành|ngành|lĩnh\s+vực)\s+liên\s+quan)\b",
        text, re.IGNORECASE,
    )
    it_fields = _CANONICAL_CAPABILITY_GROUPS.get("information technology", set())
    if permits_related and any(_canonical_phrase(option) in it_fields for option in options):
        return [*options, _IT_RELATED_EDUCATION_POLICY]
    return options


def _extract_major_options(requirement: dict[str, Any], req_levels: set[str]) -> list[str]:
    explicit_major = str(requirement.get("major") or "").strip()
    if explicit_major:
        return _with_related_education_policy(_split_major_options(explicit_major), requirement)
    for field in ("name", "canonical_name"):
        raw = str(requirement.get(field) or "").strip()
        if not raw:
            continue
        match = _EDUCATION_MAJOR_EXTRACT_RE.search(raw)
        if match:
            extracted = _split_major_options(match.group("major"))
            if extracted:
                return _with_related_education_policy(extracted, requirement)
    if not req_levels:
        label = _label(requirement)
        return _with_related_education_policy(_split_major_options(label) or ([label] if label else []), requirement)
    return []


def _match_major_against_records(
    major_options: list[str],
    records: list[dict[str, Any]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Return ``(education_record, matched_evidence_item)`` pairs satisfying any major option."""
    matches: list[tuple[dict[str, Any], dict[str, Any]]] = []
    seen_paths: set[str] = set()

    # Pass 1: fast deterministic tiers 1..4
    for rec in records:
        candidates = [item for item in (rec.get("major"), rec.get("combined")) if item]
        matched_ev = None
        for option in major_options:
            for cand in candidates:
                ok, tier, sim = match_detail(option, cand.get("value"), allow_semantic=False)
                if ok:
                    matched_ev = _matched_evidence_item(cand, tier, sim)
                    if option == _IT_RELATED_EDUCATION_POLICY:
                        matched_ev["match_tier"] = "related_education_policy"
                        matched_ev["policy"] = _IT_RELATED_EDUCATION_POLICY
                    break
            if matched_ev:
                break
        if matched_ev and rec["path"] not in seen_paths:
            seen_paths.add(rec["path"])
            matches.append((rec, matched_ev))

    if matches:
        return matches

    # Pass 2: semantic tier 5 for majors only (never degree-only strings)
    semantic_options = [opt for opt in major_options if _needs_semantic_query(opt)]
    if not semantic_options:
        return matches
    for rec in records:
        candidates = [item for item in (rec.get("major"), rec.get("combined")) if item and not str(item.get("path") or "").endswith(".degree")]
        best: tuple[float, dict[str, Any]] | None = None
        for option in semantic_options:
            for cand in candidates:
                if (_canonical_phrase(option) in _CANONICAL_CAPABILITY_GROUPS.get("information technology", set())
                        and _canonical_phrase((rec.get("major") or {}).get("value")) in _CANONICAL_CAPABILITY_GROUPS.get(_IT_RELATED_EDUCATION_POLICY, set())):
                    continue  # Related-field policy must not bypass a strict major via semantics.
                ok, tier, sim = match_detail(
                    option,
                    cand.get("value"),
                    allow_semantic=True,
                    semantic_matcher=semantic_matcher,
                    semantic_threshold=semantic_threshold,
                )
                if ok:
                    score_val = float(sim or 0.0)
                    if best is None or score_val > best[0]:
                        best = (score_val, _matched_evidence_item(cand, tier, sim))
        if best and rec["path"] not in seen_paths:
            seen_paths.add(rec["path"])
            matches.append((rec, best[1]))
    return matches


def _match_education_spec(
    req_levels: set[str],
    major_options: list[str],
    label: str,
    education_records: list[dict[str, Any]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> tuple[bool, list[dict[str, Any]], str | None]:
    """Match degree hierarchy (e.g. Đại học/Cao đẳng <= Cử nhân) and optional majors."""
    evidence: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    def push(item: dict[str, Any]) -> None:
        key = (str(item.get("path") or ""), str(item.get("value") or ""))
        if key not in seen_keys:
            seen_keys.add(key)
            evidence.append(item)

    if req_levels:
        min_req_rank = min(_DEGREE_RANK[lvl] for lvl in req_levels)
        degree_qualifying = [rec for rec in education_records if rec["max_rank"] >= min_req_rank]
        if not major_options:
            for rec in degree_qualifying:
                target = rec.get("degree") or rec.get("combined")
                if not target:
                    continue
                tier = "exact_or_alias" if (rec["levels"] & req_levels) else "degree_hierarchy"
                push(_matched_evidence_item(target, tier, 1.0))
            if evidence:
                return True, evidence, None
            has_lower_degree = any(rec["max_rank"] > 0 for rec in education_records)
            gap = (
                f"Trình độ học vấn hiện có chưa đạt yêu cầu: {label}"
                if has_lower_degree
                else f"Không thấy bằng chứng cho: {label}"
            )
            return False, [], gap

        # Both degree tier and major are required: first check single records satisfying both
        major_hits = _match_major_against_records(
            major_options,
            degree_qualifying,
            semantic_matcher=semantic_matcher,
            semantic_threshold=semantic_threshold,
        )
        for rec, major_ev in major_hits:
            deg_item = rec.get("degree")
            if deg_item:
                tier = "exact_or_alias" if (rec["levels"] & req_levels) else "degree_hierarchy"
                push(_matched_evidence_item(deg_item, tier, 1.0))
            push(major_ev)
        if evidence:
            return True, evidence, None

        # Fallback when OCR/extraction split degree and major across two education rows
        if degree_qualifying:
            other_major_hits = _match_major_against_records(
                major_options,
                [rec for rec in education_records if rec["max_rank"] == 0 and not rec.get("degree")],
                semantic_matcher=semantic_matcher,
                semantic_threshold=semantic_threshold,
            )
            if other_major_hits:
                deg_item = degree_qualifying[0].get("degree") or degree_qualifying[0].get("combined")
                if deg_item:
                    tier = "exact_or_alias" if (degree_qualifying[0]["levels"] & req_levels) else "degree_hierarchy"
                    push(_matched_evidence_item(deg_item, tier, 1.0))
                for _, major_ev in other_major_hits:
                    push(major_ev)
                return True, evidence, None
            return False, [], f"Đạt bậc học nhưng chưa thấy chuyên ngành phù hợp cho: {label}"
        has_lower_degree = any(rec["max_rank"] > 0 for rec in education_records)
        gap = (
            f"Trình độ học vấn hiện có chưa đạt yêu cầu: {label}"
            if has_lower_degree
            else f"Không thấy bằng chứng cho: {label}"
        )
        return False, [], gap

    # Major-only education requirement (no degree tier stated)
    major_hits = _match_major_against_records(
        major_options or ([label] if label else []),
        education_records,
        semantic_matcher=semantic_matcher,
        semantic_threshold=semantic_threshold,
    )
    for _, major_ev in major_hits:
        push(major_ev)
    if evidence:
        return True, evidence, None
    return False, [], f"Không thấy bằng chứng cho: {label}"


def _education_result(
    requirement: dict[str, Any],
    items: list[dict[str, Any]],
    education_records: list[dict[str, Any]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> dict[str, Any]:
    label = _label(requirement)
    alternatives = requirement.get("alternatives") or []
    minimum_matches = requirement.get("minimum_matches")
    if alternatives:
        matched_alternatives: list[str] = []
        evidence: list[dict[str, Any]] = []
        seen_paths: set[str] = set()
        for alternative in alternatives:
            alt_str = str(alternative)
            alt_levels = _extract_degree_levels(alt_str)
            alt_majors = _extract_major_options({"name": alt_str}, alt_levels)
            ok, alt_evidence, _ = _match_education_spec(
                alt_levels,
                alt_majors,
                alt_str,
                education_records,
                semantic_matcher=semantic_matcher,
                semantic_threshold=semantic_threshold,
            )
            if not ok:
                continue
            matched_alternatives.append(alt_str)
            for ev in alt_evidence:
                path = str(ev.get("path") or "")
                if path not in seen_paths:
                    evidence.append(ev)
                    seen_paths.add(path)
        required = int(minimum_matches or len(alternatives))
        status = "matched" if len(matched_alternatives) >= required else "not_matched"
        gap = None if status == "matched" else (
            f"Có {len(matched_alternatives)}/{required} lựa chọn phù hợp: "
            f"{', '.join(matched_alternatives) if matched_alternatives else 'chưa có bằng chứng'}"
        )
        return {
            "id": requirement["id"],
            "criterion": "education",
            "priority": requirement["priority"],
            "requirement": label,
            "status": status,
            "evidence": evidence,
            "gap": gap,
            "matched_alternatives": matched_alternatives,
            "minimum_matches": required,
        }

    degree_source = " ".join(
        str(requirement.get(field) or "")
        for field in ("degree", "name", "canonical_name")
        if requirement.get(field)
    )
    req_levels = _extract_degree_levels(degree_source)
    major_options = _extract_major_options(requirement, req_levels)
    ok, evidence, gap = _match_education_spec(
        req_levels,
        major_options,
        label,
        education_records,
        semantic_matcher=semantic_matcher,
        semantic_threshold=semantic_threshold,
    )
    return {
        "id": requirement["id"],
        "criterion": "education",
        "priority": requirement["priority"],
        "requirement": label,
        "status": "matched" if ok else "not_evidenced",
        "evidence": evidence,
        "gap": gap,
    }


def _evaluate(
    requirement: dict[str, Any],
    candidates: dict[str, list[dict[str, Any]]],
    *,
    semantic_matcher: SemanticMatcher | None = None,
    semantic_threshold: float = DEFAULT_SEMANTIC_THRESHOLD,
) -> dict[str, Any]:
    criterion = requirement["criterion"]
    if criterion == "experience":
        return _experience_result(
            requirement,
            candidates.get("experience", []),
            semantic_matcher=semantic_matcher,
            semantic_threshold=semantic_threshold,
        )
    if criterion == "languages":
        return _language_result(requirement, candidates.get("languages", []))
    if criterion == "education":
        return _education_result(
            requirement,
            candidates.get("education", []),
            candidates.get("education_records", []),
            semantic_matcher=semantic_matcher,
            semantic_threshold=semantic_threshold,
        )
    return _generic_result(
        requirement,
        (candidates.get("skills", []) + candidates.get("tools", []))
        if criterion in {"skills", "tools"} else candidates.get(criterion, []),
        semantic_matcher=semantic_matcher,
        semantic_threshold=semantic_threshold,
    )


def _criteria(results: list[dict[str, Any]], policy: dict[str, Any]) -> dict[str, dict[str, Any]]:
    output = {}

    def credit(item: dict[str, Any]) -> float:
        if item["criterion"] == "experience" and policy.get("experience_mode", "proportional") == "proportional":
            return float(item.get("fulfillment_ratio", item["status"] == "matched"))
        return float(item["status"] == "matched")

    for criterion in CRITERIA:
        related = [item for item in results if item["criterion"] == criterion]
        if not related:
            output[criterion] = {
                "score": None,
                "status": "not_specified",
                "required": {"matched": [], "missing": []},
                "preferred": {"matched": [], "missing": []},
                "evidence": [],
                "missing": [],
            }
            continue
        required_items = [item for item in related if item["priority"] == "required"]
        preferred_items = [item for item in related if item["priority"] == "preferred"]
        required_score = sum(credit(item) for item in required_items) / len(required_items) if required_items else None
        preferred_score = sum(credit(item) for item in preferred_items) / len(preferred_items) if preferred_items else None
        if required_score is not None and preferred_score is not None:
            criterion_score = required_score * 70 + preferred_score * 30
        elif required_score is not None:
            criterion_score = required_score * 100
        else:
            criterion_score = preferred_score * 100
        output[criterion] = {
            "score": round(criterion_score, 2),
            "status": "scored",
            "required": {
                "matched": [item["requirement"] for item in related if item["priority"] == "required" and item["status"] == "matched"],
                "missing": [item["requirement"] for item in related if item["priority"] == "required" and item["status"] != "matched"],
            },
            "preferred": {
                "matched": [item["requirement"] for item in related if item["priority"] == "preferred" and item["status"] == "matched"],
                "missing": [item["requirement"] for item in related if item["priority"] == "preferred" and item["status"] != "matched"],
            },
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
    leaders = [
        float(item["team_size"])
        for item in projects
        if isinstance(item.get("team_size"), (int, float))
        and any(token in _norm(item.get("role")) for token in _LEADERSHIP)
    ]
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
                checks.append({
                    "criterion": name,
                    "threshold": threshold,
                    "observed": observed,
                    "status": "not_evidenced" if observed is None else ("matched" if observed >= threshold else "not_matched"),
                })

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
    return {
        "status": "advisory",
        "level": level.get("title"),
        "level_id": level.get("level_id"),
        "confidence": round(len(matched) / (len(matched) + len(missing)), 2),
        "evidence": matched,
        "not_evidenced": missing,
        "criteria": checks,
    }


def _warm_semantic_cache(
    valid_requirements: list[dict[str, Any]],
    candidates: dict[str, list[dict[str, Any]]],
    matcher: SemanticMatcher,
) -> None:
    if not matcher.available:
        return
    phrases: list[str] = []
    for req in valid_requirements:
        if req.get("criterion") in _SEMANTIC_CRITERIA or req.get("criterion") == "experience":
            phrases.append(_label(req))
            if req.get("name"):
                phrases.append(str(req["name"]))
            for alt in req.get("alternatives") or []:
                phrases.append(str(alt))
    for criterion in _SEMANTIC_CRITERIA:
        for item in candidates.get(criterion, []):
            if isinstance(item.get("value"), str):
                phrases.extend(candidate_spans(item["value"]))
    for item in candidates.get("experience", []):
        for line in item.get("responsibilities") or []:
            phrases.extend(candidate_spans(str(line)))
    matcher.warm(phrases)


def score_cv(
    cv: dict[str, Any],
    jd: dict[str, Any],
    *,
    semantic_matcher: SemanticMatcher | None = None,
) -> dict[str, Any]:
    errors = validate_cv_payload(cv)
    if errors:
        raise ValueError("CV_CONTRACT_INVALID: " + "; ".join(errors))
    raw_policy = jd.get("scoring_policy") if isinstance(jd, dict) and isinstance(jd.get("scoring_policy"), dict) else {}
    jd = validate_jd(jd)
    validated_policy = jd.get("scoring_policy") if isinstance(jd.get("scoring_policy"), dict) else {}
    policy = {**validated_policy, **raw_policy}
    semantic_enabled = policy.get("semantic_matching", True) is not False
    threshold = float(policy.get("semantic_threshold", DEFAULT_SEMANTIC_THRESHOLD))
    matcher = (
        NullSemanticMatcher()
        if not semantic_enabled
        else (semantic_matcher if semantic_matcher is not None else get_default_semantic_matcher())
    )

    if jd.get("schema_version") == 2 and (not jd.get("requirements") or any(item.get("severity") == "blocking" for item in jd.get("uncertain_fields", []))):
        raise ValueError("JD_V2_BLOCKED: resolve blocking JD diagnostics before scoring")
    candidates = _candidate_evidence(cv)
    valid_requirements = [
        item for item in expand_language_requirements(jd["requirements"])
        if item.get("criterion") in CRITERIA and item.get("criterion") != "projects"
    ]

    results = [
        _evaluate(
            item,
            candidates,
            semantic_matcher=matcher,
            semantic_threshold=threshold,
        )
        for item in valid_requirements
    ]
    criteria = _criteria(results, policy)
    active = [key for key in CRITERIA if criteria[key]["score"] is not None]
    active_weight = sum(jd["weights"].get(key, 0.0) for key in active)
    effective = {key: round(jd["weights"].get(key, 0.0) / active_weight, 6) if key in active and active_weight else 0.0 for key in CRITERIA}
    total = round(sum(criteria[key]["score"] * effective[key] for key in active), 2) if active else None
    matched, gaps = [item for item in results if item["status"] == "matched"], [item for item in results if item["status"] != "matched"]
    evidence = [f"{item['criterion']}: {item['requirement']}" for item in matched]
    missing = [f"{item['criterion']}: {item['requirement']}" for item in gaps]
    return {
        "document_id": cv.get("document_id"),
        "jd_id": jd["jd_id"],
        "overall_fit_percent": total,
        "score": total,
        "axis_scores": {key: criteria[key]["score"] for key in CRITERIA},
        "weights": {key: jd["weights"].get(key, 0.0) for key in CRITERIA},
        "effective_weights": effective,
        "active_criteria": active,
        "active_weight": round(active_weight, 6),
        "criteria": criteria,
        "requirement_results": results,
        "evidence": evidence,
        "evidence_items": [evidence_item for item in matched for evidence_item in item["evidence"]],
        "missing": missing,
        "gaps": [{"id": item["id"], "status": item["status"], "message": item["gap"]} for item in gaps],
        "uncertain": cv.get("uncertain_fields") if isinstance(cv.get("uncertain_fields"), list) else [],
        "estimated_level": _estimate_level(cv),
        "comment": {
            "summary": f"JD match score: {total}/100." if total is not None else "No JD criteria were specified.",
            "strengths": evidence[:5],
            "gaps": [item["gap"] for item in gaps if item["gap"]][:5],
            "interview_questions": [f"Hãy xác minh: {item['requirement']}." for item in gaps[:3]],
        },
    }


def score_directory(
    cv_dir: Path,
    jd: dict[str, Any] | Path,
    *,
    semantic_matcher: SemanticMatcher | None = None,
) -> list[dict[str, Any]]:
    normalized_jd = validate_jd(json.loads(jd.read_text(encoding="utf-8"))) if isinstance(jd, Path) else validate_jd(jd)
    results = [
        score_cv(json.loads(path.read_text(encoding="utf-8")), normalized_jd, semantic_matcher=semantic_matcher)
        for path in sorted(cv_dir.glob("*.json"))
        if path.name != "manifest.json"
    ]
    return sorted(results, key=lambda item: (-(item["score"] if item["score"] is not None else -1), str(item.get("document_id") or "")))
