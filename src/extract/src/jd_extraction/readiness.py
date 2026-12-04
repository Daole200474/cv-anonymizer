"""Structural scoring safety, separate from extraction accuracy estimates."""
import re

_CRITICAL = {
    "MULTI_ROLE_EXPERIENCE", "CONDITIONAL_TECHNOLOGY_REQUIREMENT",
    "CONDITIONAL_CREDENTIAL_REQUIREMENT", "UNRESOLVED_QUALIFICATION_UNITS",
    "AMBIGUOUS_CHOICE_GROUP",
    "AMBIGUOUS_EXPERIENCE_RANGE",
    "CONDITIONAL_EXPERIENCE_REQUIREMENT",
}


def assess_scoring_readiness(payload: dict, source_text: str,
                             qualification_lines: list[tuple[str, str]] | None = None) -> None:
    reasons = {item.get("reason_code") for item in payload.get("uncertain_fields", [])
               if isinstance(item, dict) and item.get("reason_code") in _CRITICAL}
    if re.search(r"không\s+hiển\s+thị|truncated|not\s+visible\s+in\s+(?:the\s+)?index", source_text, re.IGNORECASE):
        reasons.add("INCOMPLETE_SOURCE")
    if not payload.get("requirements"):
        reasons.add("NO_SCOREABLE_REQUIREMENTS")
    if any(priority == "required" and re.search(r"\[protected\s+info\]", line, re.IGNORECASE)
           for priority, line in qualification_lines or []):
        reasons.add("REDACTED_QUALIFICATION_SOURCE")
    source = payload.setdefault("source", {})
    source["scoring_readiness"] = {
        "status": "ready",
        "reasons": sorted(reasons),
        "meaning": "Non-blocking extraction diagnostics only; scoring does not require human review.",
    }
