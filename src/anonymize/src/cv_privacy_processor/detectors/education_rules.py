from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class EducationDetector(EntityDetector):
    """Detect indirect education identifiers only in explicit education context."""

    available = True
    HEADING = re.compile(r"\b(education|academic\s+background|qualifications|học\s*vấn|trình\s*độ\s*học\s*vấn|bằng\s*cấp)\b", re.I)
    SCHOOL = re.compile(
        r"(?i)(?:\b(?:university|college|institute|academy)\s+of\s+[A-Za-zÀ-ỹĐđ .&'’-]+\b|"
        r"\b[A-Za-zÀ-ỹĐđ .&'’-]+\s+(?:university|college|institute|academy)\b|"
        r"\b(?:trường\s+)?(?:đại\s*học|cao\s*đẳng)\s+[A-Za-zÀ-ỹĐđ .&'’-]+\b)"
    )
    PERIOD = re.compile(r"\b(?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:19|20)\d{2}\b", re.I)
    GRADUATION = re.compile(r"(?i)(?:graduation(?:\s*year)?|year\s*of\s*graduation|năm\s*tốt\s*nghiệp|niên\s*khóa)\s*[:\-]?\s*((?:19|20)\d{2})")
    DEGREE = re.compile(r"\b(bachelor|master|phd|cử\s*nhân|thạc\s*sĩ|kỹ\s*sư)\b", re.I)

    @staticmethod
    def _lines(text: str):
        offset = 0
        for raw in text.splitlines(keepends=True):
            line = raw.rstrip("\r\n")
            yield offset, line
            offset += len(raw)

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        lines = list(self._lines(text))
        findings: list[Detection] = []
        education_until = -1
        school_lines: set[int] = set()
        for index, (offset, line) in enumerate(lines):
            if self.HEADING.search(line):
                education_until = index + 8
            for match in self.SCHOOL.finditer(line):
                # A school-name pattern is enough context itself; preserve degrees around it.
                findings.append(Detection(start=offset + match.start(), end=offset + match.end(), entity_type="SCHOOL", confidence=0.78, source="education_context"))
                school_lines.add(index)
            in_education = index <= education_until or index in school_lines or (index > 0 and index - 1 in school_lines) or self.DEGREE.search(line) is not None
            if not in_education:
                continue
            for match in self.PERIOD.finditer(line):
                findings.append(Detection(start=offset + match.start(), end=offset + match.end(), entity_type="EDUCATION_PERIOD", confidence=0.80, source="education_context"))
            for match in self.GRADUATION.finditer(line):
                findings.append(Detection(start=offset + match.start(1), end=offset + match.end(1), entity_type="EDUCATION_PERIOD", confidence=0.85, source="education_context"))
        return findings
