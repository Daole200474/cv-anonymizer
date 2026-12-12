from __future__ import annotations

import re

from .base import EntityDetector
from .publication_rules import (
    OTHER_SECTION_HEADING_ALIASES,
    PUBLICATION_HEADING_ALIASES,
    PublicationDetector,
    WORK_DATE_RANGE_RE,
    WORK_ROLE_LINE_RE,
    _is_empty_or_none_content,
    _normalize_heading,
)
from ..models import Detection, ExtractedBlock
from ..redaction.text import (
    SAFE_AWARD_ACADEMIC,
    SAFE_AWARD_LABEL,
    SAFE_AWARD_PROFESSIONAL,
    SAFE_AWARD_PROGRAMMING,
    SAFE_AWARD_RESEARCH,
    SAFE_AWARD_SCHOLARSHIP,
)


STRONG_AWARD_HEADING_ALIASES = frozenset({
    "award", "awards", "honor", "honors", "honour", "honours",
    "honors awards", "honours awards", "awards honors", "awards honours",
    "awards achievements", "honors achievements", "honours achievements",
    "prize", "prizes", "prizes awards", "awards prizes",
    "scholarship", "scholarships", "academic scholarship", "academic scholarships",
    "scholarships awards", "awards scholarships",
    "honors scholarships", "honours scholarships", "recognition", "recognitions",
    "distinction", "distinctions",
    "research achievements", "additional research achievements",
    "academic achievements", "additional academic achievements",
    "giai thuong", "cac giai thuong", "giai thuong danh hieu", "danh hieu giai thuong",
    "giai thuong thanh tich", "thanh tich giai thuong", "giai thuong hoc bong",
    "hoc bong giai thuong", "hoc bong", "hoc bong hoc tap", "danh hieu", "khen thuong",
    "khen thuong giai thuong", "giai thuong khen thuong",
    "thanh tich nghien cuu", "thanh tich hoc tap",
})

FLEXIBLE_AWARD_HEADING_RE = re.compile(
    r"^(?:additional|selected|key|notable|academic|scientific|research|other|my|cac)?\s*"
    r"(?:awards?|honors?|honours?|prizes?|scholarships?|distinctions?|recognitions?|"
    r"(?:research|academic)\s+achievements?|giai thuong|hoc bong|danh hieu|khen thuong|"
    r"thanh tich\s+(?:nghien cuu|hoc tap))"
    r"(?:\s+(?:awards?|honors?|honours?|prizes?|scholarships?|achievements?|giai thuong|thanh tich|danh hieu|hoc bong))*$"
)

AMBIGUOUS_ACHIEVEMENT_HEADINGS = frozenset({
    "achievement", "achievements", "accomplishment", "accomplishments",
    "key achievements", "notable achievements",
    "thanh tich", "thanh tich noi bat", "thanh tuu", "thanh tuu noi bat",
})

EXPERIENCE_OR_PROJECT_HEADINGS = frozenset({
    "experience", "work experience", "working experience", "professional experience",
    "relevant experience", "employment history", "work history", "career history",
    "project", "projects", "personal project", "personal projects", "academic project",
    "academic projects", "side projects", "key projects", "notable projects",
    "selected project", "selected projects", "featured project", "featured projects",
    "work experience projects", "experience projects",
    "kinh nghiem", "kinh nghiem lam viec", "qua trinh lam viec", "lich su lam viec",
    "du an", "du an ca nhan", "du an tieu bieu", "du an noi bat", "do an",
})

AWARD_EXIT_HEADING_ALIASES = (
    (OTHER_SECTION_HEADING_ALIASES - STRONG_AWARD_HEADING_ALIASES - AMBIGUOUS_ACHIEVEMENT_HEADINGS)
    | PUBLICATION_HEADING_ALIASES
)


