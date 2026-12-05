"""Canonical job-description normalization and validation."""

from __future__ import annotations

import json
import hashlib
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from jsonschema import Draft202012Validator
from src.common.key_rotator import KeyRotator, get_global_rotator
from src.common.language_capabilities import language_mentions, language_skills, SKILL_LABELS
from .prompts import (build_jd_audit_prompt, build_jd_prompt, jd_response_schema,
                      build_jd_metadata_prompt, jd_metadata_schema)
from .ledger import MAX_QUALIFICATION_UNITS, extract_qualification_ledger
from .capabilities import normalize_capabilities
from .source_rules import refine_grounded_items
from .readiness import assess_scoring_readiness
from .experience import repair_duration_ranges
from .v2 import finalize_v2, qualification_lines as v2_qualification_lines, normalize_level, recover_named_technologies
from .v2 import is_publishable as jd_is_publishable  # noqa: F401 - compatibility facade export
from .languages import recover_source_languages, consolidate_languages
from .repairs import (
    repair_nested_education,
    ground_language_requirements,
    repair_source_priorities,
    deduplicate_choice_groups,
    move_industry_experience_to_review,
    normalize_qa_skill_lists,
    recover_system_testing_skills,
    repair_inherited_experience_years,
)

DEFAULT_WEIGHTS = {
    "experience": 0.20,
    "skills": 0.30,
    "tools": 0.25,
    "education": 0.10,
    "certifications": 0.10,
    "languages": 0.05,
}
CRITERIA = {"experience", "skills", "tools", "education", "certifications", "languages"}
CRITERIA_ORDER = ("experience", "skills", "tools", "education", "certifications", "languages")
ALTERNATIVE_CRITERIA = {"experience", "skills", "tools", "education", "certifications"}
PRIORITIES = {"required", "preferred"}
EXPERIENCE_SCOPES = {"overall", "evidence_scoped"}
EXPERIENCE_SCOPE_ALIASES = {
    "total": "overall",
    "total_experience": "overall",
    "general": "overall",
    "all_experience": "overall",
    "relevant": "evidence_scoped",
    "relevant_experience": "evidence_scoped",
    "scoped": "evidence_scoped",
    "domain_specific": "evidence_scoped",
    "role_specific": "evidence_scoped",
}
TOP_LEVEL = {
    "jd_id", "job_profile", "requirements", "responsibilities", "weights",
    "scoring_policy", "review_requirements", "uncertain_fields", "source",
}
TOP_LEVEL.add("schema_version")
REQUIRED_TOP_LEVEL = TOP_LEVEL - {"review_requirements", "schema_version"}
TOOL_ALIASES = {
    "jira software": "Jira", "jira tool": "Jira", "postman api": "Postman",
    "microsoft sql server": "SQL Server", "ms sql": "SQL Server", "mssql": "SQL Server",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "mongo": "MongoDB", "mongodb": "MongoDB",
    "reactjs": "React", "react.js": "React", "react js": "React",
    "nodejs": "Node.js", "node js": "Node.js",
    "nextjs": "Next.js", "next js": "Next.js", "vuejs": "Vue.js", "vue": "Vue.js",
    "golang": "Go", "csharp": "C#", ".net core": ".NET", "dotnet": ".NET",
    "springboot": "Spring Boot", "spring-boot": "Spring Boot",
    "k8s": "Kubernetes", "docker-compose": "Docker Compose",
}
REVIEW_CATEGORIES = {"soft_skill", "qualitative_experience", "work_style", "domain_context"}


def active_criteria(requirements: object) -> list[str]:
    """Return scoreable criteria that actually occur in a normalized JD."""
    if not isinstance(requirements, list):
        return []
    present = {
        item.get("criterion")
        for item in requirements
        if isinstance(item, dict) and item.get("criterion") in CRITERIA
    }
    return [criterion for criterion in CRITERIA_ORDER if criterion in present]


def equal_active_weights(requirements: object) -> dict[str, float]:
    """Allocate 100% across only the criteria present in the JD."""
    active = active_criteria(requirements)
    if not active:
        return dict(DEFAULT_WEIGHTS)
    share = round(1.0 / len(active), 6)
    weights = {criterion: (share if criterion in active else 0.0) for criterion in CRITERIA_ORDER}
    # Assign the rounding remainder to the first active criterion.
    weights[active[0]] = round(1.0 - sum(weights[key] for key in active[1:]), 6)
    return weights
