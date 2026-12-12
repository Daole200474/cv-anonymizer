"""Shared safe de-identified labels for CV awards and scientific publications."""

from __future__ import annotations

import unicodedata
from typing import Any

SAFE_AWARD_LABEL = "Có giải thưởng"
SAFE_AWARD_ACADEMIC = "Có giải thưởng học thuật"
SAFE_AWARD_PROFESSIONAL = "Có giải thưởng chuyên môn"
SAFE_AWARD_PROGRAMMING = "Có giải thưởng trong cuộc thi lập trình"
SAFE_AWARD_RESEARCH = "Có giải thưởng nghiên cứu khoa học"
SAFE_AWARD_SCHOLARSHIP = "Có học bổng"
SAFE_PUBLICATION_PUBLISHED = "Có công bố khoa học"
SAFE_PUBLICATION_UNDER_REVIEW = "Có bản thảo đang xét duyệt"
SAFE_PUBLICATION_RESEARCH = "Có nghiên cứu khoa học"

# Fixed descriptions retain professional context without copying a searchable title.
SAFE_RESEARCH_TOPICS = (
    "xử lý CV và tuyển dụng",
    "xử lý tài liệu và OCR",
    "bảo vệ dữ liệu",
    "mô hình học máy",
    "phân tích dữ liệu",
    "kiểm thử phần mềm",
    "phát triển phần mềm",
    "an toàn thông tin",
    "cơ sở dữ liệu",
    "mạng và hệ thống",
    "AI và dữ liệu",
    "kỹ thuật phần mềm",
)

SAFE_AWARD_LABELS: tuple[str, ...] = (
    SAFE_AWARD_LABEL, SAFE_AWARD_ACADEMIC, SAFE_AWARD_PROFESSIONAL,
    SAFE_AWARD_PROGRAMMING, SAFE_AWARD_RESEARCH, SAFE_AWARD_SCHOLARSHIP,
)
_PUBLICATION_BASE_LABELS = (
    SAFE_PUBLICATION_PUBLISHED,
    SAFE_PUBLICATION_UNDER_REVIEW,
    SAFE_PUBLICATION_RESEARCH,
)
SAFE_PUBLICATION_LABELS: tuple[str, ...] = _PUBLICATION_BASE_LABELS + tuple(
    f"{label} về {topic}" for label in _PUBLICATION_BASE_LABELS for topic in SAFE_RESEARCH_TOPICS
)
SAFE_ACHIEVEMENT_LABELS_BY_GROUP: dict[str, tuple[str, ...]] = {
    "awards": SAFE_AWARD_LABELS,
    "publications": SAFE_PUBLICATION_LABELS,
}
ALL_SAFE_ACHIEVEMENT_LABELS: frozenset[str] = frozenset(
    SAFE_AWARD_LABELS + SAFE_PUBLICATION_LABELS
)

_CANONICAL_BY_GROUP: dict[str, dict[str, str]] = {
    group: {
        unicodedata.normalize("NFC", label).casefold(): label
        for label in labels
    }
    for group, labels in SAFE_ACHIEVEMENT_LABELS_BY_GROUP.items()
}


def normalize_safe_achievement_label(group: str, value: Any) -> str | None:
    """Return the canonical safe label if ``value`` exactly matches an allowed label for ``group``."""
    lookup = _CANONICAL_BY_GROUP.get(group)
    if not lookup or value is None:
        return None
    cleaned = " ".join(unicodedata.normalize("NFC", str(value)).split()).strip()
    if not cleaned:
        return None
    return lookup.get(cleaned.casefold())


def is_safe_achievement_label(value: Any) -> bool:
    """Return True if ``value`` matches any canonical safe award or publication label."""
    if value is None:
        return False
    cleaned = " ".join(unicodedata.normalize("NFC", str(value)).split()).strip().casefold()
    return any(cleaned in lookup for lookup in _CANONICAL_BY_GROUP.values())


def group_for_safe_achievement_label(value: Any) -> tuple[str, str] | None:
    """Return ``(group, canonical_label)`` if ``value`` is a canonical safe achievement label."""
    for group in ("awards", "publications"):
        canonical = normalize_safe_achievement_label(group, value)
        if canonical is not None:
            return group, canonical
    return None