class AwardDetector(EntityDetector):
    """Detect and de-identify CV awards, honors, prizes, scholarships, and superlative titles.

    Redacts award names, topic/project titles, organizers, competitions/conferences,
    years/quarters, and related URLs at the anonymization stage, replacing them with the
    canonical safe label "Có giải thưởng" without inferring rank, tier, or prestige.
    """

    available = True

    SECTION_EXIT = re.compile(
        r"(?i)^(?:"
        r"main\s*responsibilities|responsibilities|nhiệm\s*vụ|trách\s*nhiệm|"
        r"project\s*description|mô\s*tả\s*dự\s*án|project(?:\s*name)?\s*[:：]|dự\s*án\s*[:：]|"
        r"team\s*size|quy\s*mô\s*nhóm|client\s*[:：]|customer\s*[:：]|khách\s*hàng\s*[:：]|"
        r"company\s*[:：]|employer\s*[:：]|công\s*ty\s*[:：]|"
        r"technologies(?:\s+used)?\s*[:：]|tech\s*stack\s*[:：]|công\s*nghệ(?:\s+sử\s+dụng)?\s*[:：]|"
        r"skills?\s*[:：]|kỹ\s*năng\s*[:：]|languages?\s*[:：]|ngoại\s*ngữ\s*[:：]|"
        r"certifications?\s*[:：]|chứng\s*chỉ\s*[:：]|education\s*[:：]|học\s*vấn\s*[:：]|"
        r"publications?\s*[:：]|công\s*bố\s*[:：]"
        r")"
    )
    WORK_KPI_LINE = re.compile(
        r"(?i)(?:"
        r"\b(?:reduced|increased|improved|delivered|shipped|deployed|built|developed|maintained|migrated|refactored|automated)\b.*(?:\d+%|latency|throughput|coverage|users|requests|test\s*cases|bugs|release)|"
        r"\b(?:jira|postman|swagger|selenium|ci/cd|docker|kubernetes|microservices|rest\s*api|test\s*plan)\b|"
        r"(?:giảm|tăng|cải\s+thiện|triển\s+khai|xây\s+dựng|tối\s+ưu).*(?:\d+%|hiệu\s+năng|thời\s+gian\s+phản\s+hồi|test\s*case)"
        r")"
    )
    EXPLICIT_AWARD_CUE = re.compile(
        r"(?i)(?:"
        r"\b(?:award|awards|prize|prizes|honor|honors|honour|honours|scholarship|scholarships|"
        r"hackathon|olympiad|olympic|contest|competition|medal|fellowship|dean'?s\s+list|"
        r"best\s+(?:paper|student|employee|performer|performance|intern|project|presentation)|"
        r"first\s+prize|second\s+prize|third\s+prize|runner[- ]up|finalist|winner|top\s+\d+|"
        r"valedictorian|salutatorian|exemplary\s+student)\b|"
        r"(?:giải\s+(?:nhất|nhì|ba|khuyến\s+khích|đặc\s+biệt|thưởng)|"
        r"học\s+bổng|danh\s+hiệu|khen\s+thưởng|bằng\s+khen|giấy\s+khen|"
        r"huy\s+chương|thủ\s+khoa|á\s+khoa|sinh\s+viên\s+(?:tiêu\s+biểu|xuất\s+sắc|5\s+tốt)|"
        r"nhân\s+viên\s+xuất\s+sắc|gương\s+mặt\s+trẻ\s+tiêu\s+biểu|cuộc\s+thi)"
        r")"
    )
    INLINE_AWARD_LABEL = re.compile(
        r"""(?ix)
        ^\s*(?:[-*•·▪●▸➢]|\[?\d+[\]\).])?[ \t]*
        (?P<label>
            awards?|honors?|honours?|prizes?|scholarships?|
            giải\s+thưởng|danh\s+hiệu|học\s+bổng|khen\s+thưởng
        )
        [ \t]*[:：][ \t]*
        (?P<value>.+)$
        """
    )
    INLINE_NAMED_AWARD_RE = re.compile(
        r"(?i)(?:"
        r"\b(?:best\s+(?:oral\s+presentation|paper|poster|student|intern|project|demo|presentation|performer|performance)\s+award"
        r"|(?:promising|potential|encouragement|consolation|excellence|outstanding|merit|first|second|third)\s+(?:prize|award))\b"
        r"(?:[ \t]*[-–—:,][ \t]*[^.\r\n()]{2,120})?"
        r"|(?:giải\s+(?:nhất|nhì|ba|khuyến\s+khích|đặc\s+biệt|triển\s+vọng|tiềm\s+năng))"
        r"(?:[ \t]*[-–—:,][ \t]*[^.\r\n()]{2,120})?"
        r")"
    )
    UNIQUE_HONOR = re.compile(
        r"(?i)\b(?:"
        r"thủ\s*khoa|á\s*khoa|valedictorian|salutatorian|"
        r"sinh\s*viên\s*tiêu\s*biểu|gương\s*mặt\s*trẻ\s*tiêu\s*biểu|exemplary\s*student"
        r")"
        r"(?:[ \t]*[:：\-–—][ \t]*)?"
        r"(?:[ \t]*(?:đầu\s*ra|đầu\s*vào|toàn\s*khoá|toàn\s*khóa|cấp\s*tỉnh|cấp\s*thành\s*phố|cấp\s*trường|toàn\s*quốc))?"
        r"(?:[ \t]+(?:ngành[ \t]+[A-Za-zÀ-ỹĐđ]+|[A-Za-zÀ-ỹĐđ0-9&'’.-]+)){0,8}\b"
    )

    @classmethod
    def is_strong_award_heading(cls, line: str) -> bool:
        stripped = line.strip()
        if not stripped or len(stripped.split()) > 8 or "." in stripped or ";" in stripped:
            return False
        norm = _normalize_heading(stripped)
        if not norm:
            return False
        return norm in STRONG_AWARD_HEADING_ALIASES or bool(FLEXIBLE_AWARD_HEADING_RE.fullmatch(norm))

    @classmethod
    def is_ambiguous_achievement_heading(cls, line: str) -> bool:
        stripped = line.strip()
        if not stripped or len(stripped.split()) > 8 or "." in stripped or ";" in stripped:
            return False
        return _normalize_heading(stripped) in AMBIGUOUS_ACHIEVEMENT_HEADINGS

    @classmethod
    def is_exit_heading(cls, line: str) -> bool:
        stripped = line.strip()
        if not stripped or len(stripped.split()) > 8 or "." in stripped or ";" in stripped:
            return False
        norm = _normalize_heading(stripped)
        if not norm or cls.is_strong_award_heading(stripped) or cls.is_ambiguous_achievement_heading(stripped):
            return False
        return norm in AWARD_EXIT_HEADING_ALIASES or PublicationDetector.is_publication_heading(stripped)

    @staticmethod
    def _lines(text: str) -> list[tuple[int, int, str]]:
        offset = 0
        result: list[tuple[int, int, str]] = []
        for raw in text.splitlines(keepends=True):
            line = raw.rstrip("\r\n")
            result.append((offset, offset + len(line), line))
            offset += len(raw)
        return result

    @staticmethod
    def _block_meta_for_offset(
        offset: int,
        text_ranges: list[tuple[ExtractedBlock, int, int]] | None,
    ) -> tuple[int, int, str] | None:
        if not text_ranges:
            return None
        for block, start, end in text_ranges:
            if start <= offset < end:
                return (block.page, block.layout_band, block.layout_column)
        return None

    @staticmethod
    def _layout_exited(
        section_meta: tuple[int, int, str] | None,
        current_meta: tuple[int, int, str] | None,
    ) -> bool:
        if section_meta is None or current_meta is None:
            return False
        s_page, _s_band, s_col = section_meta
        c_page, _c_band, c_col = current_meta
        if c_page == s_page and s_col != c_col:
            return True
        if c_page > s_page and c_col != s_col and c_col != "single":
            return True
        return False

    @classmethod
    def _looks_like_work_transition(cls, lines: list[tuple[int, int, str]], idx: int) -> bool:
        _, _, cur = lines[idx]
        trimmed = cur.strip()
        if cls.SECTION_EXIT.match(trimmed):
            return True
        if cls.EXPLICIT_AWARD_CUE.search(trimmed):
            return False
        lookahead = [lines[j][2].strip() for j in range(idx, min(idx + 3, len(lines))) if lines[j][2].strip()]
        has_role = any(WORK_ROLE_LINE_RE.search(ln) for ln in lookahead[:2])
        has_date = any(WORK_DATE_RANGE_RE.search(ln) for ln in lookahead)
        if has_role and has_date:
            return True
        if WORK_ROLE_LINE_RE.fullmatch(trimmed) and len(lookahead) >= 2 and WORK_DATE_RANGE_RE.search(lookahead[1]):
            return True
        return False

    def detect_ranges(
        self,
        text: str,
        text_ranges: list[tuple[ExtractedBlock, int, int]] | None = None,
    ) -> list[Detection]:
        lines = self._lines(text)
        findings: list[Detection] = []
        covered_spans: list[tuple[int, int]] = []
        emitted_labels: set[str] = set()

        def classify_award(raw_content: str) -> str:
            folded = _normalize_heading(raw_content)
            if re.search(r"\b(?:scholarship|hoc bong)\b", folded):
                return SAFE_AWARD_SCHOLARSHIP
            if re.search(r"\b(?:programming|coding|hackathon|lap trinh|tin hoc|olympic tin hoc)\b", folded):
                return SAFE_AWARD_PROGRAMMING
            if re.search(r"\b(?:research award|research competition|nghien cuu khoa hoc|science fair)\b", folded):
                return SAFE_AWARD_RESEARCH
            if re.search(r"\b(?:software|cong nghe|engineering|ky thuat)\b", folded):
                return SAFE_AWARD_PROFESSIONAL
            if re.search(r"\b(?:academic excellence|hoc thuat)\b", folded):
                return SAFE_AWARD_ACADEMIC
            return SAFE_AWARD_LABEL

        def is_covered(start: int, end: int) -> bool:
            return any(c_start <= start and end <= c_end for c_start, c_end in covered_spans)

        def add_award(start: int, end: int, confidence: float, source: str, raw_content: str) -> None:
            if start >= end or is_covered(start, end):
                return
            if _is_empty_or_none_content(raw_content):
                return
            label = classify_award(raw_content)
            replacement = "" if label in emitted_labels else label
            emitted_labels.add(label)
            covered_spans.append((start, end))
            findings.append(
                Detection(
                    start=start,
                    end=end,
                    entity_type="AWARD",
                    confidence=confidence,
                    source=source,
                    replacement=replacement,
                )
            )

        # 1. Section-level scan (layout-aware when text_ranges is provided)
        current_major_section: str | None = None
        idx = 0
        while idx < len(lines):
            start, end, line = lines[idx]
            trimmed = line.strip()
            if not trimmed:
                idx += 1
                continue
            norm = _normalize_heading(trimmed)
            is_strong = self.is_strong_award_heading(trimmed)
            is_ambiguous = self.is_ambiguous_achievement_heading(trimmed)

            if is_strong or (is_ambiguous and not trimmed.endswith(":") and current_major_section not in EXPERIENCE_OR_PROJECT_HEADINGS):
                section_meta = self._block_meta_for_offset(start, text_ranges)
                idx += 1
                body_lines: list[tuple[int, int, str]] = []
                while idx < len(lines):
                    b_start, b_end, b_line = lines[idx]
                    b_trim = b_line.strip()
                    if not b_trim:
                        idx += 1
                        continue
                    cur_meta = self._block_meta_for_offset(b_start, text_ranges)
                    if self._layout_exited(section_meta, cur_meta):
                        break
                    if (
                        self.is_exit_heading(b_trim)
                        or self.is_strong_award_heading(b_trim)
                        or self.is_ambiguous_achievement_heading(b_trim)
                    ):
                        break
                    if self._looks_like_work_transition(lines, idx):
                        break
                    if not _is_empty_or_none_content(b_trim):
                        body_lines.append((b_start, b_end, b_line))
                    idx += 1

                if body_lines:
                    # For ambiguous headings ("Achievements" / "Thành tích"), verify the section
                    # is not purely software-engineering work KPIs before redacting.
                    if is_ambiguous and all(
                        self.WORK_KPI_LINE.search(ln) and not self.EXPLICIT_AWARD_CUE.search(ln)
                        for _, _, ln in body_lines
                    ):
                        continue
                    # Emit one contiguous span per line/group so PDF bounding boxes stay tight
                    # and never leak original award names, topics, organizers, years, or URLs.
                    for b_start, b_end, b_line in body_lines:
                        add_award(b_start, b_end, 0.96, "award_section", b_line)
                continue

            if norm in OTHER_SECTION_HEADING_ALIASES or norm in PUBLICATION_HEADING_ALIASES:
                current_major_section = norm
            idx += 1

        # 2. Inline labeled awards outside a dedicated Awards section
        for start, end, line in lines:
            if is_covered(start, end):
                continue
            trimmed = line.strip()
            if not trimmed:
                continue
            match = self.INLINE_AWARD_LABEL.match(line)
            if match:
                val = match.group("value").strip()
                if not _is_empty_or_none_content(val):
                    add_award(start, end, 0.94, "award_inline_label", trimmed)

        # 3. Unique superlative honors and explicit named awards anywhere in text
        for pattern, src, conf in (
            (self.UNIQUE_HONOR, "unique_honor", 0.95),
            (self.INLINE_NAMED_AWARD_RE, "inline_named_award", 0.93),
        ):
            for match in pattern.finditer(text):
                val = match.group().strip().rstrip(",;.- ")
                if len(val) >= 4:
                    span_start = match.start()
                    span_end = span_start + len(val)
                    if not is_covered(span_start, span_end):
                        add_award(span_start, span_end, conf, src, val)

        return findings

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        return self.detect_ranges(text, None)
