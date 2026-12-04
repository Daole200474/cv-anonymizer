"""Presentation decisions derived from scored evidence, never candidate scores."""
import re
import unicodedata

from src.scoring.rubric import match_detail


def matched_evidence_paths(score: dict) -> set[str]:
    return {str(evidence["path"]).strip()
            for row in score.get("requirement_results") or [] if isinstance(row, dict) and row.get("status") == "matched"
            for evidence in row.get("evidence") or [] if isinstance(evidence, dict) and evidence.get("path")}


def path_was_used(path: str, paths: set[str]) -> bool:
    return any(value == path or value.startswith(path + ".") or value.startswith(path + "[") for value in paths)


def build_comparison_summary(cv_role: str | None, jd_role: str | None, score: dict) -> dict:
    result = {"position":"unknown", "experience":"unknown", "experience_reason":None}
    if cv_role and jd_role:
        alias_or_capability_match = match_detail(jd_role, cv_role, allow_semantic=False)[0]
        cv_tokens, jd_tokens = _normalized_role_tokens(cv_role), _normalized_role_tokens(jd_role)
        if cv_tokens and jd_tokens:
            generic_testing_role = jd_tokens == {"qa_testing"} and "qa_testing" in cv_tokens
            result["position"] = "matched" if alias_or_capability_match or cv_tokens == jd_tokens or generic_testing_role else ("related" if cv_tokens & jd_tokens else "unmatched")
    statuses = [row.get("status") for row in score.get("requirement_results") or []
                if isinstance(row, dict) and row.get("criterion") == "experience"]
    if statuses:
        result["experience"] = "matched" if all(status == "matched" for status in statuses) else "unmatched"
    return result


_ROLE_IGNORED_TOKENS = {
    "junior", "middle", "mid", "senior", "lead", "leader", "intern", "fresher",
    "principal", "staff", "specialist", "officer", "associate",
    "chuyên", "viên", "nhân", "thực", "tập", "sinh",
}
_ROLE_GENERIC_SUFFIX_TOKENS = {
    "engineer", "developer", "engineering", "development", "programmer",
    "kỹ", "sư", "lập", "trình",
}
_ROLE_PHRASE_FAMILIES: tuple[tuple[str, str], ...] = (
    ("kiểm soát chất lượng sản phẩm số", "qa_testing"),
    ("kiểm soát chất lượng phần mềm", "qa_testing"),
    ("kiểm thử sản phẩm số", "qa_testing"),
    ("digital product quality control", "qa_testing"),
    ("kiểm thử phần mềm", "qa_testing"),
    ("software testing", "qa_testing"),
    ("quality assurance", "qa_testing"),
    ("quality control", "qa_testing"),
    ("kiểm thử", "qa_testing"),
    ("thử nghiệm", "qa_testing"),
    ("front-end", "frontend"),
    ("front end", "frontend"),
    ("giao diện", "frontend"),
    ("back-end", "backend"),
    ("back end", "backend"),
    ("full-stack", "fullstack"),
    ("full stack", "fullstack"),
    ("business analyst", "business_analyst"),
    ("phân tích nghiệp vụ", "business_analyst"),
    ("product owner", "product_management"),
    ("product manager", "product_management"),
    ("data analyst", "data_analytics"),
    ("data scientist", "data_science"),
    ("data engineer", "data_engineering"),
    ("phân tích dữ liệu", "data_analytics"),
)
_ROLE_TOKEN_FAMILIES = {
    "qa": "qa_testing",
    "qc": "qa_testing",
    "tester": "qa_testing",
    "testing": "qa_testing",
    "test": "qa_testing",
    "frontend": "frontend",
    "backend": "backend",
    "fullstack": "fullstack",
    "devops": "devops",
    "sre": "devops",
    "devsecops": "devops",
    "ba": "business_analyst",
}


def _normalized_role_tokens(role_value: str) -> set[str]:
    text = " ".join(unicodedata.normalize("NFKC", str(role_value or "")).casefold().split())
    families: set[str] = set()
    for phrase, canonical in _ROLE_PHRASE_FAMILIES:
        if phrase in text:
            families.add(canonical)
            text = text.replace(phrase, " ")
    raw_tokens = set(re.findall(r"[^\W_]+", text, re.UNICODE)) - _ROLE_IGNORED_TOKENS
    mapped = {_ROLE_TOKEN_FAMILIES.get(tok, tok) for tok in raw_tokens} | families
    if "fullstack" in mapped:
        mapped |= {"frontend", "backend"}
    specific = mapped - _ROLE_GENERIC_SUFFIX_TOKENS - {"control", "assurance", "quality"}
    return specific if specific else mapped


