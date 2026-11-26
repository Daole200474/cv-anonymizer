from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class ContextDetector(EntityDetector):
    """Conservative line-context rules for Vietnamese/English CV contact sections."""

    available = True
    LABELS = {
        "PERSON_NAME": r"họ\s*(?:và\s*)?tên|ho\s*(?:va\s*)?ten|full\s*name|name",
        "EXACT_ADDRESS": (
            r"đ[ịi]a\s*ch[ỉi]|dia\s*ch[ỉi]|address|location|based\s+in|"
            r"quê\s*quán|que\s*quan|nguyên\s*quán|nguyen\s*quan|hometown|nơi\s*sinh|noi\s*sinh|place\s*of\s*birth|"
            r"tạm\s*trú|tam\s*tru|thường\s*trú|thuong\s*tru|chỗ\s*ở\s*hiện\s*(?:nay|tại)|cho\s*o\s*hien\s*(?:nay|tai)|nơi\s*ở|noi\s*o"
        ),
        "GENDER": r"giới\s*t[íi]nh|gioi\s*t[íi]nh|gender|sex",
        "MARITAL_STATUS": r"tình\s*trạng\s*hôn\s*nhân|tinh\s*trang\s*hon\s*nhan|hôn\s*nhân|hon\s*nhan|marital\s*status",
        "DOB": (
            r"ng[àa]y\s*(?:tháng\s*)?(?:năm\s*)?sinh|ngay\s*(?:thang\s*)?(?:nam\s*)?sinh|gay\s*sinh|"
            r"n[ăa]m\s*sinh|sinh\s*n[ăa]m|date\s*of\s*birth|birth\s*date|dob|yob|birth\s*year|year\s*of\s*birth"
        ),
    }
    FIELD_LABEL = re.compile(
        r"^(?:họ\s*(?:và\s*)?tên|ho\s*(?:va\s*)?ten|full\s*name|name|"
        r"ng[àa]y\s*(?:tháng\s*)?(?:năm\s*)?sinh|ngay\s*(?:thang\s*)?(?:nam\s*)?sinh|gay\s*sinh|"
        r"n[ăa]m\s*sinh|sinh\s*n[ăa]m|date\s*of\s*birth|birth\s*date|dob|yob|birth\s*year|year\s*of\s*birth|"
        r"giới\s*t[íi]nh|gioi\s*t[íi]nh|gender|sex|(?:số\s*)?điện\s*thoại|(?:so\s*)?dien\s*thoai|sđt|sdt|phone|telephone|tel|mobile|"
        r"e-?mail|thư\s*(?:điện\s*)?tử|đ[ịi]a\s*ch[ỉi]|dia\s*ch[ỉi]|address|location|nơi\s*ở|noi\s*o|"
        r"quê\s*quán|que\s*quan|nguyên\s*quán|nguyen\s*quan|hometown|nơi\s*sinh|noi\s*sinh|place\s*of\s*birth|"
        r"tình\s*trạng\s*hôn\s*nhân|tinh\s*trang\s*hon\s*nhan|hôn\s*nhân|hon\s*nhan|marital\s*status|"
        r"website|portfolio|linkedin|github|gitlab|facebook|fb|instagram|tiktok|telegram|zalo|"
        r"twitter|x|behance|dribbble|medium|skype)\s*[:：]?$",
        re.I,
    )
    ROLE_TAIL = re.compile(r"\s*(?:[-|–—])\s*(?:[A-Za-z ]*(?:tester|engineer|developer|designer|manager|analyst|intern|specialist))\s*$", re.I)
    NAME = re.compile(r"[A-Za-zÀ-ỹĐđ'’.-]+(?:\s+[A-Za-zÀ-ỹĐđ'’.-]+){1,5}$")
    GENDER = re.compile(
        r"(?:nam|nữ|male|female|other|non-binary|khác|khong\s*xac\s*dinh|không\s*xác\s*định|"
        r"khong\s*muon\s*tiet\s*lo|không\s*muốn\s*tiết\s*lộ)$",
        re.I,
    )
    GENDER_VALUE = re.compile(
        r"(?:nam|nữ|male|female|other|non-binary|khác|khong\s*xac\s*dinh|không\s*xác\s*định|"
        r"khong\s*muon\s*tiet\s*lo|không\s*muốn\s*tiết\s*lộ)(?=$|[|•·;,])",
        re.I,
    )
    MARITAL_STATUS_VALUE = re.compile(r"(?:độc\s*thân|đã\s*kết\s*hôn|kết\s*hôn|ly\s*hôn|single|married|divorced)$", re.I)

    SOCIAL_LABEL_PATTERN = (
        r"github|gitlab|linkedin|facebook|fb|instagram|tiktok|telegram|zalo|"
        r"twitter|behance|dribbble|medium|skype|docker\s*hub"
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
        "profile",
        "account",
        "link",
        "page",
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
    SELF_INTRO_NAME = re.compile(
        r"""(?x)
        \b(?:(?i:my\s+name\s+is|tôi\s+tên\s+(?:là\s+)?|tôi\s+là|mình\s+tên\s+(?:là\s+)?|mình\s+là)|I\s+am|I'm)[ \t]+
        (?P<name>[A-ZÀ-ỸĐ][a-zà-ỹđ]{1,15}(?:[ \t]+[A-ZÀ-ỸĐ][a-zà-ỹđ]{1,15}){0,3})
        (?=[ \t]*[,.;!\n\r]|[ \t]+(?:a|an|the|currently|with|working|who|passionate|seeking|graduated|là|hiện|với|một|sinh\s+viên)\b)
        """
    )
    INTRO_NON_NAMES = {
        "currently", "passionate", "eager", "confident", "looking", "seeking", "excited",
        "dedicated", "committed", "experienced", "highly", "always", "also", "well", "ready",
        "willing", "able", "proactive", "enthusiastic", "responsible", "focused", "working",
        "pursuing", "completing", "graduated", "fluent", "proficient", "skilled", "familiar",
        "junior", "senior", "fresher", "intern", "software", "frontend", "backend", "fullstack",
        "web", "mobile", "manual", "automation", "qa", "qc", "data", "devops", "cloud",
        "vietnamese", "english", "chinese", "japanese", "korean",
    }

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
                matched = re.search(rf"(?:^|(?<=[|•·\t;,]))\s*(?:[^\w\s]\s*)?(?:{label})\s*[:\-]?\s*", line, re.I)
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
                    cand = re.split(r"[|•·]", value)[0].strip()
                    extracted = self._name_value(cand)
                    if extracted is None:
                        continue
                    end = value_offset + len(extracted)
                elif entity == "GENDER":
                    gender_match = self.GENDER_VALUE.match(value)
                    if not gender_match:
                        continue
                    end = value_offset + gender_match.end()
                elif entity == "MARITAL_STATUS":
                    cand = re.split(r"[|•·;,]", value)[0].strip()
                    if not self.MARITAL_STATUS_VALUE.fullmatch(cand):
                        continue
                    end = value_offset + len(cand)
                elif entity == "DOB":
                    dm = re.search(
                        r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,5}|"
                        r"\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
                        r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s*,?\s*\d{4}|"
                        r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
                        r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?\s*,?\s*\d{4}|\b(?:19|20)\d{2}\b)",
                        value,
                        re.I,
                    )
                    if not dm:
                        continue
                    end = value_offset + dm.end()
                    value_offset = value_offset + dm.start()
                else:
                    if re.match(r"^(?:email|phone|mobile|sđt|điện thoại|ngày sinh|dob)\b", value, re.I):
                        continue
                    addr_val = re.split(r"[|•·;]", value)[0].strip()
                    if (
                        not addr_val
                        or re.fullmatch(r"\[[A-Z0-9_+ -]{2,30}\]", addr_val)
                        or len(re.sub(r"[^A-Za-zÀ-ỹĐđ0-9]", "", addr_val)) < 2
                    ):
                        continue
                    end = value_offset + len(addr_val)
                    if index + 1 < len(lines) and lines[index + 1][1].strip():
                        next_offset, next_line_text = lines[index + 1]
                        next_trimmed = next_line_text.strip()
                        if (
                            re.match(r"^\s*(?:district|ward|street|city|tp\.?|quận|phường|đường|tỉnh|huyện)\b", next_trimmed, re.I)
                            or re.search(r"\b(?:việt\s*nam|viet\s*nam|vietnam)\b", next_trimmed, re.I)
                        ) and not self.FIELD_LABEL.fullmatch(next_trimmed) and not re.search(r"^(?:email|phone|website|sđt|github|linkedin)\b", next_trimmed, re.I):
                            next_lead = len(next_line_text) - len(next_line_text.lstrip())
                            findings.append(
                                Detection(
                                    start=next_offset + next_lead,
                                    end=next_offset + len(next_line_text.rstrip()),
                                    entity_type="EXACT_ADDRESS",
                                    confidence=0.88,
                                    source="context_address_continuation",
                                )
                            )
                findings.append(Detection(start=value_offset, end=end, entity_type=entity, confidence=0.88, source="context"))
        findings.extend(self._detect_social_handles(text, lines))
        for m in self.SELF_INTRO_NAME.finditer(text):
            cand = m.group("name").strip()
            words = cand.split()
            if words and all(w.casefold() not in self.INTRO_NON_NAMES for w in words):
                findings.append(
                    Detection(
                        start=m.start("name"),
                        end=m.end("name"),
                        entity_type="PERSON_NAME",
                        confidence=0.90,
                        source="context_self_intro",
                    )
                )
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
