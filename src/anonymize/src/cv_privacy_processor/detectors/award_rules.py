from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class AwardDetector(EntityDetector):
    """Detect unique awards, superlative honors, and specific competition names in CVs.

    Redacts identifying competition titles, universities, and unique honours (e.g.
    Valedictorian, Sinh viên tiêu biểu cấp tỉnh) while preserving generic achievement levels
    (e.g. First Prize, Top 3, Giải Nhất).
    """

    available = True

    HEADING = re.compile(
        r"^(?:awards?|honors?|achievements?|honors?\s*(?:&|and)\s*awards?|"
        r"giải\s+thưởng|thành\s+tích|khen\s+thưởng|danh\s+hiệu)(?:\s*[:：\-–—].*)?$",
        re.I,
    )
    SECTION_BOUNDARY = re.compile(
        r"^(?:objective|summary|profile|education|experience|work\s+experience|skills?|projects?|"
        r"certifications?|activities|publications?|references?|interests?|"
        r"mục\s*tiêu|học\s*vấn|kinh\s*nghiệm|kỹ\s*năng|dự\s*án|chứng\s*chỉ|sở\s*thích)"
        r"(?:\s*[:：\-–—].*)?$",
        re.I,
    )
    SECTION_EXIT = re.compile(
        r"(?i)^(?:"
        r"main\s*responsibilities|responsibilities|nhiệm\s*vụ|trách\s*nhiệm|"
        r"project\s*description|mô\s*tả\s*dự\s*án|project(?:\s*name)?|dự\s*án|"
        r"team\s*size|quy\s*mô\s*nhóm|client|customer|khách\s*hàng|"
        r"company|employer|công\s*ty"
        r")(?:[:：\s]|$)"
    )
    WORK_TASK_TERMS = re.compile(
        r"(?i)\b(?:"
        r"test|tester|testing|testcase|bug|jira|postman|swagger|sql|database|api|deploy|deployment|"
        r"client|customer|stakeholder|responsibilit|responsibilities|develop|developer|engineer|"
        r"system|framework|team\s*size|crm|odc|requirement|requirements"
        r")\b"
    )
    AWARD_KEYWORD = re.compile(
        r"(?i)\b(?:"
        r"award|honor|prize|giải|khen|thưởng|thành\s*tích|danh\s*hiệu|học\s*bổng|scholarship|"
        r"champion|winner|runner-up|valedictorian|thủ\s*khoa|tiêu\s*biểu|xuất\s*sắc|"
        r"best\s*performance|employee\s*of|star\s*of|medal|huy\s*chương|bằng\s*khen|giấy\s*khen"
        r")\b"
    )
    AWARD_LABEL = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>award|honor|achievement|giải\s*thưởng|thành\s*tích|khen\s*thưởng|danh\s*hiệu)
        [ \t]*[:：][ \t]*
        (?P<value>[^\n\r|•·]+)
        """
    )
    UNIQUE_HONOR = re.compile(
        r"(?i)\b(?:thủ\s*khoa|valedictorian|salutatorian|sinh\s*viên\s*tiêu\s*biểu|gương\s*mặt\s*trẻ\s*tiêu\s*biểu|exemplary\s*student)"
        r"(?:[ \t]+(?:đầu\s*ra|đầu\s*vào|cấp\s*tỉnh|cấp\s*trường|toàn\s*quốc))?"
        r"(?:[ \t]+(?:ngành[ \t]+[A-Za-zÀ-ỹĐđ]+|[A-Za-zÀ-ỹĐđ0-9&'’.-]+)){0,6}\b"
    )
    GENERIC_PRIZE = re.compile(
        r"(?i)\b(?:giải[ \t]+(?:nhất|nhì|ba|khuyến[ \t]*khích)|"
        r"first[ \t]+prize|second[ \t]+prize|third[ \t]+prize|consolation[ \t]+prize|"
        r"champion|winner|runner-up|top[ \t]+\d+|quán[ \t]*quân|á[ \t]*quân)\b"
    )
    ITEM_BULLET = re.compile(r"^\s*(?:[-*•·]|\[?\d+[\]\).])[ \t]+")

    @staticmethod
    def _lines(text: str) -> list[tuple[int, str]]:
        offset = 0
        result = []
        for raw in text.splitlines(keepends=True):
            line = raw.rstrip("\r\n")
            result.append((offset, line))
            offset += len(raw)
        return result

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        lines = self._lines(text)
        findings: list[Detection] = []
        seen: set[tuple[int, int]] = set()

        def add_hit(start: int, end: int, confidence: float, source: str):
            span = (start, end)
            if start < end and span not in seen:
                seen.add(span)
                findings.append(Detection(start=start, end=end, entity_type="AWARD", confidence=confidence, source=source))

        # 1. Unique honors anywhere in text (e.g. Thủ khoa, Sinh viên tiêu biểu)
        for match in self.UNIQUE_HONOR.finditer(text):
            val = match.group().strip().rstrip(",;.- ")
            if len(val) >= 4:
                add_hit(match.start(), match.start() + len(val), 0.92, "unique_honor")

        # 2. Explicit Award labels anywhere in text
        for match in self.AWARD_LABEL.finditer(text):
            raw_val = match.group("value")
            val = raw_val.strip().rstrip(",;.- ")
            if len(val) >= 3:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), 0.90, "award_label")

        # 3. Awards Section scanning
        in_section = False
        item_count = 0
        for offset, line in lines:
            trimmed = line.strip()
            if not trimmed:
                continue

            if self.HEADING.fullmatch(trimmed):
                in_section = True
                item_count = 0
                continue
            elif in_section:
                if self.SECTION_BOUNDARY.fullmatch(trimmed) or self.SECTION_EXIT.match(trimmed):
                    in_section = False
                    continue

            if not in_section:
                continue

            # If line clearly describes work responsibilities or technical tasks, exit awards section immediately
            if self.WORK_TASK_TERMS.search(trimmed):
                in_section = False
                continue

            # Check if line has a generic prize level
            prize_match = self.GENERIC_PRIZE.search(line)
            if prize_match:
                # Keep generic prize, redact the specific competition/sponsor after it
                rest = line[prize_match.end():]
                clean_rest = rest.lstrip(" :-–—|,")
                if len(clean_rest.strip()) >= 3:
                    rest_lead = len(rest) - len(clean_rest)
                    val_start = offset + prize_match.end() + rest_lead
                    val_end = val_start + len(clean_rest.rstrip())
                    add_hit(val_start, val_end, 0.88, "award_competition")
                    item_count += 1
            elif self.ITEM_BULLET.match(line):
                # Only redact bullet items that actually contain award keywords and are not work tasks
                clean_line = trimmed.lstrip("-*•·0123456789.[]() ")
                if len(clean_line) >= 4 and self.AWARD_KEYWORD.search(clean_line) and not self.WORK_TASK_TERMS.search(clean_line):
                    bullet_lead = len(line) - len(line.lstrip()) + (len(trimmed) - len(trimmed.lstrip("-*•·0123456789.[]() ")))
                    val_start = offset + bullet_lead
                    val_end = val_start + len(clean_line)
                    add_hit(val_start, val_end, 0.82, "award_item")
                    item_count += 1

            if item_count >= 8:
                in_section = False

        return findings
