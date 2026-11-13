from __future__ import annotations

import re

from .base import EntityDetector
from .organization_guard import is_public_domain, is_vietnam_province
from ..models import Detection


class OrganizationDetector(EntityDetector):
    """Detect company and employer names in work experience and CV headers.

    Preserves roles, job titles, dates, and technical responsibilities.
    """

    available = True

    COMPANY_LABELS = (
        r"company(?!\s+location)|employer|workplace|"
        r"công\s*ty|cong\s*ty|doanh\s*nghiệp|doanh\s*nghiep|"
        r"tập\s*đoàn|tap\s*doan|nơi\s*làm\s*việc|noi\s*lam\s*viec"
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
            (?i:(?:(?:công|cong)[ \t]*(?:ty|ti)[ \t]*(?:cổ[ \t]*phần|co[ \t]*phan|cp|tnhh(?:[ \t]*mtv)?|trách[ \t]*nhiệm[ \t]*hữu[ \t]*hạn|trach[ \t]*nhiem[ \t]*huu[ \t]*han)?|tập[ \t]*đoàn|tap\s*doan))[ \t]+
            [A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:[ \t]+[A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,7}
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
        "professional summary", "professional experience", "technical skills",
        "work history", "employment history", "career history",
    }

    ROLE_KEYWORD = re.compile(
        r"\b(?:"
        r"senior|junior|lead|principal|staff|head|chief|intern|"
        r"ai/ml|machine\s*learning|nlp|computer\s*vision|data\s*scientist|"
        r"engineer|developer|architect|specialist|consultant|analyst|manager|director|"
        r"designer|tester|qa|qc|programmer|scientist|administrator|officer|"
        r"kỹ\s*sư|lập\s*trình\s*viên|chuyên\s*viên|trưởng\s*nhóm|quản\s*lý|thực\s*tập\s*sinh"
        r")\b",
        re.I,
    )
    ROLE_SEP_COMPANY = re.compile(
        r"""(?x)
        ^(?P<role>[A-Za-zÀ-ỹĐđ0-9/&'’.\s-]{2,50})
        [ \t]+(?P<sep>[-–—|]|(?i:\bat\b|@))[ \t]+
        (?P<org>[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:\s+[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,8})
        (?P<tail>[ \t]*[|•·].*)?$
        """
    )
    COMPANY_SEP_ROLE = re.compile(
        r"""(?x)
        ^(?P<org>[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:\s+[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,8})
        [ \t]+(?P<sep>[-–—|]|(?i:\bat\b|@))[ \t]+
        (?P<role>[A-Za-zÀ-ỹĐđ0-9/&'’.\s-]{2,50})
        (?P<tail>[ \t]*[|•·].*)?$
        """
    )
    COMPANY_SUFFIX_LINE = re.compile(
        r"""(?x)
        ^(?P<org>[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:\s+[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,4}
        [ \t]+
        (?i:vietnam|việt\s*nam|labs?|services?|solutions?|studios?|technologies|technology|tech|software|systems?|consulting|group|ventures|holdings?|enterprises?|networks?|digital|media|agency|interactive|global))
        (?P<tail>[ \t]*[|•·].*)?$
        """
    )
    DATE_PREFIX = (
        r"(?:"
        r"(?:(?:tháng\s*)?\d{1,2}[/-])?\d{4}"
        r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}"
        r")"
        r"\s*(?:-|–|—|to|đến)\s*"
        r"(?:"
        r"(?:(?:tháng\s*)?\d{1,2}[/-])?\d{4}"
        r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}"
        r"|present|current|now|hiện\s*tại|nay"
        r")"
    )
    DATE_SEP_COMPANY = re.compile(
        rf"""(?ix)
        ^(?P<date>{DATE_PREFIX})
        \s*[:：|•·–—-]\s*
        (?P<org>[A-ZÀ-ỸĐ0-9][A-Za-zÀ-ỹĐđ0-9&\'’.-]+(?:\s+[A-ZÀ-ỸĐ0-9][A-Za-zÀ-ỹĐđ0-9&\'’.-]+){{0,8}})
        (?P<tail>\s*[|•·].*)?$
        """
    )
    DATE_LINE = re.compile(rf"^\s*(?:{DATE_PREFIX})\s*$", re.I)

    TECH_COMPANIES = {
        "vng", "fpt", "viettel", "vnpt", "mobifone", "momo", "vnpay", "zalo",
        "tiki", "shopee", "lazada", "grab", "gojek", "one mount", "onemount",
        "kms", "tma", "nashtech", "dek", "bosch", "dxc", "axon", "nab",
        "cmc", "framgia", "sun*", "sun asterisk", "sendo", "haravan",
        "vietcombank", "techcombank", "vpbank", "mbbank", "tpb", "tpbank",
        "acb", "bidv", "agribank", "sacombank", "vib",
    }
    COMPANY_DOMAIN = re.compile(
        r"""(?ix)(?<![\w@.-])
        (?:https?://|www\.)?
        [a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?
        (?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*
        \.(?:com\.vn|edu\.vn|gov\.vn|org\.vn|net\.vn|vn|com|net|org|co|biz|ai|io)
        (?:/(?:[^\s<>()]*[^\s<>().,;:!?])?)?
        (?=$|[ \t,;:()|•·\n\r.])"""
    )
    NON_ORGANIZATION_TERMS = {
        "present", "current", "now", "hiện tại", "nay",
        "hanoi", "ha noi", "ho chi minh", "hcm", "danang", "da nang", "vietnam",
        "remote", "hybrid", "onsite", "on-site",
        "full-time", "fulltime", "part-time", "parttime", "contract", "freelance", "internship",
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

        # 5. Role and Company on the same line or adjacent lines in experience sections
        section_indices = [
            idx for idx, (_, r_line) in enumerate(lines)
            if any(r_line.strip().casefold() == h for h in self.NON_COMPANY_HEADINGS)
        ]
        first_section = min(section_indices) if section_indices else len(lines)

        for index, (offset, raw_line) in enumerate(lines):
            line = raw_line.strip()
            if not line:
                continue

            # Role [sep] Company (e.g. "Senior AI/ML Engineer — Saigon Digital Labs")
            m_rc = self.ROLE_SEP_COMPANY.match(line)
            if m_rc:
                role_val = m_rc.group("role").strip()
                org_val = self._clean_value(m_rc.group("org"))
                if (
                    self.ROLE_KEYWORD.search(role_val)
                    and not self.ROLE_KEYWORD.search(org_val)
                    and org_val.casefold() not in self.NON_ORGANIZATION_TERMS
                    and org_val.casefold() not in self.NON_COMPANY_HEADINGS
                    and not is_vietnam_province(org_val)
                ):
                    lead = len(raw_line) - len(raw_line.lstrip())
                    val_start = offset + lead + m_rc.start("org")
                    add_hit(val_start, val_start + len(org_val), 0.90, "role_sep_company")
                    continue

            # Company [sep] Role (e.g. "Saigon Digital Labs — Senior AI/ML Engineer")
            m_cr = self.COMPANY_SEP_ROLE.match(line)
            if m_cr:
                role_val = m_cr.group("role").strip()
                org_val = self._clean_value(m_cr.group("org"))
                # In the CV header (before any section heading), "X - Role" is candidate name - role (e.g. "NAME - MANUAL TESTER"),
                # unless X contains an explicit company indicator (e.g. Labs, Services, Solutions, Corp, Inc).
                is_header_area = index < min(15, first_section)
                has_company_indicator = bool(self.COMPANY_SUFFIX_LINE.match(org_val) or self.LEGAL_ENTITY.search(org_val))
                if is_header_area and not has_company_indicator:
                    continue

                if (
                    self.ROLE_KEYWORD.search(role_val)
                    and not self.ROLE_KEYWORD.search(org_val)
                    and org_val.casefold() not in self.NON_ORGANIZATION_TERMS
                    and org_val.casefold() not in self.NON_COMPANY_HEADINGS
                    and not is_vietnam_province(org_val)
                ):
                    lead = len(raw_line) - len(raw_line.lstrip())
                    val_start = offset + lead + m_cr.start("org")
                    add_hit(val_start, val_start + len(org_val), 0.90, "company_sep_role")
                    continue

            # Date [sep] Company (e.g. "04/2023 - 11/2023: DTS Group" or "2021 - 2023: VNG")
            m_dc = self.DATE_SEP_COMPANY.match(line)
            if m_dc:
                remainder = m_dc.group("org").strip()
                # Could the remainder be "Role - Company"? Check ROLE_SEP_COMPANY
                m_rc = self.ROLE_SEP_COMPANY.match(remainder)
                if m_rc:
                    role_val = m_rc.group("role").strip()
                    org_val = self._clean_value(m_rc.group("org"))
                    if (
                        self.ROLE_KEYWORD.search(role_val)
                        and not self.ROLE_KEYWORD.search(org_val)
                        and org_val.casefold() not in self.NON_ORGANIZATION_TERMS
                        and org_val.casefold() not in self.NON_COMPANY_HEADINGS
                        and not is_vietnam_province(org_val)
                    ):
                        lead = len(raw_line) - len(raw_line.lstrip())
                        val_start = offset + lead + m_dc.start("org") + m_rc.start("org")
                        add_hit(val_start, val_start + len(org_val), 0.90, "date_sep_role_company")
                        continue
                org_val = self._clean_value(remainder)
                if (
                    not self.ROLE_KEYWORD.search(org_val)
                    and org_val.casefold() not in self.NON_ORGANIZATION_TERMS
                    and org_val.casefold() not in self.NON_COMPANY_HEADINGS
                    and not is_vietnam_province(org_val)
                ):
                    lead = len(raw_line) - len(raw_line.lstrip())
                    val_start = offset + lead + m_dc.start("org")
                    add_hit(val_start, val_start + len(org_val), 0.90, "date_sep_company")
                    continue

            # Standalone line with company suffix if adjacent to a role line (within 2 lines)
            m_suf = self.COMPANY_SUFFIX_LINE.match(line)
            if m_suf:
                org_val = self._clean_value(m_suf.group("org"))
                nearby_lines = []
                if index > 0:
                    nearby_lines.append(lines[index - 1][1].strip())
                if index > 1:
                    nearby_lines.append(lines[index - 2][1].strip())
                if index + 1 < len(lines):
                    nearby_lines.append(lines[index + 1][1].strip())
                if index + 2 < len(lines):
                    nearby_lines.append(lines[index + 2][1].strip())
                has_nearby_role = any(self.ROLE_KEYWORD.search(nl) for nl in nearby_lines)
                if (
                    has_nearby_role
                    and not self.ROLE_KEYWORD.search(org_val)
                    and org_val.casefold() not in self.NON_ORGANIZATION_TERMS
                    and org_val.casefold() not in self.NON_COMPANY_HEADINGS
                ):
                    lead = len(raw_line) - len(raw_line.lstrip())
                    val_start = offset + lead + m_suf.start("org")
                    add_hit(val_start, val_start + len(org_val), 0.88, "company_suffix_adjacent_role")
                    continue

            # Standalone known tech company brand in experience section
            cleaned_line = self._clean_value(line)
            if index >= first_section and cleaned_line.casefold() in self.TECH_COMPANIES:
                nearby_lines = []
                if index > 0:
                    nearby_lines.append(lines[index - 1][1].strip())
                if index > 1:
                    nearby_lines.append(lines[index - 2][1].strip())
                if index + 1 < len(lines):
                    nearby_lines.append(lines[index + 1][1].strip())
                if index + 2 < len(lines):
                    nearby_lines.append(lines[index + 2][1].strip())
                has_role_or_date = any(
                    self.ROLE_KEYWORD.search(nl) or self.DATE_LINE.match(nl) or self.DATE_SEP_COMPANY.match(nl)
                    for nl in nearby_lines
                )
                if has_role_or_date:
                    lead = len(raw_line) - len(raw_line.lstrip())
                    val_start = offset + lead
                    add_hit(val_start, val_start + len(cleaned_line), 0.90, "known_tech_company")
                    continue

        # 6. Company and internal project domains (e.g. "mis.dts.com.vn", "dts.com.vn", "portal.fpt.vn")
        for match in self.COMPANY_DOMAIN.finditer(text):
            val = match.group()
            if not is_public_domain(val):
                add_hit(match.start(), match.end(), 0.92, "company_domain")

        return findings