_TITLE_LEVELS = {
    "junior": "Junior", "middle": "Middle", "mid": "Middle", "senior": "Senior",
    "lead": "Lead", "manager": "Manager",
}
_TARGET_LEVEL_ALIASES = {
    "intern": "Intern", "internship": "Intern", "thuc tap": "Intern",
    "fresher": "Fresher", "entry level": "Fresher",
    "junior": "Junior", "jr": "Junior", "l1 junior": "Junior",
    "middle": "Middle", "mid": "Middle",
    "senior": "Senior", "sr": "Senior",
    "lead": "Lead", "team lead": "Lead", "tech lead": "Lead",
    "manager": "Manager",
}
_TITLE_LEVEL_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?P<level>junior|middle|mid|senior|lead|manager)\b"
    r".{0,45}\b(developer|engineer|tester|designer|analyst|manager)\b",
    re.IGNORECASE,
)
_EMBEDDED_TARGET_LEVEL_RE = re.compile(
    r"\b(?:looking\s+for|hiring|seeking|position\s*(?:is|:)?|vị\s*trí)\s+"
    r"(?:a|an)?\s*(?P<level>junior|middle|mid|senior|lead|manager)\b"
    r".{0,45}\b(developer|engineer|tester|designer|analyst|manager)\b",
    re.IGNORECASE,
)
_LABELED_TARGET_LEVEL_RE = re.compile(
    r"\b(?:career\s+level|seniority|target\s+level|level|cấp\s*bậc|cấp\s*độ)\s*(?:is|:)?\s*"
    r"(?P<level>intern|internship|fresher|junior|jr|middle|mid|senior|sr|lead|manager)\b",
    re.IGNORECASE,
)
_CHOICE_GROUP_RE = re.compile(
    r"(?:\bat\s+least\s+(?P<count>\d+)\s+of(?:\s+the\s+following)?|(?:ít\s*nhất|tối\s*thiểu)\s+(?P<vi_count>\d+)\s+trong(?:\s+các)?(?:\s+kỹ\s*năng|\s+công\s*nghệ|\s+ngôn\s*ngữ)?(?:\s+sau)?)\s*:?[\s]*(?P<options>.*)$",
    re.IGNORECASE,
)
_LANGUAGE_SCORE_RE = re.compile(
    r"(?:\b(?P<language>english|vietnamese|japanese|korean|chinese|tiếng\s*anh|tiếng\s*nhật|tiếng\s*hàn|tiếng\s*trung)\s+"
    r"(?P<score_type>toeic|ielts|toefl|jlpt|topik|hsk)\s*(?:score)?\s*"
    r"(?:of\s*)?(?:at\s*least|minimum|>=|≥|tối\s*thiểu|từ)?\s*(?P<score>\d+(?:\.\d+)?)\s*\+?"
    r"|\b(?P<score_type2>toeic|ielts|toefl)\s*(?:>=|≥|tối\s*thiểu|từ|at\s*least|minimum)?\s*(?P<score2>\d+(?:\.\d+)?)\s*(?:\+|trở\s*lên)?)",
    re.IGNORECASE,
)
_EDUCATION_DETAIL_RE = re.compile(
    r"(?:\b(?P<degree>(?:associate'?s|college|bachelor'?s|master'?s|ph\.?d|doctorate)(?:\s*(?:/|or)\s*(?:associate'?s|college|bachelor'?s|master'?s|ph\.?d|doctorate))?)\s+(?:degree\s+)?(?:in|of)\s+(?P<major>[^.\n;]{2,120})"
    r"|\b(?:tốt\s*nghiệp\s*|trình\s*độ\s*|bằng\s*)?(?P<vi_degree>(?:đại\s*học|cao\s*đẳng|cử\s*nhân|kỹ\s*sư|thạc\s*sĩ|tiến\s*sĩ)(?:\s*(?:/|-|hoặc)\s*(?:đại\s*học|cao\s*đẳng|cử\s*nhân|kỹ\s*sư|thạc\s*sĩ|tiến\s*sĩ))?)\s+(?:chuyên\s*ngành|ngành)\s+(?P<vi_major>[^.\n;]{2,120}))",
    re.IGNORECASE,
)
_EDUCATION_DEGREE_ONLY_RE = re.compile(
    r"(?:\b(?:tốt\s*nghiệp|trình\s*độ(?:\s*học\s*vấn)?|học\s*vấn|bằng)\s*:?\s*(?P<vi_degree>(?:đại\s*học|cao\s*đẳng|cử\s*nhân|kỹ\s*sư|thạc\s*sĩ|tiến\s*sĩ)(?:\s*(?:/|-|hoặc)\s*(?:đại\s*học|cao\s*đẳng|cử\s*nhân|kỹ\s*sư|thạc\s*sĩ|tiến\s*sĩ))*)"
    r"|\b(?P<en_degree>(?:associate'?s|college|bachelor'?s|master'?s|ph\.?d|doctorate)(?:\s*(?:/|or)\s*(?:associate'?s|college|bachelor'?s|master'?s|ph\.?d|doctorate))*\s+degree)\b)",
    re.IGNORECASE,
)
_RESPONSIBILITY_SECTION_HEADINGS = {
    "job description", "job responsibilities", "responsibilities", "key responsibilities",
    "what you will do", "what you'll do", "duties", "role overview", "your responsibilities",
    "mô tả công việc", "trách nhiệm", "trách nhiệm công việc", "nhiệm vụ", "nhiệm vụ chính", "công việc chính",
}
_REQUIRED_SECTION_HEADINGS = {"requirements", "qualifications", "must have", "what we are looking for", "what we're looking for", "your skills and experience", "skills and experience", "your skills", "yêu cầu", "yêu cầu công việc", "yêu cầu ứng viên", "yêu cầu bắt buộc", "tiêu chí bắt buộc"}
_PREFERRED_SECTION_HEADINGS = {"preferred", "nice to have", "nice-to-have", "plus", "ưu tiên", "yêu cầu ưu tiên", "tiêu chí ưu tiên"}
_NON_REQUIREMENT_SECTION_HEADINGS = {
    "job overview", "job description", "job responsibilities", "responsibilities", "what you will do",
    "why you'll love working here", "about us", "about the team", "what we offer",
    "trách nhiệm", "nhiệm vụ", "mô tả công việc", "quyền lợi", "phúc lợi",
}
_TECHNICAL_LINE_FALLBACKS = (
    (re.compile(r"\brest(?:ful)?\s+apis?\b", re.IGNORECASE), "skills", "REST APIs"),
    (re.compile(r"\bfrontend\s+(?:applications?|development|components?)\b", re.IGNORECASE), "skills", "Frontend Development"),
    (re.compile(r"\b(?:software\s+testing|test(?:ing)?)\s+(?:theory|principles?|concepts?)\b", re.IGNORECASE), "skills", "Software Testing Theory"),
    (re.compile(r"\b(?:manual\s+(?:software\s+)?testing|manual\s+test|functional\s+testing|exploratory\s+testing)\b", re.IGNORECASE), "skills", "Manual Testing"),
    (re.compile(r"\bmanual\b(?=.{0,60}\btesting\b)", re.IGNORECASE), "skills", "Manual Testing"),
    (re.compile(r"(?:kiểm\s*thử\s*thủ\s*công|kiểm\s*thử\s*bằng\s*tay)", re.IGNORECASE), "skills", "Manual Testing"),
    (re.compile(r"\bfunctional\b(?=.{0,60}\btesting\b)", re.IGNORECASE), "skills", "Functional Testing"),
    (re.compile(r"\bintegration\b(?=.{0,60}\btesting\b)", re.IGNORECASE), "skills", "Integration Testing"),
    (re.compile(r"\bregression\b(?=.{0,60}\btesting\b)", re.IGNORECASE), "skills", "Regression Testing"),
    (re.compile(r"kiểm\s*thử\s*chức\s*năng", re.IGNORECASE), "skills", "Functional Testing"),
    (re.compile(r"(?:kiểm\s*thử\s*)?tích\s*hợp", re.IGNORECASE), "skills", "Integration Testing"),
    (re.compile(r"(?:kiểm\s*thử\s*)?hồi\s*quy", re.IGNORECASE), "skills", "Regression Testing"),
    (re.compile(r"\b(?:test\s+case(?:s)?|test\s+design|test\s+scenarios?)\b", re.IGNORECASE), "skills", "Test Case Design"),
    (re.compile(r"\btest\s+(?:plans?|planning)\b|lập\s*(?:kế\s*hoạch|phương\s*án)\s*kiểm\s*thử", re.IGNORECASE), "skills", "Test Planning"),
    (re.compile(r"(?:thiết\s*kế\s*)?test\s*case", re.IGNORECASE), "skills", "Test Case Design"),
    (re.compile(r"\b(?:test\s+management|test\s+case\s+management|tracking\s+(?:defects?|bugs?|issues?)|(?:defect|bug|issue)\s+(?:tracking|management)|test\s+evidence)\b", re.IGNORECASE), "skills", "Test Management and Defect Tracking"),
    (re.compile(r"\b(?:defect|bug|issue)\s+lifecycle\b", re.IGNORECASE), "skills", "Defect Lifecycle Management"),
    (re.compile(r"quản\s*lý\s*vòng\s*đời\s*lỗi", re.IGNORECASE), "skills", "Defect Lifecycle Management"),
    (re.compile(r"\b(?:requirements?\s+analysis|risk\s+assessment)\b", re.IGNORECASE), "skills", "Requirements Analysis and Test Risk Assessment"),
    (re.compile(r"(?:phân\s*tích\s*yêu\s*cầu|đánh\s*giá\s*rủi\s*ro)", re.IGNORECASE), "skills", "Requirements Analysis and Test Risk Assessment"),
    (re.compile(r"\b(?:automation\s+testing|automated\s+testing|test\s+automation)\b", re.IGNORECASE), "skills", "Test Automation"),
    (re.compile(r"\bautomated\b(?=.{0,60}\btesting\b)", re.IGNORECASE), "skills", "Test Automation"),
    (re.compile(r"kiểm\s*thử\s*tự\s*động", re.IGNORECASE), "skills", "Test Automation"),
    (re.compile(r"\bapi\s+testing\b", re.IGNORECASE), "skills", "API Testing"),
    (re.compile(r"(?:kiểm\s*thử\s*api|\bapi\b)", re.IGNORECASE), "skills", "API Testing"),
    (re.compile(r"\broot[- ]cause\s+analysis\b", re.IGNORECASE), "skills", "Root Cause Analysis"),
    (re.compile(r"\b(?:data\s+quality|business\s+rules?)\b", re.IGNORECASE), "skills", "Data Quality and Business Rule Validation"),
    (re.compile(r"\b(?:interfaces?|integrations?|end-to-end\s+workflows?)\b", re.IGNORECASE), "skills", "Integration and End-to-End Workflow Validation"),
    (re.compile(r"\bci\s*/\s*cd\b", re.IGNORECASE), "tools", "CI/CD"),
    (re.compile(r"\baws\b(?=.{0,80}\b(?:cloud|delivery|environment))|\bcloud-based\s+delivery\b", re.IGNORECASE), "tools", "AWS Cloud Delivery"),
    (re.compile(r"\b(?:azure\s+devops|azure\s+test\s+plans|confluence)\b.*\b(?:comparable|test\s+management|collaboration\s+tools?)\b", re.IGNORECASE), "tools", "Test Management and Collaboration Tool"),
    (re.compile(r"\b(?:non-functional\s+quality|performance|reliability|usability|accessibility|security)\b", re.IGNORECASE), "skills", "Non-functional Quality Testing"),
    (re.compile(r"\bsql\b", re.IGNORECASE), "skills", "SQL"),
    (re.compile(r"\bproduction\s+incidents?\b", re.IGNORECASE), "skills", "Production Incident Analysis"),
    (re.compile(r"sự\s*cố\s*production", re.IGNORECASE), "skills", "Production Incident Analysis"),
)
_JIRA_EQUIVALENT_RE = re.compile(
    r"(?:\bjira\s+(?:or|/|and)\s+(?:an?\s+)?equivalent\b|\b(?:an?\s+)?equivalent\s+(?:to\s+)?jira\b|jira\s+hoặc\s+công\s+cụ\s+tương\s+đương)",
    re.IGNORECASE,
)
# These are recruitment-post sections or lines that do not provide evidence for
# CV-to-JD matching. They are removed before text reaches an external parser.
_NON_MATCHING_SECTION_MARKERS = (
    "quyền lợi", "phúc lợi", "chế độ", "đãi ngộ", "mức lương", "thu nhập",
    "lương thưởng", "thời gian làm việc", "địa điểm làm việc", "cách thức ứng tuyển",
    "thông tin liên hệ", "liên hệ", "benefit", "benefits", "compensation", "salary",
    "working time", "working hours", "work location", "how to apply", "contact information",
    "additional information", "other information", "thông tin khác", "thông tin chung",
)
_NON_MATCHING_LINE_MARKERS = _NON_MATCHING_SECTION_MARKERS + (
    "bảo hiểm", "du lịch", "teambuilding", "team building", "nghỉ phép", "thưởng",
    "email", "số điện thoại", "hotline", "website", "http://", "https://", "www.",
)
_HEADING_PREFIX = re.compile(r"^\s*(?:#{1,6}\s*|[0-9]+[.)]\s*|[-*•]\s*)?(?P<heading>[^:]{2,80}?)(?:\s*#+)?\s*:?\s*$")
_EMAIL_OR_PHONE = re.compile(r"(?:\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b)|(?:\+?\d[\d\s().-]{7,}\d)", re.IGNORECASE)
_MATCHABLE_SECTION_HEADINGS = {
    "mô tả công việc", "yêu cầu", "yêu cầu công việc", "yêu cầu ứng viên",
    "trách nhiệm", "nhiệm vụ", "job description", "requirements",
    "qualifications", "responsibilities", "what you will do", "what we are looking for",
}
_JD_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "jd.schema.json"


class JDValidationError(ValueError):
    """Raised when a normalized JD cannot be used for scoring."""


class JDParserBlocked(RuntimeError):
    """Raised when LLM parsing was requested but no API key is available."""


class JDParser(Protocol):
    def parse(self, text: str) -> dict[str, Any]: ...


@lru_cache(maxsize=1)
def _jd_schema_validator() -> Draft202012Validator:
    """Load the committed, machine-readable normalized-JD contract once."""
    try:
        schema = json.loads(_JD_SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"JD schema is unavailable: {_JD_SCHEMA_PATH}") from exc
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _validate_canonical_jd_schema(payload: dict[str, Any]) -> None:
    """Reject canonical output that drifts from ``jd.schema.json``."""
    errors = sorted(_jd_schema_validator().iter_errors(payload), key=lambda error: list(error.absolute_path))
    if not errors:
        return
    error = errors[0]
    path = ".".join(str(part) for part in error.absolute_path) or "root"
    raise JDValidationError(f"JD_SCHEMA_INVALID:{path}: {error.message}")


