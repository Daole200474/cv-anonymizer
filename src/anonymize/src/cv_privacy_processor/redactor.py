from __future__ import annotations

from collections import Counter
from .models import Detection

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
    "PHONE": "[PHONE]",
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


def resolve_spans(detections: list[Detection]) -> list[Detection]:
    ordered = sorted(
        detections,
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


def redact(text: str, detections: list[Detection], high_privacy: bool = True) -> tuple[str, dict[str, int]]:
    selected = [item for item in resolve_spans(detections) if item.entity_type in SENSITIVE or (high_privacy and item.entity_type in INDIRECT)]
    counts = Counter(item.entity_type for item in selected)
    redacted = text
    for item in reversed(selected):
        redacted = redacted[:item.start] + PLACEHOLDERS.get(item.entity_type, f"[{item.entity_type}]") + redacted[item.end:]
    return redacted, dict(counts)
