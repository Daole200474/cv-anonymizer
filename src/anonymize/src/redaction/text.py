from __future__ import annotations

from collections import Counter
from ..models import Detection

DIRECT = {
    "PERSON_NAME",
    "EMAIL",
    "PHONE",
    "DOB",
    "GENDER",
    "MARITAL_STATUS",
    "EXACT_ADDRESS",
    "NATIONAL_ID",
    "PASSPORT",
    "PERSONAL_URL",
    "SOCIAL_HANDLE",
}
SENSITIVE = {
    "PERSON_NAME",
    "EMAIL",
    "PHONE",
    "DOB",
    "GENDER",
    "MARITAL_STATUS",
    "EXACT_ADDRESS",
    "NATIONAL_ID",
    "PASSPORT",
    "PERSONAL_URL",
    "SOCIAL_HANDLE",
    "CLIENT",
    "PROJECT_CODENAME",
    "ORGANIZATION",
    "PUBLICATION",
    "AWARD",
    "SCHOOL",
}
INDIRECT = {"PROJECT", "PRECISE_DATE", "EDUCATION_PERIOD", "LOCATION"}
PRIORITY = (
    {name: 3 for name in DIRECT}
    | {name: 2 for name in SENSITIVE if name not in DIRECT}
    | {name: 1 for name in INDIRECT}
)
PLACEHOLDERS = {
    "PERSON_NAME": "[FULL_NAME]",
    "EMAIL": "[EMAIL]",
    "PHONE": "[+84_PHONE]",
    "DOB": "[DOB]",
    "GENDER": "[GEN]",
    "MARITAL_STATUS": "[MARITAL_STATUS]",
    "EXACT_ADDRESS": "[ADDRESS]",
    "NATIONAL_ID": "[NATIONAL_ID]",
    "PASSPORT": "[NATIONAL_ID]",
    "PERSONAL_URL": "[PROFILE_URL]",
    "SOCIAL_HANDLE": "[PROFILE_URL]",
    "SCHOOL": "[SCHOOL]",
    "EDUCATION_PERIOD": "[EDUCATION_PERIOD]",
    "CLIENT": "[CLIENT]",
    "PROJECT_CODENAME": "[CODENAME]",
    "PROJECT": "[PROJECT]",
    "ORGANIZATION": "[ORGANIZATION]",
    "PUBLICATION": "[PUBLICATION]",
    "AWARD": "[AWARD]",
    "LOCATION": "[ADDRESS]",
}


def is_vietnam_phone(value: str) -> bool:
    """Identify if a phone string corresponds to a Vietnamese phone number (+84 / 0x)."""
    import re

    if re.search(r"(?:\+?\s*8\s*4|\(\s*\+?\s*8\s*4\s*\))", value):
        return True
    digits = re.sub(r"\D", "", value)
    if digits.startswith("0") and ((len(digits) == 10 and digits[1] in "35789") or (len(digits) == 11 and digits[1] == "2")):
        return True
    if digits.startswith("84") and len(digits) in (11, 12):
        return True
    return False


def get_placeholder(entity_type: str, raw_value: str = "") -> str:
    """Return formatted placeholder; phone numbers distinguish Vietnamese [+84_PHONE] from international [PHONE]."""
    if entity_type == "PHONE":
        if raw_value and not is_vietnam_phone(raw_value):
            return "[PHONE]"
        return "[+84_PHONE]"
    return PLACEHOLDERS.get(entity_type, f"[{entity_type}]")


def _is_standalone_city(val: str) -> bool:
    import re

    street_indicator = re.compile(
        r"\b(?:số\s*\d+|no\.?\s*\d+|đường|street|phố|st\.?|road|rd\.?|avenue|ave\.?|ngõ|ngách|hẻm|tổ\s*\d+|xóm|thôn|quận|district|phường|ward)\b",
        re.I,
    )
    if street_indicator.search(val):
        return False
    parts = [p.strip() for p in re.split(r"[,–—\-]", val) if p.strip()]
    return 1 <= len(parts) <= 2


def resolve_spans(detections: list[Detection], policy: object | None = None) -> list[Detection]:
    institution_spans = [
        d for d in detections
        if (d.entity_type == "SCHOOL" and (policy is None or getattr(policy, "redact_school", True)))
        or (d.entity_type in {"ORGANIZATION", "CLIENT", "PROJECT_CODENAME"} and (policy is None or getattr(policy, "redact_company", True)))
    ]
    filtered: list[Detection] = []
    for d in detections:
        if policy is not None and not should_redact(d, policy):
            continue
        if d.entity_type in {"EXACT_ADDRESS", "LOCATION"}:
            is_sub_institution = any(
                inst.start < d.end and d.start < inst.end and (inst.end - inst.start) >= (d.end - d.start)
                for inst in institution_spans
            )
            if is_sub_institution:
                continue
        filtered.append(d)

    ordered = sorted(
        filtered,
        key=lambda d: (-PRIORITY.get(d.entity_type, 0), -(d.end - d.start), -d.confidence, d.start),
    )
    kept: list[Detection] = []
    for candidate in ordered:
        if candidate.start >= candidate.end:
            continue
        overlaps = [item for item in kept if candidate.start < item.end and item.start < candidate.end]
        if not overlaps:
            kept.append(candidate)
    return sorted(kept, key=lambda d: d.start)


def should_redact(
    detection: Detection,
    policy: object | None = None,
    text: str | None = None,
) -> bool:
    """Determine whether a detection should be redacted based on policy settings.
    Mandatory direct PII (names, phones, emails, specific addresses, IDs, personal URLs)
    are always redacted.
    Configurable fields (school, company, city, dob, gender) depend on policy flags.
    """
    if policy is None:
        return True
    if not getattr(policy, "redact_school", True) and detection.entity_type in {"SCHOOL", "EDUCATION_PERIOD"}:
        return False
    if not getattr(policy, "redact_company", True) and detection.entity_type in {"ORGANIZATION", "CLIENT", "PROJECT_CODENAME"}:
        return False
    if not getattr(policy, "redact_dob", True) and detection.entity_type in {"DOB", "PRECISE_DATE"}:
        return False
    if not getattr(policy, "redact_gender", True) and detection.entity_type == "GENDER":
        return False
    if not getattr(policy, "redact_city", True):
        if detection.entity_type == "LOCATION" or detection.source in {"city_location", "header_layout_city"}:
            return False
        if detection.entity_type in {"EXACT_ADDRESS", "LOCATION"} and text is not None and 0 <= detection.start < detection.end <= len(text):
            val = text[detection.start:detection.end].strip()
            if _is_standalone_city(val):
                return False
    return True


def redact(
    text: str,
    detections: list[Detection],
    high_privacy: bool = True,
    policy: object | None = None,
) -> tuple[str, dict[str, int]]:
    selected = [
        item for item in resolve_spans(detections, policy=policy)
        if (item.entity_type in SENSITIVE or (high_privacy and item.entity_type in INDIRECT))
        and should_redact(item, policy, text)
    ]
    counts = Counter(item.entity_type for item in selected)
    redacted = text
    for item in reversed(selected):
        placeholder = get_placeholder(item.entity_type, text[item.start:item.end])
        redacted = redacted[:item.start] + placeholder + redacted[item.end:]
    return redacted, dict(counts)
