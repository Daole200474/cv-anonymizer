from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class ReferenceDetector(EntityDetector):
    """Redact the named people listed in a CV references section."""

    available = True
    HEADING = re.compile(
        r"^(?:references?|referees?|reference\s+persons?|professional\s+references?|"
        r"người\s+tham\s+chiếu|người\s+giới\s+thiệu|thông\s+tin\s+tham\s+khảo)$",
        re.I,
    )
    SECTION_BOUNDARY = re.compile(
        r"^(?:objective|summary|profile|education|experience|work\s+experience|skills?|projects?|"
        r"certifications?|activities|awards?|học\s+vấn|kinh\s+nghiệm|kỹ\s+năng|dự\s+án|chứng\s+chỉ)$",
        re.I,
    )
    HONORIFIC = re.compile(r"^(?:(?:mr|mrs|ms|dr|prof)\.?\s+)", re.I)
    NAME_TOKEN = re.compile(r"^[A-Za-zÀ-ỹĐđ'’-]+$")
    ROLE_WORD = re.compile(
        r"\b(?:test(?:er)?|leader|manager|engineer|developer|director|supervisor|"
        r"consultant|specialist|hr|recruiter|trưởng|giám\s*đốc|quản\s*lý)\b",
        re.I,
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

    @classmethod
    def _name_span(cls, offset: int, line: str) -> tuple[int, int] | None:
        leading = len(line) - len(line.lstrip())
        value = line.strip()
        candidate = cls.HONORIFIC.sub("", value)
        if cls.ROLE_WORD.search(candidate):
            return None
        words = candidate.split()
        if not 2 <= len(words) <= 5:
            return None
        if not all(cls.NAME_TOKEN.fullmatch(word) and word[0].isupper() for word in words):
            return None
        return offset + leading, offset + leading + len(value)

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        lines = self._lines(text)
        findings: list[Detection] = []
        for heading_index, (_heading_offset, heading_line) in enumerate(lines):
            if not self.HEADING.fullmatch(heading_line.strip()):
                continue
            # References normally contain one or a few compact contact cards.
            # Limit scanning so a later career section cannot be treated as a
            # set of referee names.
            for offset, line in lines[heading_index + 1:heading_index + 13]:
                value = line.strip()
                if self.SECTION_BOUNDARY.fullmatch(value):
                    break
                span = self._name_span(offset, line)
                if span:
                    findings.append(
                        Detection(
                            start=span[0], end=span[1], entity_type="PERSON_NAME",
                            confidence=0.93, source="reference_section",
                        )
                    )
        return findings
