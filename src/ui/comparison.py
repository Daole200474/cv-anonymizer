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


def experience_comparisons(score: dict, jd: dict, work: list[dict]) -> list[dict]:
    """Present recorded duration/scope; never assign total CV years to a specialty."""
    results = {row.get("id"): row for row in score.get("requirement_results") or []
               if isinstance(row, dict) and row.get("criterion") == "experience"}
    records = {row.get("path"): row for row in work}
    output = []
    for requirement in jd.get("requirements") or []:
        if requirement.get("criterion") != "experience":
            continue
        result = results.get(requirement.get("id"), {})
        detail = result.get("experience_comparison") or {}
        options = detail.get("options") or [{"domain": detail.get("domain") or requirement.get("domain"),
            "observed_years": detail.get("observed_years"), "source_paths": detail.get("source_paths") or []}]
        for option in options:
            paths = option.get("source_paths") or []
            output.append({"id": requirement.get("id"), "scope": detail.get("scope") or requirement.get("experience_scope") or "overall",
                "domain": option.get("domain") or ", ".join(requirement.get("alternatives") or []),
                "observed_years": option.get("observed_years"), "minimum_years": requirement.get("minimum_years"),
                "priority": requirement.get("priority"), "minimum_matches": detail.get("minimum_matches"),
                "recorded": bool(detail), "status": result.get("status"),
                "sources": [records[path] for path in dict.fromkeys(paths) if path in records]})
    return output


def comparison_links(score: dict) -> list[dict]:
    """Expose only recorded matched requirement IDs and their proof paths to the UI."""
    links = []
    for row in score.get("requirement_results") or []:
        if not isinstance(row, dict) or row.get("status") != "matched" or not row.get("id"):
            continue
        paths = sorted({str(item["path"]).strip() for item in row.get("evidence") or []
                        if isinstance(item, dict) and item.get("path") and str(item["path"]).strip()})
        if paths:
            links.append({"id": str(row["id"]), "criterion": row.get("criterion"), "paths": paths})
    return links


_DECIMAL_YEARS_RE = re.compile(r"(?<!\d)(\d+\.\d+)\s*năm\b")


def _format_years_months(value: float) -> str:
    total_months = max(0, int(round(float(value) * 12)))
    years, months = divmod(total_months, 12)
    parts: list[str] = []
    if years:
        parts.append(f"{years} năm")
    if months:
        parts.append(f"{months} tháng")
    return " ".join(parts) or "0 tháng"


def _humanize_gap_durations(message: str, row: dict | None = None) -> str:
    """Convert raw decimal year counts (e.g. '4.33 năm') into Vietnamese years and months."""
    if isinstance(row, dict) and row.get("criterion") == "experience":
        detail = row.get("experience_comparison")
        if isinstance(detail, dict) and not detail.get("options"):
            observed = detail.get("observed_years")
            minimum = detail.get("minimum_years")
            if isinstance(observed, (int, float)) and isinstance(minimum, (int, float)):
                return (
                    f"Có {_format_years_months(observed)} bằng chứng phù hợp, "
                    f"thấp hơn yêu cầu {_format_years_months(minimum)}"
                )
    return _DECIMAL_YEARS_RE.sub(lambda m: _format_years_months(float(m.group(1))), message)


def unmatched_requirement_reasons(score: dict) -> dict[str, str]:
    """Map unmatched requirement IDs (and legacy requirement text) to scoring gap reasons.

    Returns a clean dict keyed by requirement ID (or casefolded requirement text when ID
    is absent) containing only safe, evidence-backed gap explanations from scoring.
    """
    reasons: dict[str, str] = {}
    if not isinstance(score, dict):
        return reasons

    gap_by_id: dict[str, str] = {}
    for entry in score.get("gaps") or []:
        if isinstance(entry, dict):
            req_id = str(entry.get("id") or "").strip()
            msg = str(entry.get("message") or "").strip()
            if req_id and msg:
                gap_by_id[req_id] = msg

    for row in score.get("requirement_results") or []:
        if not isinstance(row, dict) or row.get("status") != "not_matched":
            continue
        req_id = str(row.get("id") or "").strip()
        msg = str(row.get("gap") or "").strip() or (gap_by_id.get(req_id, "") if req_id else "")
        if msg:
            msg = _humanize_gap_durations(msg, row)
        else:
            req_label = str(row.get("requirement") or "").strip()
            msg = f"Bằng chứng trong CV chưa đạt yêu cầu: {req_label}" if req_label else "Bằng chứng trong CV chưa đạt yêu cầu của tiêu chí này."
        if req_id:
            reasons[req_id] = msg
        else:
            req_label = str(row.get("requirement") or "").strip().casefold()
            if req_label:
                reasons[req_label] = msg

    for req_id, msg in gap_by_id.items():
        if req_id not in reasons:
            # Keep only gaps for requirements that were explicitly not_matched (not neutral not_evidenced).
            matching_rows = [
                row for row in score.get("requirement_results") or []
                if isinstance(row, dict) and str(row.get("id") or "").strip() == req_id
            ]
            if matching_rows and matching_rows[0].get("status") == "not_matched":
                reasons[req_id] = _humanize_gap_durations(msg, matching_rows[0])
    return reasons


def not_evidenced_requirement_reasons(score: dict) -> dict[str, str]:
    """Map not_evidenced requirement IDs to concise explanations from scoring gaps."""
    reasons: dict[str, str] = {}
    if not isinstance(score, dict):
        return reasons

    gap_by_id: dict[str, str] = {}
    for entry in score.get("gaps") or []:
        if isinstance(entry, dict) and entry.get("status") == "not_evidenced":
            req_id = str(entry.get("id") or "").strip()
            msg = str(entry.get("message") or "").strip()
            if req_id and msg:
                gap_by_id[req_id] = msg

    for row in score.get("requirement_results") or []:
        if not isinstance(row, dict) or row.get("status") != "not_evidenced":
            continue
        req_id = str(row.get("id") or "").strip()
        if not req_id:
            continue
        msg = str(row.get("gap") or "").strip() or gap_by_id.get(req_id, "")
        if msg:
            msg = _humanize_gap_durations(msg, row)
        else:
            req_label = str(row.get("requirement") or "").strip()
            msg = f"Không thấy bằng chứng trong CV cho: {req_label}" if req_label else "Chưa thấy bằng chứng rõ ràng trong CV cho tiêu chí này."
        reasons[req_id] = msg

    for req_id, msg in gap_by_id.items():
        if req_id not in reasons:
            reasons[req_id] = _humanize_gap_durations(msg)
    return reasons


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