@dataclass
class MockJDParser:
    payload: dict[str, Any]

    def parse(self, text: str) -> dict[str, Any]:
        result = dict(self.payload)
        result["source"] = {"type": "txt", "parser": "mock", "confidence": 1.0}
        return result


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _number(value: Any, *, field: str) -> float | None:
    if value in (None, "", "unknown"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise JDValidationError(f"{field} must be numeric or null") from exc


def _canonical_tool(value: str) -> str:
    return TOOL_ALIASES.get(value.casefold(), value)


def _matches_marker(text: str, markers: tuple[str, ...]) -> bool:
    normalized = " ".join(text.casefold().split())
    return any(marker in normalized for marker in markers)


def _is_non_matching_line(text: str) -> bool:
    """Return whether a line belongs to benefits/contact/logistics content."""
    logistics = re.search(r"\bcommitment\b.*(?:full[- ]time|\d+\s*days?/(?:week|month))", text, re.IGNORECASE)
    return bool(logistics or _EMAIL_OR_PHONE.search(text)) or _matches_marker(text, _NON_MATCHING_LINE_MARKERS)


def _is_section_heading(line: str, heading: str) -> bool:
    normalized = " ".join(heading.casefold().split())
    structural = bool(re.match(r"^\s*(?:#{1,6}\s+|[0-9]+[.)]\s+)", line)) or line.rstrip().endswith(":")
    return structural or normalized in _MATCHABLE_SECTION_HEADINGS or _matches_marker(heading, _NON_MATCHING_SECTION_MARKERS)


def _section_priority(normalized_heading: str) -> str | None:
    """Classify a JD heading without guessing from ordinary requirement text.

    Many real postings use long headings such as ``REQUIRED QUALIFICATIONS,
    CAPABILITIES AND SKILLS``.  They have the same meaning as "Requirements",
    but do not match a fixed heading string.  This helper recognizes those
    headings only; it never classifies a bullet as a section.
    """
    normalized_heading = re.sub(r"[-–—]+", " ", normalized_heading.strip("*_ :"))
    normalized_heading = " ".join(normalized_heading.split())
    # Negated mandatory wording must not fall through to the required rule.
    if re.fullmatch(r"(?:ưu tiên\s*\(\s*yêu cầu không bắt buộc\s*\)|yêu cầu không bắt buộc)", normalized_heading):
        return "preferred"
    if normalized_heading in {"skills required", "required skills", "expected skills", "what we need from you", "what you bring", "who you are", "your profile", "your qualifications", "yêu cầu chung", "yêu cầu khác", "kỹ năng cần có"}:
        return "required"
    if normalized_heading in {"skills nice to have", "nice to haves", "good to have", "desired skills"}:
        return "preferred"
    if normalized_heading in {"technical skill", "technical skills", "soft skill", "soft skills", "skills", "experience", "education", "certifications", "language", "languages", "knowledge", "kiến thức nền tảng", "kiến thức", "kinh nghiệm", "học vấn", "học vấn và chuyên môn", "trình độ học vấn", "trình độ", "kỹ năng", "kỹ năng kỹ thuật", "kỹ năng chuyên môn", "phẩm chất", "thái độ"}:
        return "inherit_requirement"
    if normalized_heading in {"additional information", "other information", "about the role", "role overview", "about the company", "company information", "company profile", "thông tin công ty", "về công ty", "thông tin khác", "thông tin chung"}:
        return "non_requirement"
    if normalized_heading in _REQUIRED_SECTION_HEADINGS:
        return "required"
    if normalized_heading in _PREFERRED_SECTION_HEADINGS:
        return "preferred"
    if normalized_heading in _NON_REQUIREMENT_SECTION_HEADINGS:
        return "non_requirement"
    if re.search(
        r"\b(?:required|mandatory|must[- ]have)\b.*\b(?:qualifications?|capabilities|skills?|requirements?)\b",
        normalized_heading,
    ):
        return "required"
    if re.search(
        r"\b(?:preferred|desirable|nice[- ]to[- ]have)\b.*\b(?:qualifications?|capabilities|skills?|requirements?)\b",
        normalized_heading,
    ):
        return "preferred"
    if "yêu cầu" in normalized_heading and any(
        token in normalized_heading for token in ("bắt buộc", "cần có", "tối thiểu")
    ):
        return "required"
    if re.fullmatch(r"(?:các\s+)?(?:yêu cầu\s+)?(?:ưu tiên|khuyến khích)(?:\s+(?:kỹ năng|kinh nghiệm|ứng viên))?", normalized_heading):
        return "preferred"
    return None


def sanitize_jd_text_for_llm(text: str) -> str:
    """Keep only JD content useful for structured CV matching.

    The original JD remains with the recruiter workflow. This function returns a
    reduced transient copy for Gemini, so benefits, logistics and contact data
    are neither parsed as requirements nor sent to the provider.
    """
    # Markdown emphasis is presentation, not part of a section name.
    text = re.sub(r"(?m)^(\s*(?:#{1,6}\s*)?)\*\*([^*\n]+?)\*\*\s*:?[ \t]*$", r"\1\2", text)
    # Job boards link ordinary qualification words. Remove the destination,
    # then apply the existing contact filter to the visible text itself.
    text = re.sub(r"(?<!!)\[([^\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)", r"\1", text)
    kept: list[str] = []
    skipping_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if not skipping_section:
                kept.append("")
            continue
        heading = _HEADING_PREFIX.match(stripped)
        normalized_heading = (
            " ".join(heading.group("heading").casefold().split()) if heading else ""
        )
        if heading and (_section_priority(normalized_heading) is not None or _is_section_heading(line, heading.group("heading"))):
            skipping_section = _matches_marker(heading.group("heading"), _NON_MATCHING_SECTION_MARKERS)
            if not skipping_section and not _is_non_matching_line(stripped):
                kept.append(line)
            continue
        if not skipping_section and not _is_non_matching_line(stripped):
            kept.append(line)
    sanitized = "\n".join(kept).strip()
    if not sanitized:
        raise JDValidationError("JD has no matchable content after filtering benefits and contact details")
    return sanitized


def _experience_scope(value: Any) -> str | None:
    """Normalize common LLM labels without accepting arbitrary scope values."""
    scope = _text(value)
    if not scope:
        return None
    normalized = re.sub(r"[\s-]+", "_", scope.casefold()).strip("_")
    return EXPERIENCE_SCOPE_ALIASES.get(normalized, normalized)


def _integer(value: Any, *, field: str) -> int | None:
    number = _number(value, field=field)
    if number is None:
        return None
    if not number.is_integer():
        raise JDValidationError(f"{field} must be a whole number")
    return int(number)


def _alternatives(value: Any, *, criterion: str, field: str) -> list[str]:
    if value in (None, []):
        return []
    if not isinstance(value, list):
        raise JDValidationError(f"{field} must be an array")
    items = [_text(item) for item in value]
    normalized = [item for item in items if item]
    if not normalized:
        raise JDValidationError(f"{field} must contain at least one value")
    if criterion == "tools":
        normalized = [_canonical_tool(item) for item in normalized]
    if len({item.casefold() for item in normalized}) != len(normalized):
        raise JDValidationError(f"{field} must not contain duplicates")
    return normalized


def _title_from_filename(path: Path) -> str | None:
    """Use a meaningful source filename only as a transparent fallback title."""
    stem = re.sub(r"[_-]+", " ", path.stem).strip()
    normalized = " ".join(stem.casefold().split())
    if (
        not re.search(r"[a-zA-ZÀ-ỹ]", stem)
        or re.fullmatch(r"[0-9a-f]{8}(?: [0-9a-f]{4}){3} [0-9a-f]{12}", normalized)
        or normalized in {"jd", "job", "description", "job description", "document", "file", "untitled"}
    ):
        return None
    return " ".join(part.capitalize() if part.isupper() else part for part in stem.split())


def _requirement(raw: Any, index: int, version: int = 1) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise JDValidationError("each requirement must be an object")
    criterion, priority = _text(raw.get("criterion")), _text(raw.get("priority"))
    if criterion not in CRITERIA:
        raise JDValidationError(f"requirement {index} has an invalid criterion")
    if priority not in PRIORITIES:
        raise JDValidationError(f"requirement {index} priority must be required or preferred")
    name = _text(raw.get("name"))
    canonical_name = _text(raw.get("canonical_name")) or name
    language, domain = _text(raw.get("language")), _text(raw.get("domain"))
    degree, major = _text(raw.get("degree")), _text(raw.get("major"))
    minimum_years = _number(raw.get("minimum_years"), field="minimum_years")
    abilities = raw.get("language_skills") or []
    if not isinstance(abilities, list) or any(not isinstance(value, str) or value not in SKILL_LABELS for value in abilities):
        raise JDValidationError("language_skills must contain supported language abilities")
    if criterion == "languages":
        mentions = language_mentions(str(language or ""))
        if mentions:
            abilities = sorted(set(abilities) | language_skills(str(language)))
            language = mentions[0][0]
    minimum_score = _number(raw.get("minimum_score"), field="minimum_score")
    alternatives = _alternatives(raw.get("alternatives"), criterion=criterion, field="alternatives")
    minimum_matches = _integer(raw.get("minimum_matches"), field="minimum_matches")
    experience_scope = _experience_scope(raw.get("experience_scope"))
    if criterion in {"skills", "tools"} and not name and not alternatives:
        raise JDValidationError(f"requirement {index} needs name or alternatives")
    if criterion == "certifications" and not name and not alternatives:
        raise JDValidationError(f"requirement {index} needs name")
    if criterion == "experience" and minimum_years is None:
        raise JDValidationError(f"requirement {index} needs minimum_years")
    if experience_scope and experience_scope not in EXPERIENCE_SCOPES:
        raise JDValidationError(f"requirement {index} has an invalid experience_scope")
    if criterion != "experience" and experience_scope:
        raise JDValidationError(f"requirement {index} experience_scope is only valid for experience")
    if criterion == "languages" and not language:
        raise JDValidationError(f"requirement {index} needs language")
    if criterion == "education" and not (degree or major or name or alternatives):
        raise JDValidationError(f"requirement {index} needs degree, major or name")
    if criterion == "tools" and canonical_name:
        canonical_name = _canonical_tool(canonical_name)
    if alternatives:
        if criterion not in ALTERNATIVE_CRITERIA:
            raise JDValidationError(f"requirement {index} alternatives are only valid for skills or tools")
        if minimum_matches is None or not 1 <= minimum_matches <= len(alternatives):
            raise JDValidationError(f"requirement {index} minimum_matches must be between 1 and alternatives length")
        if not name:
            name = f"At least {minimum_matches} of: {', '.join(alternatives)}"
        canonical_name = canonical_name or name
    elif minimum_matches is not None:
        raise JDValidationError(f"requirement {index} minimum_matches requires alternatives")
    normalized = {
        "id": _text(raw.get("id")) or f"requirement-{index}",
        "criterion": criterion, "priority": priority,
        "name": name, "canonical_name": canonical_name,
        "minimum_years": minimum_years,
        "experience_scope": experience_scope or ("overall" if criterion == "experience" else None),
        "domain": domain,
        "language": language, "minimum_cefr": _text(raw.get("minimum_cefr")),
        **({"language_skills": sorted(set(abilities))} if criterion == "languages" else {}),
        "score_type": _text(raw.get("score_type")), "minimum_score": minimum_score,
        "degree": degree, "major": major,
        "alternatives": alternatives, "minimum_matches": minimum_matches,
    }
    if version == 2:
        if criterion != "experience" and minimum_years is not None:
            raise JDValidationError("JD v2 durations must use criterion experience")
        try:
            normalized["language_level"] = normalize_level(raw.get("language_level"))
        except (ValueError, TypeError) as exc:
            raise JDValidationError(str(exc)) from exc
        level = normalized["language_level"]
        if level and criterion != "languages":
            raise JDValidationError("language_level is only valid for languages")
        if level and level["system"] == "descriptive":
            raise JDValidationError("Descriptive language levels are reference-only in JD v2")
        if criterion == "languages" and raw.get("minimum_cefr") and not re.fullmatch(r"[ABC][12]", str(raw["minimum_cefr"]), re.I):
            raise JDValidationError("minimum_cefr may contain only CEFR levels")
        if level and level["system"] == "CEFR":
            normalized["minimum_cefr"] = level["value"]
        if level and level["system"] in {"IELTS", "TOEIC"}:
            if minimum_score is not None and minimum_score != float(level["value"]):
                raise JDValidationError("Conflicting language score thresholds")
            normalized.update(score_type=level["system"], minimum_score=float(level["value"]))
        if not raw.get("source_quote") or raw.get("source_section") not in {"required", "preferred"}:
            raise JDValidationError("JD v2 requirements need source_quote and source_section")
        normalized.update(source_quote=str(raw["source_quote"]), source_section=raw["source_section"],
                          source_quotes=raw.get("source_quotes") or [{"source_quote":raw["source_quote"], "source_section":raw["source_section"]}])
    return normalized



def _review_requirement(raw: Any, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise JDValidationError("each review requirement must be an object")
    text = _text(raw.get("text"))
    category = _text(raw.get("category"))
    priority = _text(raw.get("priority")) or "required"
    if not text:
        raise JDValidationError(f"review requirement {index} needs text")
    if category not in REVIEW_CATEGORIES:
        raise JDValidationError(f"review requirement {index} has an invalid category")
    if priority not in PRIORITIES:
        raise JDValidationError(f"review requirement {index} priority must be required or preferred")
    return {
        "id": _text(raw.get("id")) or f"review-requirement-{index}",
        "category": category,
        "priority": priority,
        "text": text,
    }


def _validated_review_requirements(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise JDValidationError("review_requirements must be an array")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(value, start=1):
        normalized = _review_requirement(item, index)
        if not _is_non_matching_line(normalized["text"]):
            result.append(normalized)
    if len({item["id"] for item in result}) != len(result):
        raise JDValidationError("review requirement ids must be unique")
    return result


def _policy(value: Any) -> dict[str, Any]:
    raw = value if isinstance(value, dict) else {}
    required = _number(raw.get("required_multiplier", 1.0), field="required_multiplier")
    preferred = _number(raw.get("preferred_multiplier", 0.5), field="preferred_multiplier")
    if required is None or preferred is None or required <= 0 or preferred < 0:
        raise JDValidationError("priority multipliers are invalid")
    return {
        "required_multiplier": required, "preferred_multiplier": preferred,
        "experience_mode": _text(raw.get("experience_mode")) or "proportional",
        "empty_criterion_rule": _text(raw.get("empty_criterion_rule")) or "exclude_and_renormalize",
        "match_mode": _text(raw.get("match_mode")) or "case_insensitive_and_normalized",
    }


def validate_jd(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate exactly one canonical JD contract; legacy JD JSON is rejected."""
    if not isinstance(payload, dict):
        raise JDValidationError("JD must be a JSON object")
    # ``review_requirements`` was added after persisted JD versions already
    # existed. It is optional on input and always present in normalized output.
    version = payload.get("schema_version", 1)
    if type(version) is not int or version not in {1, 2}:
        raise JDValidationError("Unsupported JD schema_version")
    if version == 2:
        payload = deepcopy(payload)
    missing, extra = REQUIRED_TOP_LEVEL - set(payload), set(payload) - TOP_LEVEL
    if missing:
        raise JDValidationError(f"missing_top_level={','.join(sorted(missing))}")
    if extra:
        raise JDValidationError(f"unexpected_top_level={','.join(sorted(extra))}")
    profile = payload.get("job_profile")
    if not isinstance(profile, dict) or not _text(profile.get("title")):
        raise JDValidationError("job_profile.title is required")
    if not isinstance(payload.get("requirements"), list):
        raise JDValidationError("requirements must be an array")
    raw_requirements = [
        item for item in payload["requirements"]
        if not (isinstance(item, dict) and item.get("criterion") == "projects")
    ]
    if version == 2:
        excluded = set()
        for warning in payload.get("uncertain_fields", []):
            if warning.get("severity") not in {"warning", "blocking"}:
                continue
            target = warning.get("requirement_id")
            match = re.match(r"^requirements\[(\d+)\]", str(warning.get("path") or ""))
            if not target and match and int(match[1]) < len(raw_requirements):
                target = raw_requirements[int(match[1])].get("id")
                warning["requirement_id"] = target
            if target:
                excluded.add(target)
        raw_requirements = [item for item in raw_requirements if item.get("id") not in excluded]
    requirements = [_requirement(item, index, version) for index, item in enumerate(raw_requirements, start=1)]
    if len({item["id"] for item in requirements}) != len(requirements):
        raise JDValidationError("requirement ids must be unique")
    weights = payload.get("weights")
    if isinstance(weights, dict) and ("education_certifications" in weights or "projects" in weights):
        legacy = dict(weights)
        edu_cert = float(legacy.pop("education_certifications", 0.10) or 0.10)
        legacy.pop("projects", None)
        if "education" not in legacy:
            legacy["education"] = round(edu_cert / 2, 4)
        if "certifications" not in legacy:
            legacy["certifications"] = round(edu_cert / 2, 4)
        total_w = sum(float(legacy.get(k, DEFAULT_WEIGHTS[k])) for k in DEFAULT_WEIGHTS)
        weights = {k: round(float(legacy.get(k, DEFAULT_WEIGHTS[k])) / total_w, 4) for k in DEFAULT_WEIGHTS}
        diff = round(1.0 - sum(weights.values()), 4)
        weights["skills"] = round(weights["skills"] + diff, 4)
    if not isinstance(weights, dict) or set(weights) != set(DEFAULT_WEIGHTS):
        raise JDValidationError(f"weights must contain exactly: {', '.join(DEFAULT_WEIGHTS)}")
    normalized_weights = {key: _number(value, field=f"weight {key}") for key, value in weights.items()}
    if any(value is None or value < 0 for value in normalized_weights.values()):
        raise JDValidationError("weights must be non-negative")
    if abs(sum(normalized_weights.values()) - 1.0) > 1e-6:
        raise JDValidationError("weights must sum to 1.0")
    if not isinstance(payload.get("responsibilities"), list):
        raise JDValidationError("responsibilities must be an array")
    review_requirements = _validated_review_requirements(payload.get("review_requirements", []))
    if not isinstance(payload.get("uncertain_fields"), list):
        raise JDValidationError("uncertain_fields must be an array")
    if not isinstance(payload.get("source"), dict):
        raise JDValidationError("source must be an object")
    normalized = {
        "jd_id": _text(payload.get("jd_id")) or "jd-unnamed",
        "job_profile": {
            "title": _text(profile.get("title")), "role": _text(profile.get("role")),
            "target_level": _text(profile.get("target_level")),
        },
        "requirements": requirements,
        "responsibilities": [text for text in (_text(item) for item in payload["responsibilities"]) if text],
        "review_requirements": review_requirements,
        "weights": normalized_weights, "scoring_policy": _policy(payload.get("scoring_policy")),
        "uncertain_fields": [item for item in payload["uncertain_fields"] if isinstance(item, dict)],
        "source": payload["source"],
    }
    if "schema_version" in payload:
        normalized["schema_version"] = version
    if version == 2:
        for raw, item in zip(payload.get("review_requirements", []), review_requirements):
            item.update({key: raw[key] for key in ("source_quote", "source_section", "source_quotes") if key in raw})
        for warning in normalized["uncertain_fields"]:
            if not all(field in warning for field in ("path", "reason_code", "note", "severity")) or warning["severity"] not in {"info", "warning", "blocking"}:
                raise JDValidationError("JD v2 uncertain_fields need path, reason_code, note and severity")
    _validate_canonical_jd_schema(normalized)
    return normalized


@dataclass
class GeminiJDParser:
    api_key: str | None = None
    model: str = "gemini-3.5-flash-lite"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout: float = 120.0
    audit: bool = True

    def parse(self, text: str) -> dict[str, Any]:
        lines = v2_qualification_lines(text, _requirement_section_lines(text))
        if self.audit and len(lines) > MAX_QUALIFICATION_UNITS:
            raise JDValidationError("JD_QUALIFICATION_LIMIT: split the source into one bounded JD")
        if self.audit and lines:
            payload = self._generate(build_jd_metadata_prompt(text), response_schema=jd_metadata_schema())
            payload.update(jd_id="jd-" + hashlib.sha256(text.encode()).hexdigest()[:16],
                           requirements=[], review_requirements=[], scoring_policy={},
                           source={"parser": "gemini", "confidence": 0.0})
        else:
            payload = self._generate(build_jd_prompt(text, lines))
        if self.audit:
            if lines:
                payload = extract_qualification_ledger(payload, lines, self._generate)
            else:
                payload = self._generate(build_jd_audit_prompt(text, payload, lines))
        source = payload.get("source")
        if isinstance(source, dict):
            source["quality_audit"] = self.audit
        return payload

    def _generate(self, prompt: str, response_schema: dict | None = None) -> dict[str, Any]:
        generation = {"temperature": 0, "responseMimeType": "application/json",
                      "responseJsonSchema": response_schema or jd_response_schema(),
                      "maxOutputTokens": 16384}
        if self.model.casefold().startswith("gemini-3"):
            level = os.getenv("LLM_JD_THINKING_LEVEL", "low").casefold()
            if level not in {"minimal", "low", "medium", "high"}:
                raise JDValidationError("Invalid LLM_JD_THINKING_LEVEL")
            generation["thinkingConfig"] = {"thinkingLevel": level.upper()}
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation,
        }).encode("utf-8")
        rotator = KeyRotator([key.strip() for key in self.api_key.split(",") if key.strip()]) if self.api_key else get_global_rotator()
        attempts = max(1, int(os.getenv("LLM_RETRY_ATTEMPTS", "4")))
        models = [self.model, *[item.strip() for item in (os.getenv("LLM_FALLBACK_MODELS") or "gemini-3.1-flash-lite").split(",") if item.strip() and item.strip() != self.model]]
        data: dict[str, Any] | None = None
        last_error: Exception | None = None
        for model in models:
            for attempt in range(attempts):
                key = rotator.get_current_key()
                request = urllib.request.Request(f"{self.base_url.rstrip('/')}/models/{model.strip().lower()}:generateContent?key={key}", data=body, headers={"Content-Type": "application/json"}, method="POST")
                try:
                    with urllib.request.urlopen(request, timeout=self.timeout) as response:
                        data = json.loads(response.read().decode("utf-8"))
                    return _decode_gemini_json(data)
                except urllib.error.HTTPError as exc:
                    details = exc.read().decode("utf-8", errors="replace")[:1000]
                    last_error = JDValidationError(f"Gemini HTTP {exc.code}: {details}")
                    if exc.code == 429 or (exc.code == 403 and "quota" in details.lower()):
                        rotator.rotate_on_quota_exceeded(key)
                        if attempt < attempts - 1:
                            time.sleep(12.0 if attempt >= max(1, rotator.total_keys - 1) else 1.5)
                        continue
                    elif exc.code == 404:
                        break
                    elif exc.code not in {500, 503}:
                        raise last_error from exc
                except (urllib.error.URLError, TimeoutError) as exc:
                    last_error = JDValidationError(f"Gemini request failed: {exc}")
                except (IndexError, KeyError, TypeError, json.JSONDecodeError):
                    last_error = JDValidationError("Gemini response did not contain valid JSON")
                if attempt < attempts - 1:
                    time.sleep(min(8, 2 ** attempt))
        raise last_error or JDValidationError("Gemini request failed")


def _decode_gemini_json(data: dict[str, Any]) -> dict[str, Any]:
    """Read the JSON object from Gemini's response without exposing its text."""
    content = "\n".join(str(part.get("text", "")) for part in data["candidates"][0]["content"]["parts"]).strip()
    try:
        value = json.loads(content)
    except json.JSONDecodeError:
        start, end = content.find("{"), content.rfind("}")
        if start < 0 or end <= start:
            raise
        value = json.loads(content[start:end + 1])
    if not isinstance(value, dict):
        raise JDValidationError("LLM response must be a JSON object")
    return value


def provider_from_environment() -> JDParser:
    rotator = get_global_rotator()
    if not rotator.has_keys():
        raise JDParserBlocked("LLM_API_KEY is not set; provide JD JSON or configure the parser key in .env")
    return GeminiJDParser(
        "",
        model=os.getenv("LLM_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite",
        base_url=os.getenv("LLM_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
        timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
        audit=os.getenv("LLM_JD_AUDIT", "1") != "0",
    )


def normalize_jd_json(payload: dict[str, Any]) -> dict[str, Any]:
    return validate_jd(payload)


_LLM_CRITERION_ALIASES = {
    "skill": "skills",
    "technical_skill": "skills",
    "technical_skills": "skills",
    "hard_skill": "skills",
    "hard_skills": "skills",
    "knowledge": "skills",
    "tool": "tools",
    "technology": "tools",
    "technologies": "tools",
    "framework": "tools",
    "frameworks": "tools",
    "platform": "tools",
    "platforms": "tools",
    "work_experience": "experience",
    "years_of_experience": "experience",
    "degree": "education",
    "degrees": "education",
    "academic": "education",
    "qualification": "education",
    "qualifications": "education",
    "certification": "certifications",
    "certificate": "certifications",
    "certificates": "certifications",
    "license": "certifications",
    "licenses": "certifications",
    "language": "languages",
    "foreign_language": "languages",
    "foreign_languages": "languages",
}

_LLM_PRIORITY_ALIASES = {
    "required": "required",
    "must_have": "required",
    "must-have": "required",
    "must have": "required",
    "mandatory": "required",
    "essential": "required",
    "preferred": "preferred",
    "nice_to_have": "preferred",
    "nice-to-have": "preferred",
    "nice to have": "preferred",
    "optional": "preferred",
    "plus": "preferred",
    "bonus": "preferred",
    "desirable": "preferred",
}


def _normalize_llm_priority(raw_priority: Any) -> str:
    key = " ".join(str(raw_priority or "").casefold().strip().split())
    return _LLM_PRIORITY_ALIASES.get(key, "unknown")


def _infer_review_category(raw_tag: str) -> str:
    tag = " ".join(str(raw_tag or "").casefold().replace("-", "_").split())
    if tag in REVIEW_CATEGORIES:
        return tag
    if any(token in tag for token in ("domain", "industry", "finance", "business", "project")):
        return "domain_context"
    if any(token in tag for token in ("style", "culture", "environment", "attitude", "proactive", "independent")):
        return "work_style"
    if any(token in tag for token in ("soft", "comm", "team", "interpersonal", "mentor", "collab")):
        return "soft_skill"
    return "qualitative_experience"


def _recover_llm_criteria_and_review_items(payload: dict[str, Any]) -> None:
    """Sanitize common LLM schema drift on text JDs while keeping JSON validation strict.

    Lightweight models occasionally emit singular criterion names (``skill``,
    ``tool``) or non-scoreable categories (``domain``, ``soft_skills``,
    ``projects``, ``other``) inside ``requirements[]`` especially after a
    recruiter edits and trims a JD. Known aliases are mapped to the 6 canonical
    criteria; non-scoreable items are moved into ``review_requirements[]`` and
    recorded in ``uncertain_fields`` instead of blocking the entire JD.
    """
    for extra_key in list(payload):
        if extra_key not in TOP_LEVEL:
            payload.pop(extra_key, None)

    review_raw = payload.get("review_requirements")
    review: list[dict[str, Any]] = []
    if isinstance(review_raw, list):
        for idx, r_item in enumerate(review_raw, start=1):
            if not isinstance(r_item, dict):
                continue
            r_text = _text(r_item.get("text")) or _text(r_item.get("name"))
            if not r_text:
                continue
            review.append({
                "id": _text(r_item.get("id")) or f"review-requirement-{idx}",
                "category": _infer_review_category(str(r_item.get("category") or "")),
                "priority": _normalize_llm_priority(r_item.get("priority")),
                "text": r_text,
                **{key: r_item[key] for key in ("source_quote", "source_section", "source_quotes") if key in r_item},
            })
    payload["review_requirements"] = review

    uncertain = payload.get("uncertain_fields")
    if not isinstance(uncertain, list):
        uncertain = []
        payload["uncertain_fields"] = uncertain

    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return

    retained: list[dict[str, Any]] = []
    for index, item in enumerate(requirements, start=1):
        if not isinstance(item, dict):
            continue
        raw_crit = _text(item.get("criterion")) or ""
        crit_key = "_".join(raw_crit.casefold().replace("-", " ").split())
        canonical_crit = crit_key if crit_key in CRITERIA else _LLM_CRITERION_ALIASES.get(crit_key)
        priority = _normalize_llm_priority(item.get("priority"))
        item["priority"] = priority

        if canonical_crit not in CRITERIA:
            label = (
                _text(item.get("name"))
                or _text(item.get("canonical_name"))
                or _text(item.get("domain"))
                or (", ".join(str(x) for x in (item.get("alternatives") or []) if x))
            )
            if label:
                review.append({
                    "id": _text(item.get("id")) or f"review-moved-{index}",
                    "category": _infer_review_category(crit_key or label),
                    "priority": priority,
                    "text": label,
                    **{key: item[key] for key in ("source_quote", "source_section", "source_quotes") if key in item},
                })
            uncertain.append({
                "path": f"requirements[{index - 1}].criterion",
                "reason_code": "UNSUPPORTED_REQUIREMENT_CRITERION",
                "note": f"Criterion '{raw_crit or 'empty'}' is not one of the 6 scoreable criteria; moved to review_requirements.",
            })
            continue

        item["criterion"] = canonical_crit
        if canonical_crit != "experience" and item.get("experience_scope") is not None:
            item.pop("experience_scope", None)

        # Guard against empty LLM items that lack any identifying label/options.
        has_alts = isinstance(item.get("alternatives"), list) and any(_text(x) for x in item["alternatives"])
        if canonical_crit in {"skills", "tools", "certifications"} and not _text(item.get("name")) and not has_alts:
            if _text(item.get("canonical_name")):
                item["name"] = _text(item.get("canonical_name"))
            elif _text(item.get("domain")):
                item["name"] = _text(item.get("domain"))
            else:
                continue
        if canonical_crit == "education" and not (
            _text(item.get("degree")) or _text(item.get("major")) or _text(item.get("name")) or has_alts
        ):
            continue

        retained.append(item)

    payload["requirements"] = retained


def _deduplicate_llm_ids(payload: dict[str, Any]) -> None:
    """Ensure requirement and review_requirement IDs are unique after LLM recovery."""
    for collection_key, prefix in (("requirements", "requirement"), ("review_requirements", "review-requirement")):
        items = payload.get(collection_key)
        if not isinstance(items, list):
            continue
        seen: set[str] = set()
        for idx, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            base_id = _text(item.get("id")) or f"{prefix}-{idx}"
            candidate = base_id
            suffix = 2
            while candidate in seen:
                candidate = f"{base_id}-{suffix}"
                suffix += 1
            item["id"] = candidate
            seen.add(candidate)


def _move_unquantified_llm_experience_to_review(payload: dict[str, Any]) -> None:
    """Move non-numeric LLM experience items to explicit review-only criteria.

    The scoring contract can only evaluate experience when the JD explicitly
    states a numeric duration. A qualitative statement such as "experience
    with SQL" must not be silently converted into a years-based threshold.
    Direct JSON stays strict; this recovery applies only to LLM text parsing.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    review = payload.get("review_requirements")
    if not isinstance(review, list):
        review = []
        payload["review_requirements"] = review

    retained: list[Any] = []
    for index, item in enumerate(requirements, start=1):
        if not isinstance(item, dict) or _text(item.get("criterion")) != "experience":
            retained.append(item)
            continue
        try:
            minimum_years = _number(item.get("minimum_years"), field="minimum_years")
        except JDValidationError:
            # Keep explicitly malformed numeric data visible to strict validation.
            retained.append(item)
            continue
        if minimum_years is not None:
            retained.append(item)
            continue
        label = _text(item.get("name")) or _text(item.get("domain")) or "Kinh nghiệm không nêu số năm"
        review.append({
            "id": _text(item.get("id")) or f"review-experience-{index}",
            "category": "qualitative_experience",
            "priority": _text(item.get("priority")) or "required",
            "text": label,
            **{key: item[key] for key in ("source_quote", "source_section", "source_quotes") if key in item},
        })
    payload["requirements"] = retained


def _recover_incomplete_llm_language_requirements(payload: dict[str, Any]) -> None:
    """Prevent an incomplete LLM language item from blocking the whole JD.

    A canonical language requirement must name its language.  Text parsing can
    recover a language accidentally placed in ``name`` (for example,
    ``English``).  Any other incomplete item is ambiguous, so it becomes a
    review-only note instead of an invalid scoring criterion.  Direct JSON
    imports remain strict in ``validate_jd``.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    language_names = {
        "english": "English", "vietnamese": "Vietnamese", "japanese": "Japanese",
        "korean": "Korean", "chinese": "Chinese", "german": "German",
        "spanish": "Spanish", "french": "French", "tiếng anh": "English",
        "tiếng việt": "Vietnamese", "tiếng nhật": "Japanese", "tiếng hàn": "Korean",
        "tiếng trung": "Chinese", "tiếng đức": "German", "tiếng tây ban nha": "Spanish",
        "tiếng pháp": "French",
    }
    review = payload.get("review_requirements")
    if not isinstance(review, list):
        review = []
        payload["review_requirements"] = review
    uncertain = payload.get("uncertain_fields")
    if not isinstance(uncertain, list):
        uncertain = []
        payload["uncertain_fields"] = uncertain

    retained: list[Any] = []
    for index, item in enumerate(requirements, start=1):
        if not isinstance(item, dict) or _text(item.get("criterion")) != "languages" or _text(item.get("language")):
            retained.append(item)
            continue
        candidate = _text(item.get("name")) or _text(item.get("canonical_name"))
        normalized_candidate = " ".join(candidate.casefold().split())
        recovered_language = language_names.get(normalized_candidate)
        if recovered_language:
            item["language"] = recovered_language
            retained.append(item)
            continue
        review.append({
            "id": _text(item.get("id")) or f"review-language-{index}",
            "category": "soft_skill",
            "priority": _text(item.get("priority")) or "required",
            "text": candidate or "Yêu cầu ngôn ngữ cần xác nhận",
        })
        uncertain.append({
            "path": f"requirements[{index - 1}]",
            "reason_code": "INCOMPLETE_LANGUAGE_REQUIREMENT",
            "note": "The parser omitted the language name, so this item is not used for scoring.",
        })
    payload["requirements"] = retained


def _repair_incomplete_choice_groups(payload: dict[str, Any]) -> None:
    """Avoid blocking a JD when an LLM emits a count without its options."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    uncertain = payload.get("uncertain_fields")
    if not isinstance(uncertain, list):
        uncertain = []
        payload["uncertain_fields"] = uncertain
    for index, item in enumerate(requirements, start=1):
        if not isinstance(item, dict) or item.get("minimum_matches") is None or item.get("alternatives"):
            continue
        item.pop("minimum_matches", None)
        uncertain.append({
            "path": f"requirements[{index - 1}].minimum_matches",
            "reason_code": "INCOMPLETE_CHOICE_GROUP",
            "note": "The source response supplied a choice count without the option list; it was not used for scoring.",
        })


def _recover_experience_choice_groups(payload: dict[str, Any]) -> None:
    """Make experience alternatives evidence-scoped instead of using total years.

    A requirement such as "two years in Java or .NET" can only be verified
    against dated work records mentioning one of those alternatives. It must
    never be fulfilled solely by a candidate's total years of experience.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    for item in requirements:
        if not isinstance(item, dict) or _text(item.get("criterion")) != "experience":
            continue
        if not item.get("alternatives"):
            continue
        item["experience_scope"] = "evidence_scoped"


def _recover_explicit_language_scores(payload: dict[str, Any], source_text: str) -> None:
    """Restore explicit test-score thresholds omitted by an LLM response."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    vi_lang_map = {
        "tiếng anh": "English", "tiếng nhật": "Japanese",
        "tiếng hàn": "Korean", "tiếng trung": "Chinese",
    }
    source_lines = _requirement_section_lines(source_text)
    has_duty_heading = any(re.sub(r"^#{1,6}\s*", "", line.strip()).strip(" :").casefold()
                           in _RESPONSIBILITY_SECTION_HEADINGS for line in source_text.splitlines())
    if not source_lines and not has_duty_heading:
        source_lines = [("required", source_text)]
    for priority, match in ((priority, match) for priority, line in source_lines
                            for match in _LANGUAGE_SCORE_RE.finditer(line)):
        raw_lang = match.group("language")
        score_type = (match.group("score_type") or match.group("score_type2") or "").upper()
        raw_score = match.group("score") or match.group("score2")
        if not score_type or not raw_score:
            continue
        if raw_lang:
            norm_lang = " ".join(raw_lang.casefold().split())
            language = vi_lang_map.get(norm_lang, raw_lang.title())
        else:
            language = "English"
        score = float(raw_score)
        # Validate realistic test score range to avoid capturing years like "IELTS 2024"
        if score_type == "IELTS" and not (1.0 <= score <= 9.0):
            continue
        if score_type == "TOEIC" and not (200.0 <= score <= 990.0):
            continue
        target = next(
            (
                item for item in requirements
                if isinstance(item, dict)
                and _text(item.get("criterion")) == "languages"
                and (_text(item.get("language")) or "").casefold() == language.casefold()
                and item.get("priority") == priority
                and (((_text(item.get("score_type")) or "").casefold() == score_type.casefold()
                      and item.get("minimum_score") == score)
                     or (not item.get("score_type") and item.get("minimum_score") is None
                         and not item.get("minimum_cefr")))
            ),
            None,
        )
        if target is None:
            target = {
                "id": f"language-score-{len(requirements) + 1}",
                "criterion": "languages",
                "priority": priority,
                "language": language,
            }
            requirements.append(target)
        target["score_type"] = score_type
        target["minimum_score"] = score
        target["minimum_cefr"] = None


def _recover_scoped_experience(payload: dict[str, Any]) -> None:
    """Keep an explicit role/domain duration separate from total experience."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    generic_labels = {"experience", "work experience", "professional experience", "overall experience", "total experience", "overall work experience", "total work experience", "kinh nghiệm"}
    for item in requirements:
        if not isinstance(item, dict) or _text(item.get("criterion")) != "experience":
            continue
        if _text(item.get("experience_scope")) not in {None, "overall", "total", "total_experience"}:
            continue
        label = _text(item.get("domain")) or _text(item.get("canonical_name")) or _text(item.get("name"))
        if label and " ".join(label.casefold().split()) not in generic_labels:
            item["experience_scope"] = "evidence_scoped"


def _recover_education_details(payload: dict[str, Any], source_text: str) -> None:
    """Preserve explicit degree-major text or recover omitted education requirements."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    match = _EDUCATION_DETAIL_RE.search(source_text)
    if match:
        degree = (match.group("degree") or match.group("vi_degree") or "").strip()
        major = (match.group("major") or match.group("vi_major") or "").strip(" .")
        has_education = False
        for item in requirements:
            if isinstance(item, dict) and _text(item.get("criterion")) == "education":
                has_education = True
                item["degree"] = _text(item.get("degree")) or degree
                item["major"] = _text(item.get("major")) or major
                if ("liên quan" in major.casefold()
                        and (item["major"] or "").casefold() in major.casefold()
                        and "liên quan" not in (item["major"] or "").casefold()):
                    item["major"] = major
        if not has_education and (degree or major):
            req_lines = _requirement_section_lines(source_text)
            for priority, line in req_lines:
                if _EDUCATION_DETAIL_RE.search(line):
                    requirements.append({
                        "id": f"recovered-education-{len(requirements) + 1}",
                    "source_quote": line,
                        "criterion": "education",
                        "priority": priority,
                        "name": f"{degree} chuyên ngành {major}" if degree and major else (degree or major),
                        "degree": degree or None,
                        "major": major or None,
                    })
                    break
        return

    # Fallback when JD states degree tier(s) without an explicit major (e.g. "Tốt nghiệp Đại học/Cao đẳng")
    has_education = any(
        isinstance(item, dict) and _text(item.get("criterion")) == "education"
        for item in requirements
    )
    if has_education:
        return
    for priority, line in _requirement_section_lines(source_text):
        deg_match = _EDUCATION_DEGREE_ONLY_RE.search(line)
        if deg_match:
            degree = (deg_match.group("vi_degree") or deg_match.group("en_degree") or "").strip(" .:-")
            if degree:
                requirements.append({
                    "id": f"recovered-education-{len(requirements) + 1}",
                    "source_quote": line,
                    "criterion": "education",
                    "priority": priority,
                    "name": degree,
                    "degree": degree,
                })
                break


def _recover_responsibilities(payload: dict[str, Any], source_text: str) -> None:
    """Populate responsibilities from explicit duty sections if the model returned none."""
    existing = payload.get("responsibilities")
    if isinstance(existing, list) and any(_text(item) for item in existing):
        return
    in_duty_section = False
    recovered: list[str] = []
    seen: set[str] = set()
    for raw_line in source_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading = _HEADING_PREFIX.match(line)
        normalized_heading = " ".join(heading.group("heading").casefold().split()) if heading else ""
        classification = _section_priority(normalized_heading) if heading else None
        if heading and (classification is not None or _is_section_heading(line, heading.group("heading"))):
            in_duty_section = normalized_heading in _RESPONSIBILITY_SECTION_HEADINGS or any(
                marker in normalized_heading
                for marker in ("mô tả công việc", "trách nhiệm", "nhiệm vụ", "responsibilities", "what you will do", "what you'll do")
            )
            continue
        if not in_duty_section or _is_non_matching_line(line):
            continue
        cleaned = re.sub(r"^\s*(?:[-*•–—+]|[0-9]+[.)])\s*", "", line).strip()
        key = cleaned.casefold()
        if cleaned and len(cleaned) >= 6 and key not in seen:
            seen.add(key)
            recovered.append(cleaned)
    if recovered:
        payload["responsibilities"] = recovered


def _duty_section_lines(source_text: str) -> list[str]:
    payload: dict[str, Any] = {}
    _recover_responsibilities(payload, source_text)
    return payload.get("responsibilities", [])


def _is_flat_qualification_child(parent: str, line: str) -> bool:
    """Recover short list labels when copying a website loses indentation."""
    intro = parent.splitlines()[0]
    if not re.search(r"chuyên\s*ngành|\bmajors?\b|degree\s+in|\bdatabases?\b|cơ sở dữ liệu|\brdbms\b", intro, re.IGNORECASE):
        return False
    label = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", line).strip()
    if not label or len(label) > 100 or label.endswith(":"):
        return False
    return not re.match(r"(?:có|thành thạo|hiểu|nắm|biết|tốt nghiệp|độ tuổi|ưu tiên|yêu cầu|sử dụng|viết|chủ động|at least|minimum|must|should|proficien\w*|knowledge|experience|familiar\w*|strong|ability|understand\w*|design|implement|build|write|use|work|develop|know|have)\b", label, re.IGNORECASE)


def _requirement_section_lines(source_text: str) -> list[tuple[str, str]]:
    """Return explicit candidate-requirement lines, never duty-only lines."""
    priority: str | None = None
    parent_indent: int | None = None
    parent_has_indented_children = False
    output: list[tuple[str, str]] = []
    for raw_line in source_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        indent = len(raw_line.expandtabs(4)) - len(raw_line.expandtabs(4).lstrip())
        heading = _HEADING_PREFIX.match(line)
        normalized_heading = " ".join(heading.group("heading").casefold().split()) if heading else ""
        classification = _section_priority(normalized_heading) if heading else None
        if (priority and parent_indent is not None
                and (indent > parent_indent or (indent == parent_indent
                     and not parent_has_indented_children and _is_flat_qualification_child(output[-1][1], line)))
                and classification not in {"required", "preferred", "non_requirement"}):
            # Degree majors and example technologies need their parent context.
            # Keep one source unit with its children, rather than isolated names.
            previous_priority, previous_text = output[-1]
            output[-1] = (previous_priority, previous_text + "\n" + line)
            parent_has_indented_children = parent_has_indented_children or indent > parent_indent
            continue
        inline = re.match(r"^(?:[-*]\s*)?(?:học vấn|education|kinh nghiệm|experience|skills|kỹ năng|ngoại ngữ|languages|certifications|chứng chỉ)\s*:\s*.+", line, re.IGNORECASE)
        if inline:
            output.append((priority or "required", line))
            parent_indent = None
            continue
        list_entry = bool(re.match(r"^(?:[-*•]\s+|\d+[.)]\s+)", line))
        qualification_intro = bool(priority and classification is None and line.endswith(":")
                                   and not re.match(r"^#{1,6}\s", line))
        if (heading and (classification is not None or _is_section_heading(line, heading.group("heading")))
                and not (priority and list_entry and classification is None)
                and not qualification_intro):
            parent_indent = None
            if classification == "required":
                priority = "required"
            elif classification == "preferred":
                priority = "preferred"
            elif classification == "inherit_requirement":
                priority = priority or "required"
            else:
                # A new structural heading must not inherit the preceding
                # section's priority (for example, "About the company").
                priority = None
            continue
        if priority:
            line_priority = "preferred" if re.match(
                r"^\[\s*(?:điểm\s*cộng|bonus|preferred|nice[- ]to[- ]have)\s*\]",
                line.strip(" -*•\t"), re.IGNORECASE) else priority
            output.append((line_priority, line))
            parent_indent = indent if line.endswith(":") else None
            parent_has_indented_children = False
    return output


def _recover_explicit_technical_requirements(payload: dict[str, Any], source_text: str) -> None:
    """Recover a small, high-confidence set of named requirements missed by a model.

    The fallback reads only explicit Requirements/Preferred sections. It never
    turns a responsibility sentence into a candidate scoring requirement.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    known = " ".join(
        " ".join(
            str(value) for value in (
                item.get("name"), item.get("canonical_name"), *(item.get("alternatives") or [])
            ) if value
        )
        for item in requirements if isinstance(item, dict)
    ).casefold().replace("restful", "rest")
    for priority, line in _requirement_section_lines(source_text):
        testing_context = bool(re.search(r"\b(?:test\w*|qa|qc|validat\w*|defects?|bugs?)\b|kiểm\s*thử|non-functional\s+quality", line, re.IGNORECASE))
        for pattern, criterion, name in _TECHNICAL_LINE_FALLBACKS:
            testing_only = any(word in name for word in ("Testing", "Test ", "Defect", "Validation", "Root Cause", "Incident"))
            if testing_only and not testing_context:
                continue
            if pattern.search(known):
                continue
            normalized_name = name.casefold().replace("restful", "rest")
            if pattern.search(line) and normalized_name not in known:
                requirements.append({
                    "id": f"recovered-technical-{len(requirements) + 1}",
                    "source_quote": line,
                    "criterion": criterion,
                    "priority": priority,
                    "name": name,
                })
                known = f"{known} {normalized_name}"


def _recover_equivalent_issue_tracking_tool(payload: dict[str, Any], source_text: str) -> None:
    """Keep ``Jira or equivalent`` as one capability rather than Jira-only."""
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    for priority, line in _requirement_section_lines(source_text):
        if not _JIRA_EQUIVALENT_RE.search(line):
            continue
        label = "Issue Tracking / Defect Management Tool"
        for item in requirements:
            if not isinstance(item, dict) or item.get("criterion") != "tools":
                continue
            names = " ".join(str(item.get(field) or "") for field in ("name", "canonical_name"))
            if "jira" in names.casefold() or label.casefold() in names.casefold():
                item["name"] = "Jira hoặc công cụ tương đương" if "hoặc" in line.casefold() else "Jira or equivalent"
                item["canonical_name"] = label
                item["priority"] = priority
                break
        else:
            requirements.append({
                "id": f"recovered-tool-{len(requirements) + 1}",
                    "source_quote": line,
                "criterion": "tools",
                "priority": priority,
                "name": "Jira hoặc công cụ tương đương" if "hoặc" in line.casefold() else "Jira or equivalent",
                "canonical_name": label,
            })


def _choice_options(value: str) -> list[str]:
    options = [part.strip(" -:;.") for part in re.split(r"\s*(?:,|/|\bor\b|\bhoặc\b)\s*", value, flags=re.IGNORECASE)]
    return [item for item in options if item and len(item) <= 80]


def _recover_explicit_choice_groups(payload: dict[str, Any], source_text: str) -> None:
    """Preserve source phrases like ``at least 2 of TypeScript, Python, Rust``.

    Models sometimes emit every option as an independent mandatory requirement,
    or move a Vietnamese ``ngôn ngữ`` choice list into ``review_requirements``.
    This deterministic recovery applies only when the numeric choice rule and
    its option list are explicit in the sanitized source text.
    """
    requirements = payload.get("requirements")
    if not isinstance(requirements, list):
        return
    review = payload.get("review_requirements")
    lines = [line.strip(" -*\t") for line in source_text.splitlines() if line.strip()]
    recovered: list[dict[str, Any]] = []
    consumed: set[int] = set()
    consumed_review: set[int] = set()
    for line_index, line in enumerate(lines):
        match = _CHOICE_GROUP_RE.search(line)
        if not match:
            continue
        raw_options = match.group("options").strip()
        if not raw_options and line_index + 1 < len(lines):
            raw_options = lines[line_index + 1]
        options = _choice_options(raw_options)
        required = int(match.group("count") or match.group("vi_count"))
        if len(options) < required or required < 1:
            continue
        normalized_options = {_norm_option(option) for option in options}
        already_structured = any(
            isinstance(item, dict)
            and item.get("minimum_matches") == required
            and {_norm_option(opt) for opt in (item.get("alternatives") or [])} == normalized_options
            for item in requirements
        )
        if already_structured:
            continue
        matches: list[tuple[int, dict[str, Any]]] = []
        for index, item in enumerate(requirements):
            if not isinstance(item, dict):
                continue
            label = _text(item.get("canonical_name")) or _text(item.get("name")) or ""
            label_terms = {_norm_option(part) for part in _choice_options(label)} | {_norm_option(label)}
            if normalized_options.intersection(label_terms):
                matches.append((index, item))
        review_matches: list[tuple[int, dict[str, Any]]] = []
        if isinstance(review, list):
            for r_idx, r_item in enumerate(review):
                if not isinstance(r_item, dict):
                    continue
                r_text = _text(r_item.get("text")) or ""
                r_terms = {_norm_option(part) for part in _choice_options(r_text)} | {_norm_option(r_text)}
                if normalized_options.intersection(r_terms):
                    review_matches.append((r_idx, r_item))
        if matches:
            criterion = _text(matches[0][1].get("criterion")) or "skills"
            priority = _text(matches[0][1].get("priority")) or "required"
            if criterion not in ALTERNATIVE_CRITERIA:
                criterion = "tools" if all(_canonical_tool(opt) in TOOL_ALIASES.values() for opt in options) else "skills"
        elif review_matches:
            criterion = "tools" if all(_canonical_tool(opt) in TOOL_ALIASES.values() for opt in options) else "skills"
            priority = _text(review_matches[0][1].get("priority")) or "required"
        else:
            # Explicit choice group in requirement section omitted or misrouted by LLM
            req_lines = {ln.strip(" -*\t") for _, ln in _requirement_section_lines(source_text)}
            if line not in req_lines:
                continue
            criterion = "tools" if all(_canonical_tool(opt) in TOOL_ALIASES.values() for opt in options) else "skills"
            priority = next((prio for prio, ln in _requirement_section_lines(source_text) if ln.strip(" -*\t") == line), "required")
        recovered.append({
            "id": f"choice-group-{line_index + 1}",
            "criterion": criterion,
            "priority": priority,
            "name": f"At least {required} of: {', '.join(options)}",
            "alternatives": options,
            "minimum_matches": required,
        })
        consumed.update(index for index, _ in matches)
        consumed_review.update(r_idx for r_idx, _ in review_matches)
    if recovered:
        payload["requirements"] = [item for index, item in enumerate(requirements) if index not in consumed] + recovered
        if isinstance(review, list) and consumed_review:
            payload["review_requirements"] = [item for idx, item in enumerate(review) if idx not in consumed_review]


def _norm_option(value: str) -> str:
    return " ".join(value.casefold().split())


def _level_key(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.casefold()).replace("đ", "d")
    return " ".join("".join(character for character in decomposed if not unicodedata.combining(character)).replace("/", " ").replace("-", " ").replace("_", " ").split())


def _explicit_target_levels(source_text: str) -> set[str]:
    """Return seniority labels stated directly in a job title or level field."""
    levels: set[str] = set()
    for line in source_text.splitlines():
        match = (
            _TITLE_LEVEL_RE.match(line.strip())
            or _EMBEDDED_TARGET_LEVEL_RE.search(line)
            or _LABELED_TARGET_LEVEL_RE.search(line)
        )
        if not match:
            continue
        canonical = _TARGET_LEVEL_ALIASES.get(_level_key(match.group("level")))
        if canonical:
            levels.add(canonical)
    return levels


def _normalize_target_level(payload: dict[str, Any], source_text: str) -> None:
    """Keep only a supported seniority label with direct JD evidence."""
    profile = payload.get("job_profile")
    if not isinstance(profile, dict):
        return
    raw_level = _text(profile.get("target_level"))
    explicit_levels = _explicit_target_levels(source_text)
    canonical = _TARGET_LEVEL_ALIASES.get(_level_key(raw_level)) if raw_level else None
    if canonical and canonical in explicit_levels:
        profile["target_level"] = canonical
        return
    if not canonical and len(explicit_levels) == 1:
        profile["target_level"] = next(iter(explicit_levels))
        return
    profile["target_level"] = None
    if canonical or not raw_level:
        return
    uncertain = payload.get("uncertain_fields")
    if not isinstance(uncertain, list):
        uncertain = []
        payload["uncertain_fields"] = uncertain
    uncertain.append({
        "path": "job_profile.target_level",
        "reason_code": "TARGET_LEVEL_NOT_EXPLICIT" if canonical else "UNSUPPORTED_TARGET_LEVEL",
        "note": "The target level is shown only when it is directly stated in the JD; recruiter confirmation is required.",
    })


def _flag_missing_scoreable_requirements(payload: dict[str, Any]) -> None:
    """Make an under-specified JD visible instead of silently scoring nothing."""
    requirements = payload.get("requirements")
    if isinstance(requirements, list) and requirements:
        return
    uncertain = payload.get("uncertain_fields")
    if not isinstance(uncertain, list):
        uncertain = []
        payload["uncertain_fields"] = uncertain
    if any(isinstance(item, dict) and item.get("reason_code") == "NO_SCOREABLE_REQUIREMENTS" for item in uncertain):
        return
    uncertain.append({
        "path": "requirements",
        "reason_code": "NO_SCOREABLE_REQUIREMENTS",
        "note": "No explicit scoreable candidate criteria were identified; the result has no active scoring criteria.",
    })


def _flag_conflicting_target_levels(payload: dict[str, Any], source_text: str) -> None:
    """Do not let a model choose a level when title-like source lines conflict."""
    levels = _explicit_target_levels(source_text)
    if len(levels) < 2:
        return
    profile = payload.get("job_profile")
    if not isinstance(profile, dict):
        return
    profile["target_level"] = None
    uncertain = payload.get("uncertain_fields")
    if not isinstance(uncertain, list):
        uncertain = []
        payload["uncertain_fields"] = uncertain
    uncertain.append({
        "path": "job_profile.target_level",
        "reason_code": "CONFLICTING_TARGET_LEVEL",
        "note": "Source JD contains conflicting title levels; recruiter confirmation is required.",
    })


def normalize_jd_text(
    text: str,
    *,
    parser: JDParser | None = None,
    weights: dict[str, float] | None = None,
    fallback_title: str | None = None,
    source_type: str = "text",
) -> dict[str, Any]:
    if not text.strip():
        raise JDValidationError("JD text is empty")
    sanitized_text = sanitize_jd_text_for_llm(text)
    requirement_lines = v2_qualification_lines(sanitized_text, _requirement_section_lines(sanitized_text))
    parsed = (parser or provider_from_environment()).parse(sanitized_text)
    if not isinstance(parsed, dict):
        raise JDValidationError("JD parser must return a JSON object")
    # Parsers used by tests and callers may reuse their payload. Never mutate it.
    parsed = json.loads(json.dumps(parsed, ensure_ascii=False))
    # These are non-scoring collections; Gemini may omit them when the source
    # has no clear duties or uncertainty notes. An empty list is canonical.
    parsed["schema_version"] = 2
    parsed.setdefault("responsibilities", [])
    parsed.setdefault("uncertain_fields", [])
    parsed["weights"] = weights or dict(DEFAULT_WEIGHTS)
    source = parsed.get("source")
    parsed["source"] = source if isinstance(source, dict) else {"note": str(source or "")}
    # The caller knows the actual file format; do not trust a model's guessed type.
    parsed["source"]["type"] = source_type
    parsed["source"].setdefault("parser", "llm")
    parsed["source"].setdefault("confidence", 0.0)
    parsed["source"].setdefault("weights_source", "override" if weights else "default")
    parsed["source"]["sanitized_before_llm"] = True
    repair_duration_ranges(parsed, requirement_lines)
    refine_grounded_items(parsed, requirement_lines)
    normalize_capabilities(parsed, requirement_lines)
    repair_nested_education(parsed, requirement_lines)
    repair_source_priorities(parsed, requirement_lines)
    _recover_llm_criteria_and_review_items(parsed)
    repair_inherited_experience_years(parsed, requirement_lines)
    _move_unquantified_llm_experience_to_review(parsed)
    _recover_incomplete_llm_language_requirements(parsed)
    _repair_incomplete_choice_groups(parsed)
    _recover_experience_choice_groups(parsed)
    ground_language_requirements(parsed, requirement_lines)
    recover_source_languages(parsed, requirement_lines)
    _recover_explicit_language_scores(parsed, sanitized_text)
    consolidate_languages(parsed)
    _recover_scoped_experience(parsed)
    _recover_education_details(parsed, sanitized_text)
    _recover_responsibilities(parsed, sanitized_text)
    if not parsed["source"].get("qualification_ledger"):
        _recover_explicit_choice_groups(parsed, sanitized_text)
        _recover_equivalent_issue_tracking_tool(parsed, sanitized_text)
        _recover_explicit_technical_requirements(parsed, sanitized_text)
    move_industry_experience_to_review(parsed, requirement_lines)
    recover_system_testing_skills(parsed, requirement_lines)
    normalize_qa_skill_lists(parsed)
    deduplicate_choice_groups(parsed)
    _normalize_target_level(parsed, sanitized_text)
    if parsed["source"].get("fresher_accepted") and not parsed.get("job_profile", {}).get("target_level"):
        parsed["job_profile"]["target_level"] = "Fresher"
    _flag_conflicting_target_levels(parsed, sanitized_text)
    _flag_missing_scoreable_requirements(parsed)
    _deduplicate_llm_ids(parsed)
    assess_scoring_readiness(parsed, sanitized_text, requirement_lines)
    profile = parsed.get("job_profile")
    if fallback_title and (not isinstance(profile, dict) or not _text(profile.get("title"))):
        parsed["job_profile"] = {
            "title": fallback_title,
            "role": _text(profile.get("role")) if isinstance(profile, dict) else None,
            "target_level": _text(profile.get("target_level")) if isinstance(profile, dict) else None,
        }
        parsed["source"]["title_source"] = "filename_fallback"
        uncertain = parsed.get("uncertain_fields")
        if not isinstance(uncertain, list):
            uncertain = []
            parsed["uncertain_fields"] = uncertain
        uncertain.append({
            "path": "job_profile.title",
            "note": "Title derived from the source filename because the LLM response omitted it.",
        })
    recover_named_technologies(parsed, requirement_lines)
    finalize_v2(parsed, requirement_lines, sanitized_text, _TECHNICAL_LINE_FALLBACKS)
    try:
        return validate_jd(parsed)
    except JDValidationError as exc:
        if "job_profile.title" in str(exc):
            raise JDValidationError(
                "JD_LLM_OUTPUT_INVALID: job_profile.title is missing. "
                "Use a JD with an explicit position title or a meaningful source filename."
            ) from exc
        raise


def load_and_normalize(path: Path, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return normalize_jd_json(json.loads(text))
    return normalize_jd_text(
        text,
        parser=parser,
        weights=weights,
        fallback_title=_title_from_filename(path),
        source_type=path.suffix.lower().lstrip(".") or "text",
    )
