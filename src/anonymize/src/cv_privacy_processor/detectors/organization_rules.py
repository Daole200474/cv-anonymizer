from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class OrganizationDetector(EntityDetector):
    """Detect company and employer names in work experience and CV headers.

    Preserves roles, job titles, dates, and technical responsibilities.
    """

    available = True

    COMPANY_LABELS = (
        r"company(?!\s+location)|employer|workplace|công\s*ty|doanh\s*nghiệp|nơi\s*làm\s*việc"
    )
    COMPANY_LINE = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>{COMPANY_LABELS})
        [ \t]*[:：][ \t]*
        (?P<value>[A-Za-zÀ-ỹĐđ0-9&'’./ -]{{2,60}})
        (?=$|[|•·\n\r])
        """
    )
    LEGAL_ENTITY = re.compile(
        r"""(?x)
        \b(?:
            (?i:(?:công[ \t]*ty[ \t]*(?:cổ[ \t]*phần|cp|tnhh(?:[ \t]*mtv)?|trách[ \t]*nhiệm[ \t]*hữu[ \t]*hạn)?|tập[ \t]*đoàn))[ \t]+
            [A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:[ \t]+[A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,5}
            |
            (?<!\bat[ \t])(?<!\bfor[ \t])
            [A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]*(?:[ \t]+[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]*){0,3}[ \t]+
            (?i:(?:corporation|corp\.?|incorporated|inc\.?|company|co\.?,?[ \t]*ltd\.?|llc|jsc|pte\.?[ \t]*ltd\.?))
        )\b
        """
    )
    AT_COMPANY = re.compile(
        r"""(?ix)
        \b(?:làm[ \t]*việc[ \t]*tại|work(?:ed|ing)?[ \t]+at)[ \t]+
        (?P<value>[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:[ \t]+[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,4})
        (?=$|[ \t,;.|•·\n\r])
        """
    )
    TWO_LINE_LABEL = re.compile(
        rf"^\s*(?:{COMPANY_LABELS})\s*[:：]$",
        re.I,
    )

    NON_COMPANY_HEADINGS = {
        "experience", "work experience", "kinh nghiệm", "kinh nghiệm làm việc",
        "education", "học vấn", "skills", "kỹ năng", "projects", "dự án",
        "summary", "objective", "certifications", "chứng chỉ",
    }

    @staticmethod
    def _clean_value(val: str) -> str:
        return val.strip().rstrip(",;.- ")

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        seen: set[tuple[int, int]] = set()

        def add_hit(start: int, end: int, confidence: float, source: str):
            span = (start, end)
            if start < end and span not in seen:
                seen.add(span)
                findings.append(Detection(start=start, end=end, entity_type="ORGANIZATION", confidence=confidence, source=source))

        # 1. Company line label (e.g. "Company: Acme Tech | Role: QA")
        for match in self.COMPANY_LINE.finditer(text):
            raw_val = match.group("value")
            val = self._clean_value(raw_val)
            if len(val) >= 2 and val.casefold() not in self.NON_COMPANY_HEADINGS:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), 0.92, "company_label")

        # 2. Legal entity patterns (e.g. "Công ty Cổ phần VNG", "Nexus Tech LLC")
        for match in self.LEGAL_ENTITY.finditer(text):
            val = self._clean_value(match.group())
            if len(val) >= 4 and val.casefold() not in self.NON_COMPANY_HEADINGS:
                add_hit(match.start(), match.start() + len(val), 0.88, "legal_entity")

        # 3. Employment phrase (e.g. "Làm việc tại FPT Software", "Worked at Acme")
        for match in self.AT_COMPANY.finditer(text):
            raw_val = match.group("value")
            val = self._clean_value(raw_val)
            if len(val) >= 2 and val.casefold() not in self.NON_COMPANY_HEADINGS:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), 0.86, "at_company")

        # 4. Two-line layout (Label on line 1, Company on line 2)
        lines: list[tuple[int, str]] = []
        offset = 0
        for raw in text.splitlines(keepends=True):
            lines.append((offset, raw.rstrip("\r\n")))
            offset += len(raw)

        for index in range(len(lines) - 1):
            _offset, line = lines[index]
            if not self.TWO_LINE_LABEL.fullmatch(line.strip()):
                continue
            next_offset, next_line = lines[index + 1]
            first_token = next_line.split("|")[0].strip()
            val = self._clean_value(first_token)
            if len(val) >= 2 and val.casefold() not in self.NON_COMPANY_HEADINGS:
                lead = len(next_line) - len(next_line.lstrip())
                val_start = next_offset + lead
                add_hit(val_start, val_start + len(val), 0.88, "company_twoline")

        return findings
