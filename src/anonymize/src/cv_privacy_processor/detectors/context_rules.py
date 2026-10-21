from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class ContextDetector(EntityDetector):
    """Conservative line-context rules for Vietnamese/English CV contact sections."""

    available = True
    LABELS = {
        "PERSON_NAME": r"họ\s*và\s*tên|họ\s*tên|full\s*name|name",
        "EXACT_ADDRESS": r"địa\s*chỉ|address|location|based\s+in",
        "GENDER": r"giới\s*tính|gender|sex",
    }
    FIELD_LABEL = re.compile(
        r"^(?:họ\s*(?:và\s*)?tên|full\s*name|name|"
        r"ngày\s*(?:tháng\s*)?(?:năm\s*)?sinh|năm\s*sinh|date\s*of\s*birth|birth\s*date|dob|"
        r"giới\s*tính|gender|sex|(?:số\s*)?điện\s*thoại|sđt|sdt|phone|telephone|tel|mobile|"
        r"e-?mail|thư\s*(?:điện\s*)?tử|địa\s*chỉ|address|location|nơi\s*ở|"
        r"website|portfolio|linkedin|github|gitlab)\s*[:：]?$",
        re.I,
    )
    ROLE_TAIL = re.compile(r"\s*(?:[-|–—])\s*(?:[A-Za-z ]*(?:tester|engineer|developer|designer|manager|analyst|intern|specialist))\s*$", re.I)
    NAME = re.compile(r"[A-Za-zÀ-ỹĐđ'’.-]+(?:\s+[A-Za-zÀ-ỹĐđ'’.-]+){1,5}$")
    GENDER = re.compile(r"(?:nam|nữ|male|female|other|non-binary)$", re.I)

    @staticmethod
    def _lines(text: str):
        offset = 0
        for line in text.splitlines(keepends=True):
            content = line.rstrip("\r\n")
            yield offset, content
            offset += len(line)

    @staticmethod
    def _clean_span(line: str, start: int = 0) -> tuple[int, str]:
        leading = len(line[start:]) - len(line[start:].lstrip())
        value = line[start + leading:].strip()
        return start + leading, value

    def _name_value(self, value: str) -> str | None:
        value = self.ROLE_TAIL.sub("", value).strip()
        return value if self.NAME.fullmatch(value) else None

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        lines = list(self._lines(text))
        findings: list[Detection] = []
        for index, (offset, line) in enumerate(lines):
            for entity, label in self.LABELS.items():
                matched = re.match(rf"^\s*(?:{label})(?:\s*[:\-])?(?:\s+|$)", line, re.I)
                if not matched:
                    continue
                relative_offset, value = self._clean_span(line, matched.end())
                value_offset = offset + relative_offset
                if not value and index + 1 < len(lines) and lines[index + 1][1].strip():
                    next_offset, next_line = lines[index + 1]
                    relative_offset, value = self._clean_span(next_line)
                    # In multi-column PDFs the next extracted line can be a
                    # different column's label, not this label's value.
                    if self.FIELD_LABEL.fullmatch(value):
                        continue
                    value_offset = next_offset + relative_offset
                if not value:
                    continue
                if entity == "PERSON_NAME":
                    extracted = self._name_value(value)
                    if extracted is None:
                        continue
                    end = value_offset + len(extracted)
                elif entity == "GENDER":
                    if not self.GENDER.fullmatch(value):
                        continue
                    end = value_offset + len(value)
                else:
                    if re.match(r"^(?:email|phone|mobile|sđt|điện thoại|ngày sinh|dob)\b", value, re.I):
                        continue
                    end = value_offset + len(value)
                findings.append(Detection(start=value_offset, end=end, entity_type=entity, confidence=0.88, source="context"))
        return findings
