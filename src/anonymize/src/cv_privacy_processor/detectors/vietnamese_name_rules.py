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
        "Trịnh", "Lương", "Vương", "Phùng", "Doãn", "Tôn", "Triệu", "Phí",
        "Nông", "Đồng", "Diệp", "Thạch",
        # Common OCR diacritic distortions
        "Lé", "Lè", "Trán", "Tràn", "Nguyên", "Nguyén", "Dỗ", "Dặng", "Phàm", "Phám",
    )
    SURNAMES_UNACCENTED = (
        "Nguyen", "Tran", "Le", "Pham", "Hoang", "Huynh", "Phan", "Vu", "Vo",
        "Dang", "Bui", "Ngo", "Duong", "Ly", "Truong", "Dinh", "Luu", "Cao",
        "Mai", "Doan", "Chau", "Lam", "Ta", "Chu", "Kieu", "Quach", "Thai",
        "Tang", "Nghiem", "Mac", "Trinh", "Luong", "Vuong", "Phung", "Doan",
        "Ton", "Trieu", "Phi", "Nong", "Dong", "Diep", "Thach",
    )
    # Short ambiguous unaccented surnames (e.g. Do, To, Ha, La, Ta) require standard Vietnamese middle syllables
    SURNAMES_SHORT_UNACCENTED = ("Do", "To", "Ha", "La", "Ta")
    COMMON_MIDDLE = (
        "Van", "Thi", "Thanh", "Ngoc", "Duc", "Minh", "Huu", "Dinh", "Quoc",
        "Hoang", "Xuan", "Anh", "Duy", "Trong", "Cong", "Hai", "Kim", "Viet",
        "Tuan", "Quang", "Bao", "Phuc", "Tien", "Huy", "Khoa", "Tam", "Trang",
        "Hong", "Thu", "Gia", "The", "Khanh", "Nhat", "Dang", "Tri", "Vinh",
        "Văn", "Thị", "Thành", "Ngọc", "Đức", "Hữu", "Đình", "Quốc", "Hoàng",
        "Xuân", "Ánh", "Trọng", "Công", "Hải", "Việt", "Tuấn", "Bảo", "Phúc",
        "Tiến", "Khôi", "Hồng", "Thu", "Gia", "Thế", "Khánh", "Nhật", "Đăng",
        "Trí", "Vĩnh",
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
        r"(?:đường|phố|quận|phường|thành\s*phố|tp\.?|tỉnh|huyện|xã|st\.?|street|ward|district|city)\s*$", re.I
    )
    LOCATION_AFTER = re.compile(
        r"^[ \t]*(?:,|-)?[ \t]*(?:đường|phố|quận|phường|thành\s*phố|tp\.?|tỉnh|huyện|xã|st\.?|street|ward|district|city)\b", re.I
    )
    TRAILING_NON_NAME = re.compile(
        r"^(?:"
        r"tester|engineer|developer|designer|manager|analyst|intern|architect|specialist|consultant|programmer|"
        r"qa|qc|quality|control|"
        r"junior|senior|middle|fresher|lead|principal|trainee|"
        r"manual|automation|automated|software|hardware|frontend|backend|fullstack|mobile|devops|embedded|cloud|iot|ai|ml|ui|ux|"
        r"objective|profile|summary|overview|experience|education|skills|projects|project|certifications?|awards?|activities|interests?|"
        r"gender|female|male|dob|birth|date|phone|email|address|website|portfolio|career|target|"
        r"st\.?|street|ward|district|city|đường|phố|quận|phường|tỉnh|huyện|"
        r"kỹ\s*sư|lập\s*trình|chuyên\s*viên|trưởng\s*nhóm|quản\s*lý|thực\s*tập|"
        r"mục\s*tiêu|kinh\s*nghiệm|học\s*vấn|kỹ\s*năng|dự\s*án|chứng\s*chỉ|giải\s*thưởng|liên\s*hệ"
        r")$",
        re.I,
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
            raw_value = match.group(0)
            tokens = list(re.finditer(r"\S+", raw_value))
            cut_idx = len(tokens)
            for i in range(1, len(tokens)):
                tok_str = tokens[i].group(0).strip(":/,-.")
                rest_phrase = " ".join(t.group(0) for t in tokens[i:])
                if (
                    self.TRAILING_NON_NAME.match(tok_str)
                    or HeaderContactDetector.ROLE.search(tok_str)
                    or HeaderContactDetector.ROLE.match(rest_phrase)
                    or HeaderContactDetector.SECTION_HEADING.match(tok_str)
                    or HeaderContactDetector.is_contact_field_label(tok_str)
                    or HeaderContactDetector.PROJECT_METADATA_LABEL.match(tok_str)
                ):
                    cut_idx = i
                    break

            if cut_idx < 2:
                continue

            last_token = tokens[cut_idx - 1]
            end_pos = match.start() + last_token.end()
            value = text[match.start():end_pos]

            # If the name is followed by a newline and 1-2 capitalized name words
            # (e.g. "TRAN HUONG\nQUYNH"), extend only if the current line has <= 2 tokens (short partial name)
            # and the next line does not start with another surname.
            if cut_idx == len(tokens) and len(tokens) <= 2:
                rest = text[end_pos:]
                continuation = re.match(r"^[ \t]*\r?\n[ \t]*([^\r\n]+)", rest)
                if continuation:
                    next_line = continuation.group(1).strip()
                    first_next_word = next_line.split()[0] if next_line.split() else ""
                    is_new_name_start = (
                        first_next_word.capitalize() in self.SURNAMES_ACCENTED
                        or first_next_word.capitalize() in self.SURNAMES_UNACCENTED
                    )
                    if (
                        not is_new_name_start
                        and not HeaderContactDetector.ROLE.search(next_line)
                        and not HeaderContactDetector.SECTION_HEADING.fullmatch(next_line)
                        and not HeaderContactDetector.is_contact_field_label(next_line)
                    ):
                        words = next_line.split()
                        if 1 <= len(words) <= 2 and (len(tokens) + len(words) <= 4) and all(w.isupper() or w.istitle() for w in words):
                            end_pos += continuation.end(1)
                            value = text[match.start():end_pos]

            if not all(token[0].isupper() for token in value.split()):
                continue
            before = text[max(0, match.start() - 32):match.start()]
            after = text[end_pos:end_pos + 32]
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
                    end=end_pos,
                    entity_type="PERSON_NAME",
                    confidence=0.82,
                    source="vietnamese_name_pattern",
                )
            )
        return findings
