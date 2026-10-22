from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class ContextDetector(EntityDetector):
    """Conservative line-context rules for Vietnamese/English CV contact sections."""

    available = True
    LABELS = {
        "PERSON_NAME": r"họ\s*và\s*tên|họ\s*tên|full\s*name|name",
        "EXACT_ADDRESS": (
            r"địa\s*chỉ|address|location|based\s+in|"
            r"quê\s*quán|nguyên\s*quán|hometown|nơi\s*sinh|place\s*of\s*birth|"
            r"tạm\s*trú|thường\s*trú|chỗ\s*ở\s*hiện\s*(?:nay|tại)|nơi\s*ở"
        ),
        "GENDER": r"giới\s*tính|gender|sex",
        "MARITAL_STATUS": r"tình\s*trạng\s*hôn\s*nhân|hôn\s*nhân|marital\s*status",
    }
    FIELD_LABEL = re.compile(
        r"^(?:họ\s*(?:và\s*)?tên|full\s*name|name|"
        r"ngày\s*(?:tháng\s*)?(?:năm\s*)?sinh|năm\s*sinh|date\s*of\s*birth|birth\s*date|dob|"
        r"giới\s*tính|gender|sex|(?:số\s*)?điện\s*thoại|sđt|sdt|phone|telephone|tel|mobile|"
        r"e-?mail|thư\s*(?:điện\s*)?tử|địa\s*chỉ|address|location|nơi\s*ở|"
        r"quê\s*quán|nguyên\s*quán|hometown|nơi\s*sinh|place\s*of\s*birth|"
        r"tình\s*trạng\s*hôn\s*nhân|hôn\s*nhân|marital\s*status|"
        r"website|portfolio|linkedin|github|gitlab|facebook|fb|instagram|tiktok|telegram|zalo|"
        r"twitter|x|behance|dribbble|medium|skype)\s*[:：]?$",
        re.I,
    )
    ROLE_TAIL = re.compile(r"\s*(?:[-|–—])\s*(?:[A-Za-z ]*(?:tester|engineer|developer|designer|manager|analyst|intern|specialist))\s*$", re.I)
    NAME = re.compile(r"[A-Za-zÀ-ỹĐđ'’.-]+(?:\s+[A-Za-zÀ-ỹĐđ'’.-]+){1,5}$")
    GENDER = re.compile(r"(?:nam|nữ|male|female|other|non-binary)$", re.I)
    MARITAL_STATUS_VALUE = re.compile(r"(?:độc\s*thân|đã\s*kết\s*hôn|kết\s*hôn|ly\s*hôn|single|married|divorced)$", re.I)

    SOCIAL_LABEL_PATTERN = (
        r"github|gitlab|linkedin|facebook|fb|instagram|tiktok|telegram|zalo|"
        r"twitter|behance|dribbble|medium|skype"
    )
    SOCIAL_EXCLUDE_TERMS = {
        "actions",
        "workflows",
        "desktop",
        "pages",
        "repository",
        "repositories",
        "repo",
        "tool",
        "tools",
        "project",
        "projects",
        "api",
        "cli",
        "sdk",
        "skills",
        "experience",
        "advanced",
        "intermediate",
        "basic",
        "proficient",
        "beginner",
        "member",
        "user",
        "developer",
        "tester",
        "engineer",
    }
    HANDLE_PATTERN = re.compile(
        r"^@?(?:(?:in|profile|u|user|id|live:)/)?[A-Za-z0-9][A-Za-z0-9_.-]{1,60}/?$",
        re.I,
    )
    SOCIAL_FIELD = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>{SOCIAL_LABEL_PATTERN})
        \s*[:：]\s*
        (?P<value>
            (?!https?://|www\.|[A-Za-z0-9-]+\.[A-Za-z]{{2,}}/)
            @?(?:(?:in|profile|u|user|id|live:)/)?
            [A-Za-z0-9][A-Za-z0-9_.-]{{1,60}}
            /?
        )
        (?=$|[\s|•·,;:])
        """
    )
    SOCIAL_HYPHEN = re.compile(
        rf"""(?ix)
        ^\s*
        (?P<label>{SOCIAL_LABEL_PATTERN})
        \s*[-–—]\s*
        (?P<value>
            (?!https?://|www\.|[A-Za-z0-9-]+\.[A-Za-z]{{2,}}/)
            @?(?:(?:in|profile|u|user|id|live:)/)?
            [A-Za-z0-9][A-Za-z0-9_.-]{{1,60}}
            /?
        )
        (?=$|[\s|•·,;:])
        """
    )
    SOCIAL_AT = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>{SOCIAL_LABEL_PATTERN}|x)
        \s+
        (?P<value>@[A-Za-z0-9][A-Za-z0-9_.-]{{1,60}})
        (?=$|[\s|•·,;:])
        """
    )
    TWO_LINE_SOCIAL_LABEL = re.compile(
        rf"^\s*(?:{SOCIAL_LABEL_PATTERN})\s*[:：]?$",
        re.I,
    )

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
                elif entity == "MARITAL_STATUS":
                    if not self.MARITAL_STATUS_VALUE.fullmatch(value):
                        continue
                    end = value_offset + len(value)
                else:
                    if re.match(r"^(?:email|phone|mobile|sđt|điện thoại|ngày sinh|dob)\b", value, re.I):
                        continue
                    end = value_offset + len(value)
                findings.append(Detection(start=value_offset, end=end, entity_type=entity, confidence=0.88, source="context"))
        findings.extend(self._detect_social_handles(text, lines))
        return findings

    def _detect_social_handles(self, text: str, lines: list[tuple[int, str]]) -> list[Detection]:
        findings: list[Detection] = []
        seen_spans: set[tuple[int, int]] = set()

        def add_finding(start: int, end: int, val: str):
            clean = val.casefold().rstrip("/")
            if clean in self.SOCIAL_EXCLUDE_TERMS or val.isdigit():
                return
            span = (start, end)
            if span not in seen_spans:
                seen_spans.add(span)
                findings.append(
                    Detection(
                        start=start,
                        end=end,
                        entity_type="SOCIAL_HANDLE",
                        confidence=0.88,
                        source="context_social",
                    )
                )

        # 1. Inline pattern with colon, e.g. "GitHub: dao-le", "LinkedIn: in/dao-le"
        for match in self.SOCIAL_FIELD.finditer(text):
            add_finding(match.start("value"), match.end("value"), match.group("value"))

        # 2. Line-start pattern with hyphen, e.g. "GitHub - dao-le"
        for offset, line in lines:
            match = self.SOCIAL_HYPHEN.match(line)
            if match:
                val = match.group("value")
                val_start = offset + match.start("value")
                add_finding(val_start, val_start + len(val), val)

        # 3. Handle with @ symbol, e.g. "Twitter @daole", "Telegram @daole", "X @daole"
        for match in self.SOCIAL_AT.finditer(text):
            add_finding(match.start("value"), match.end("value"), match.group("value"))

        # 4. Two-line layout: Label on line index, handle on line index + 1
        for index in range(len(lines) - 1):
            _offset, line = lines[index]
            if not self.TWO_LINE_SOCIAL_LABEL.fullmatch(line.strip()):
                continue
            next_offset, next_line = lines[index + 1]
            relative_offset, next_val = self._clean_span(next_line)
            if not next_val or self.FIELD_LABEL.fullmatch(next_val):
                continue
            first_token = re.split(r"[\s|•·,;]", next_val)[0]
            if (
                self.HANDLE_PATTERN.fullmatch(first_token)
                and not re.match(r"^(?:https?://|www\.|[A-Za-z0-9-]+\.[A-Za-z]{2,}/)", first_token, re.I)
            ):
                token_start = next_offset + relative_offset
                add_finding(token_start, token_start + len(first_token), first_token)

        return findings
