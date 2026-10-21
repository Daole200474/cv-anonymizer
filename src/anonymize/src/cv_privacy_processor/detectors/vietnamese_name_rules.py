from __future__ import annotations

import re

from .base import EntityDetector
from .header_rules import HeaderContactDetector
from ..models import Detection


class VietnameseNameDetector(EntityDetector):
    """A conservative fallback for Vietnamese personal names in CV text.

    This is deliberately a recall-oriented privacy rule: a plausible
    Vietnamese name is redacted even when the layout and NER layers miss it.
    Address contexts are excluded to avoid masking street names.
    """

    available = True
    SURNAMES = (
        "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ",
        "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Trương", "Đinh",
        "Lưu", "Cao", "Mai", "Tô", "Đoàn", "Châu", "Lâm", "La", "Tạ", "Hà",
        "Chu", "Kiều", "Quách", "Thái", "Tăng", "Vi", "Nghiêm", "Mạc",
    )
    _SURNAME = "|".join(f"(?:{re.escape(name)}|{re.escape(name.upper())})" for name in SURNAMES)
    _WORD = r"(?:[A-ZÀ-ỴĐ][a-zà-ỹđ]+|[A-ZÀ-ỴĐ]{2,})"
    # A name must remain on one visual line.  Newlines frequently separate the
    # candidate's name from a job title and must not be consumed as another
    # name syllable.
    PATTERN = re.compile(rf"\b(?:{_SURNAME})[ \t]+{_WORD}(?:[ \t]+{_WORD}){{0,2}}\b")
    LOCATION_BEFORE = re.compile(
        r"(?:đường|phố|quận|phường|thành\s*phố|tp\.?|tỉnh|huyện|xã)\s*$", re.I
    )
    LOCATION_AFTER = re.compile(
        r"^[ \t]*(?:,|-)?[ \t]*(?:đường|phố|quận|phường|thành\s*phố|tp\.?|tỉnh|huyện|xã)\b", re.I
    )

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        for match in self.PATTERN.finditer(text):
            value = match.group(0)
            # The character range used for Vietnamese diacritics contains both
            # upper- and lower-case code points. Verify title/all-caps initials
            # explicitly so prose such as "Lưu đệm" is not treated as a name.
            if not all(token[0].isupper() for token in value.split()):
                continue
            before = text[max(0, match.start() - 32):match.start()]
            after = text[match.end():match.end() + 32]
            if HeaderContactDetector.is_contact_field_label(value):
                continue
            if self.LOCATION_BEFORE.search(before) or self.LOCATION_AFTER.search(after):
                continue
            findings.append(
                Detection(
                    start=match.start(),
                    end=match.end(),
                    entity_type="PERSON_NAME",
                    confidence=0.82,
                    source="vietnamese_name_pattern",
                )
            )
        return findings
