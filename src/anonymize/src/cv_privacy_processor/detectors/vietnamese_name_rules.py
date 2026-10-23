from __future__ import annotations

import re

from .base import EntityDetector
from .header_rules import HeaderContactDetector
from .organization_guard import is_vietnam_province
from ..models import Detection


class VietnameseNameDetector(EntityDetector):
    """A conservative fallback for Vietnamese personal names in CV text.

    This is deliberately a recall-oriented privacy rule: a plausible
    Vietnamese name is redacted even when the layout and NER layers miss it.
    Address contexts are excluded to avoid masking street names.
    """

    available = True
    SURNAMES_ACCENTED = (
        "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ",
        "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Trương", "Đinh",
        "Lưu", "Cao", "Mai", "Tô", "Đoàn", "Châu", "Lâm", "La", "Tạ", "Hà",
        "Chu", "Kiều", "Quách", "Thái", "Tăng", "Vi", "Nghiêm", "Mạc",
    )
    SURNAMES_UNACCENTED = (
        "Nguyen", "Tran", "Le", "Pham", "Hoang", "Huynh", "Phan", "Vu", "Vo",
        "Dang", "Bui", "Ngo", "Duong", "Ly", "Truong", "Dinh", "Luu", "Cao",
        "Mai", "Doan", "Chau", "Lam", "Ta", "Chu", "Kieu", "Quach", "Thai",
        "Tang", "Nghiem", "Mac",
    )
    # Short ambiguous unaccented surnames (e.g. Do, To, Ha, La) require standard Vietnamese middle syllables
    SURNAMES_SHORT_UNACCENTED = ("Do", "To", "Ha", "La")
    COMMON_MIDDLE = (
        "Van", "Thi", "Thanh", "Ngoc", "Duc", "Minh", "Huu", "Dinh", "Quoc",
        "Hoang", "Xuan", "Anh", "Duy", "Trong", "Cong", "Hai", "Kim", "Viet",
        "Tuan", "Quang", "Bao", "Phuc", "Tien", "Huy", "Khoa", "Tam", "Trang",
        "Văn", "Thị", "Thành", "Ngọc", "Đức", "Hữu", "Đình", "Quốc", "Hoàng",
        "Xuân", "Ánh", "Trọng", "Công", "Hải", "Việt", "Tuấn", "Bảo", "Phúc",
        "Tiến", "Khôi",
    )

    _SURNAME_MAIN = "|".join(
        f"(?:{re.escape(name)}|{re.escape(name.upper())})"
        for name in (SURNAMES_ACCENTED + SURNAMES_UNACCENTED)
    )
    _SURNAME_SHORT = "|".join(
        f"(?:{re.escape(name)}|{re.escape(name.upper())})"
        for name in SURNAMES_SHORT_UNACCENTED
    )
    _MIDDLE_PATTERN = "|".join(
        f"(?:{re.escape(name)}|{re.escape(name.upper())})"
        for name in COMMON_MIDDLE
    )
    _WORD = r"(?:[A-ZÀ-ỴĐ][a-zà-ỹđ]+|[A-ZÀ-ỴĐ]{2,})"

    # Standard names: 2-5 syllables starting with standard surname
    PATTERN_MAIN = re.compile(rf"\b(?:{_SURNAME_MAIN})[ \t]+{_WORD}(?:[ \t]+{_WORD}){{0,3}}\b")
    # Short ambiguous surnames: require a recognized Vietnamese middle name
    PATTERN_SHORT = re.compile(rf"\b(?:{_SURNAME_SHORT})[ \t]+(?:{_MIDDLE_PATTERN})[ \t]+{_WORD}(?:[ \t]+{_WORD}){{0,2}}\b")
    LOCATION_BEFORE = re.compile(
        r"(?:đường|phố|quận|phường|thành\s*phố|tp\.?|tỉnh|huyện|xã)\s*$", re.I
    )
    LOCATION_AFTER = re.compile(
        r"^[ \t]*(?:,|-)?[ \t]*(?:đường|phố|quận|phường|thành\s*phố|tp\.?|tỉnh|huyện|xã)\b", re.I
    )
    ORG_OR_SCHOOL_BEFORE = re.compile(
        r"(?:trường|đại\s*học|đh|cao\s*đẳng|cđ|học\s*viện|viện|tiểu\s*học|thcs|thpt|"
        r"công\s*ty|cong\s*ty|tập\s*đoàn|tap\s*doan|doanh\s*nghiệp|chi\s*nhánh|ngân\s*hàng|"
        r"university|college|academy|institute|school|corp(?:oration)?|inc|ltd|company|bank|"
        r"kỹ\s*thuật|ky\s*thuat)\s*$",
        re.I,
    )

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        matches = list(self.PATTERN_MAIN.finditer(text)) + list(self.PATTERN_SHORT.finditer(text))
        for match in matches:
            value = match.group(0)
            if not all(token[0].isupper() for token in value.split()):
                continue
            before = text[max(0, match.start() - 32):match.start()]
            after = text[match.end():match.end() + 32]
            if HeaderContactDetector.is_contact_field_label(value):
                continue
            if is_vietnam_province(value):
                continue
            if HeaderContactDetector.ROLE.search(value):
                continue
            if self.LOCATION_BEFORE.search(before) or self.LOCATION_AFTER.search(after):
                continue
            if self.ORG_OR_SCHOOL_BEFORE.search(before):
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
