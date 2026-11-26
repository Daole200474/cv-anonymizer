from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class EducationDetector(EntityDetector):
    """Detect indirect education identifiers while strictly preserving degrees and majors."""

    available = True
    HEADING = re.compile(
        r"^(?:education|academic\s+background|qualifications|"
        r"học\s*vấn|trình\s*độ\s*học\s*vấn|bằng\s*cấp|"
        r"quá\s*trình\s*học\s*tập|lịch\s*sử\s*học\s*tập|học\s*tập|"
        r"đào\s*tạo|quá\s*trình\s*đào\s*tạo|học\s*vấn\s*(?:&|và)\s*đào\s*tạo)"
        r"(?:\s*[:：\-–—].*)?$"
        r"|"
        r"\b(?:education|academic\s+background|học\s*vấn|trình\s*độ\s*học\s*vấn|quá\s*trình\s*học\s*tập)\b",
        re.I,
    )
    DEGREE_WORDS = (
        r"cử\s*nhân|kỹ\s*sư|thạc\s*sĩ|tiến\s*sĩ|cao\s*đẳng|trung\s*cấp|bachelor|master|phd|b\.?s\.?|m\.?s\.?|"
        r"major|chuyên\s*ngành|ngành|faculty|department|gpa|xếp\s*loại"
    )
    WORD = r"[A-Za-zÀ-ỹĐđ0-9&'’]+(?:\.[A-Za-zÀ-ỹĐđ0-9]+)*\.?"

    SCHOOL = re.compile(
        rf"(?ix)(?:"
        rf"\b(?:(?:trường|truong)[ \t]+(?:đại[ \t]*học|dai[ \t]*hoc|đh|dh|cao[ \t]*đẳng|cao[ \t]*dang|cđ|cd|trung\s*cấp|trung\s*cap|học[ \t]*viện|hoc[ \t]*vien|viện|vien)|đại[ \t]*học|dai[ \t]*hoc|đh|học[ \t]*viện|hoc[ \t]*vien|cđ[ \t]+(?:kỹ[ \t]*thuật|công[ \t]*nghệ|nghề))[ \t]+"
        rf"(?!(?:{DEGREE_WORDS})\b)"
        rf"{WORD}(?:[ \t]+(?!(?:{DEGREE_WORDS})\b){WORD}){{0,8}}"
        rf"(?:[ \t]*[-–—][ \t]*(?!(?:{DEGREE_WORDS})\b){WORD}(?:[ \t]+(?!(?:{DEGREE_WORDS})\b){WORD}){{0,5}})?"
        rf"(?:[ \t]*\([A-Za-z0-9&\'’.\s-]{{2,15}}\))?"
        rf"|\b(?:university|college|institute|academy|polytechnic)[ \t]+of[ \t]+"
        rf"(?!(?:{DEGREE_WORDS})\b)"
        rf"{WORD}(?:[ \t]+(?!(?:{DEGREE_WORDS})\b){WORD}){{0,8}}"
        rf"(?:[ \t]*\([A-Za-z0-9&\'’.\s-]{{2,15}}\))?"
        rf"|\b{WORD}(?:[ \t]+{WORD}){{0,5}}[ \t]+(?:university|college|institute|academy|polytechnic)"
        rf"(?:[ \t]+of[ \t]+(?!(?:{DEGREE_WORDS})\b){WORD}(?:[ \t]+(?!(?:{DEGREE_WORDS})\b){WORD}){{0,5}})?"
        rf"(?:[ \t]*\([A-Za-z0-9&\'’.\s-]{{2,15}}\))?"
        rf")"
    )
    ACRONYM_NAMES = (
        r"hust|uet|vnu(?:[-_]?(?:hcm|hn))?|vnuhcm|vnuhn|hcmut|hcmus|bku|uit|ptit|dut|neu|ftu|rmit|buv|"
        r"đhbk|đhqg(?:[-_]?(?:hcm|hn))?|khtn|iuh|ueh|hcm[-_]?ute|hutech|vlu|tdtu|sgu|ou|gdu|hiu|siu|ute|"
        r"nttu|vhu|huflit|hanu|tmu|bav|aof|dav|ajc|hau|utc|nuce|huce|vnua|ulis|ussh|hus|vju|usth|"
        r"hnue|dlu|ctu|uel|hsu|hcmue|ump|pntu|vgu|dthu|tvu|agu|udn|due|utehy"
    )
    ACRONYMS = re.compile(
        rf"(?i)(?:\((?:{ACRONYM_NAMES})\)|\b(?:{ACRONYM_NAMES})\b)"
    )
    GLOBAL_ACRONYMS = re.compile(
        r"(?i)(?:\((?:hust|uet|vnu(?:[-_]?(?:hcm|hn))?|vnuhcm|vnuhn|hcmut|hcmus|bku|uit|ptit|ftu|rmit|buv|đhbk|đhqg(?:[-_]?(?:hcm|hn))?|iuh|ueh|hcm[-_]?ute|hutech|tdtu|huflit|usth)\)"
        r"|\b(?:hust|uet|vnu(?:[-_]?(?:hcm|hn))?|vnuhcm|vnuhn|hcmut|hcmus|bku|uit|ptit|ftu|rmit|buv|đhbk|đhqg(?:[-_]?(?:hcm|hn))?|iuh|ueh|hcm[-_]?ute|hutech|tdtu|huflit|usth)\b)"
    )
    SCHOOL_LABEL = re.compile(
        r"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>school(?:\s*code)?|university(?:\s*code)?|college|academy|trường(?:\s+học)?|đại\s*học|mã\s*trường)
        [ \t]*[:：][ \t]*
        (?P<value>[A-Za-zÀ-ỹĐđ0-9&'’./ -]{2,60})
        (?=$|[|•·\n\r])
        """
    )
    PERIOD = re.compile(r"\b(?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:19|20)\d{2}\b", re.I)
    GRADUATION = re.compile(
        r"(?i)(?:graduation(?:\s*year)?|year\s*of\s*graduation|năm\s*tốt\s*nghiệp|niên\s*khóa)\s*[:\-]?\s*((?:19|20)\d{2})"
    )
    DEGREE = re.compile(
        r"\b(bachelor|master|phd|cử\s*nhân|thạc\s*sĩ|kỹ\s*sư|sinh\s*viên|student|major|ngành|gpa)\b",
        re.I,
    )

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
        seen: set[tuple[int, int]] = set()

        def add_hit(start: int, end: int, entity_type: str, confidence: float, source: str):
            span = (start, end)
            if start < end and span not in seen:
                seen.add(span)
                findings.append(Detection(start=start, end=end, entity_type=entity_type, confidence=confidence, source=source))

        education_until = -1
        school_lines: set[int] = set()

        # Step 1: Scan for headings and full school patterns or labels
        for index, (offset, line) in enumerate(lines):
            if self.HEADING.search(line):
                education_until = index + 8

            # Check explicit school label
            for match in self.SCHOOL_LABEL.finditer(line):
                raw_val = match.group("value").strip().rstrip(",;.- ")
                if len(raw_val) >= 2:
                    lead = len(match.group("value")) - len(match.group("value").lstrip())
                    val_start = offset + match.start("value") + lead
                    add_hit(val_start, val_start + len(raw_val), "SCHOOL", 0.90, "school_label")
                    school_lines.add(index)

            # Check full school names
            for match in self.SCHOOL.finditer(line):
                val = match.group().rstrip(",;.- ")
                val_start = offset + match.start()
                val_end = val_start + len(val)
                if index + 1 < len(lines):
                    next_offset, next_line = lines[index + 1]
                    continuation = re.match(
                        r"^[ \t]*(?:of[ \t]+(?:ho\s*chi\s*minh(?:\s*city)?|hcmc|ha\s*noi|hanoi|da\s*nang|danang|can\s*tho|cantho|hue|information\s*technology|science|economics|technology)|city|thành\s*phố|tp\.?\s*hcm|hà\s*nội|đà\s*nẵng|\([A-Za-z0-9&\'’.\s-]{2,15}\))\b",
                        next_line,
                        re.I,
                    )
                    if continuation:
                        val_end = next_offset + continuation.end()
                        school_lines.add(index + 1)
                add_hit(val_start, val_end, "SCHOOL", 0.88, "school_pattern")
                school_lines.add(index)

            # Orphaned wrapped school location suffix line (e.g. "OF HO CHI MINH CITY" or "of Danang")
            orphan_school_loc = re.match(
                r"^[ \t]*(?P<loc>of[ \t]+(?:ho\s*chi\s*minh(?:\s*city)?|hcmc|ha\s*noi|hanoi|da\s*nang|danang|can\s*tho|cantho|hue))[ \t]*$",
                line,
                re.I,
            )
            if orphan_school_loc:
                add_hit(offset + orphan_school_loc.start("loc"), offset + orphan_school_loc.end("loc"), "SCHOOL", 0.86, "school_wrapped_city")
                school_lines.add(index)

        # Step 2: Match unambiguous school acronyms anywhere, and broader education items in education context
        for index, (offset, line) in enumerate(lines):
            for match in self.GLOBAL_ACRONYMS.finditer(line):
                add_hit(offset + match.start(), offset + match.end(), "SCHOOL", 0.88, "school_acronym_global")

            in_education = (
                index <= education_until
                or index in school_lines
                or (index > 0 and index - 1 in school_lines)
                or self.DEGREE.search(line) is not None
            )
            if not in_education:
                continue

            for match in self.ACRONYMS.finditer(line):
                add_hit(offset + match.start(), offset + match.end(), "SCHOOL", 0.85, "school_acronym")

            for match in self.PERIOD.finditer(line):
                add_hit(offset + match.start(), offset + match.end(), "EDUCATION_PERIOD", 0.80, "education_context")

            for match in self.GRADUATION.finditer(line):
                add_hit(offset + match.start(1), offset + match.end(1), "EDUCATION_PERIOD", 0.85, "education_context")

        return findings
