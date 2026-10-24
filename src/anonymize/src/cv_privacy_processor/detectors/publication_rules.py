from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class PublicationDetector(EntityDetector):
    """Detect scientific publications, paper titles, patents, and DOIs in CVs.

    Redacts identifying publication titles and DOIs while preserving candidate role
    (e.g., First Author, Co-author) and generic publication venue types.
    """

    available = True

    HEADING = re.compile(
        r"^(?:publications?|scientific\s+publications?|research\s+papers?|research\s+projects?|"
        r"nghiên\s+cứu\s+khoa\s+học|bài\s+báo\s+khoa\s+học|công\s+trình\s+nghiên\s+cứu|"
        r"patents?|bằng\s+sáng\s+chế|ấn\s+phẩm\s+khoa\s+học)(?:\s*[:：\-–—].*)?$",
        re.I,
    )
    SECTION_BOUNDARY = re.compile(
        r"^(?:objective|summary|profile|education|experience|work\s+experience|skills?|projects?|"
        r"certifications?|activities|awards?|references?|interests?|"
        r"mục\s*tiêu|học\s*vấn|kinh\s*nghiệm|kỹ\s*năng|dự\s*án|chứng\s*chỉ|giải\s*thưởng|sở\s*thích)"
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
    PUB_LABEL = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>paper|publication|patent|article|bài\s*báo(?:\s+khoa\s+học)?|công\s*trình|bằng\s*sáng\s*chế)
        [ \t]*[:：][ \t]*
        (?P<value>[^\n\r|•·]+)
        """
    )
    DOI_PATTERN = re.compile(
        r"(?i)\b(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*)(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)"
    )
    PATENT_NO = re.compile(
        r"(?i)\b(?:patent\s*(?:no\.?|number|id)|số\s*bằng\s*sáng\s*chế)\s*[:：]?\s*([A-Za-z0-9\-_/]+)"
    )
    QUOTED_TITLE = re.compile(
        r'["“«]([^"”»\r\n]{5,150})["”»]'
    )
    ITEM_BULLET = re.compile(r"^\s*(?:[-*•·]|\[?\d+[\]\).])[ \t]+")
    ROLE_KEYWORD = re.compile(
        r"(?i)\b(?:role|vai\s*trò|author|tác\s*giả|first\s*author|co-author|tác\s*giả\s*chính|đồng\s*tác\s*giả)\b"
    )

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
                findings.append(Detection(start=start, end=end, entity_type="PUBLICATION", confidence=confidence, source=source))

        # 1. Direct DOI anywhere in text
        for match in self.DOI_PATTERN.finditer(text):
            add_hit(match.start(), match.end(), 0.95, "publication_doi")

        # 2. Direct Patent numbers anywhere in text
        for match in self.PATENT_NO.finditer(text):
            add_hit(match.start(1), match.end(1), 0.92, "patent_number")

        # 3. Explicit Publication/Patent labels anywhere in text
        for match in self.PUB_LABEL.finditer(text):
            raw_val = match.group("value")
            val = raw_val.strip().rstrip(",;.- ")
            if len(val) >= 4:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), 0.92, "publication_label")

        # 4. Publications Section scanning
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

            # If line clearly describes work responsibilities or technical tasks, exit publication section immediately
            if self.WORK_TASK_TERMS.search(trimmed):
                in_section = False
                continue

            # Within publication section: check for quoted titles
            quoted_matched = False
            for match in self.QUOTED_TITLE.finditer(line):
                add_hit(offset + match.start(1), offset + match.end(1), 0.90, "publication_quoted_title")
                quoted_matched = True
                item_count += 1

            # If not quoted, only consider bulleted item lines that are not pure role lines or work tasks
            if not quoted_matched and self.ITEM_BULLET.match(line) and not self.ROLE_KEYWORD.search(line) and not self.WORK_TASK_TERMS.search(line):
                clean_line = trimmed.lstrip("-*•·0123456789.[]() ")
                if len(clean_line) >= 5:
                    bullet_lead = len(line) - len(line.lstrip()) + (len(trimmed) - len(trimmed.lstrip("-*•·0123456789.[]() ")))
                    val_start = offset + bullet_lead
                    val_end = val_start + len(clean_line)
                    add_hit(val_start, val_end, 0.85, "publication_item")
                    item_count += 1

            if item_count >= 8:
                in_section = False

        return findings
