from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class ProjectConfidentialityDetector(EntityDetector):
    """Detect confidential client/partner brands and internal project codenames.

    Generic project descriptions (e.g. 'E-commerce Website', 'Mobile Banking App')
    are preserved so downstream scoring can evaluate candidate domain expertise.
    """

    available = True

    CLIENT_LABELS = (
        r"client(?:\s*name)?|end\s*client|khách\s*hàng|customer(?:\s*name)?|partner|đối\s*tác"
    )
    CLIENT_LINE = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>{CLIENT_LABELS})
        (?:[ \t]*[:：][ \t]*|[ \t]+[-–—][ \t]+)
        (?P<value>[A-Za-zÀ-ỹĐđ0-9&'’./ -]{{2,60}})
        (?=$|[|•·\n\r])
        """
    )
    CLIENT_PHRASE = re.compile(
        r"""(?ix)
        \b(?:dự\s*án\s*cho\s*(?:khách\s*hàng\s*)?|phát\s*triển\s*cho\s*(?:khách\s*hàng\s*)?|built\s*for\s*(?:client\s*)?|developed\s*for\s*(?:client\s*)?)
        (?P<value>[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+(?:\s+[A-ZÀ-ỸĐ][A-Za-zÀ-ỹĐđ0-9&'’.-]+){0,4})
        (?=$|[\s,;.|•·\n\r])
        """
    )

    CODENAME_LABELS = (
        r"project\s*code(?:name)?|codename|mã\s*dự\s*án|tên\s*mã|"
        r"internal\s*project(?:\s*name)?|dự\s*án\s*nội\s*bộ"
    )
    CODENAME_LINE = re.compile(
        rf"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>{CODENAME_LABELS})
        (?:[ \t]*[:：][ \t]*|[ \t]+[-–—][ \t]+)
        (?P<value>[A-Za-zÀ-ỹĐđ0-9_\-./ ]{{2,50}})
        (?=$|[|•·\n\r])
        """
    )
    PROJECT_PREFIX = re.compile(
        r"""(?ix)
        (?<![A-Za-z0-9])
        (?P<label>project|dự\s*án)
        \s*[:：]\s*
        (?P<value>[A-Za-zÀ-ỹĐđ0-9_\-./ ]{2,50})
        (?=$|[|•·\n\r])
        """
    )
    TWO_LINE_LABEL = re.compile(
        rf"^\s*(?:{CLIENT_LABELS}|{CODENAME_LABELS})\s*[:：]?$",
        re.I,
    )

    GENERIC_PROJECT_TERMS = {
        "website", "web", "app", "application", "mobile", "system", "portal",
        "platform", "service", "services", "microservice", "microservices", "api",
        "dashboard", "tool", "tools", "management", "e-commerce", "ecommerce",
        "fintech", "banking", "crm", "erp", "cms", "pos", "hrms", "hrm", "lms",
        "iot", "ai", "machine learning", "deep learning", "nlp", "llm", "game",
        "hệ thống", "ứng dụng", "trang web", "phần mềm", "nền tảng", "cổng thông tin",
        "quản lý", "bán hàng", "thương mại điện tử", "thương mại", "ngân hàng",
        "bệnh viện", "trường học", "khách sạn", "nhà hàng", "kho hàng", "vận chuyển",
        "kho bãi", "học tập", "tài chính", "bảo hiểm", "bất động sản",
    }

    @staticmethod
    def _clean_value(val: str) -> str:
        return val.strip().rstrip(",;.- ")

    def _is_generic_project(self, value: str) -> bool:
        lowered = value.casefold()
        if len(value.split()) > 4:
            return True
        return any(term in lowered for term in self.GENERIC_PROJECT_TERMS)

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        seen: set[tuple[int, int]] = set()

        def add_hit(start: int, end: int, entity_type: str, confidence: float, source: str):
            span = (start, end)
            if start < end and span not in seen:
                seen.add(span)
                findings.append(Detection(start=start, end=end, entity_type=entity_type, confidence=confidence, source=source))

        # 1. Inline Client/Partner
        for match in self.CLIENT_LINE.finditer(text):
            raw_val = match.group("value")
            val = self._clean_value(raw_val)
            if len(val) >= 2:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), "CLIENT", 0.95, "client_label")

        # 2. Phrase Client, e.g. "Dự án cho khách hàng Techcombank"
        for match in self.CLIENT_PHRASE.finditer(text):
            raw_val = match.group("value")
            val = self._clean_value(raw_val)
            if len(val) >= 2:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), "CLIENT", 0.84, "client_phrase")

        # 3. Explicit Codename
        for match in self.CODENAME_LINE.finditer(text):
            raw_val = match.group("value")
            val = self._clean_value(raw_val)
            if len(val) >= 2:
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), "PROJECT_CODENAME", 0.90, "codename_label")

        # 4. Project Prefix (e.g. "Project: Phoenix"), keeping generic descriptions
        for match in self.PROJECT_PREFIX.finditer(text):
            raw_val = match.group("value")
            val = self._clean_value(raw_val)
            if len(val) >= 2 and not self._is_generic_project(val):
                lead = len(raw_val) - len(raw_val.lstrip())
                val_start = match.start("value") + lead
                add_hit(val_start, val_start + len(val), "PROJECT_CODENAME", 0.82, "project_codename")

        # 5. Two-line layout for client or codename
        lines: list[tuple[int, str]] = []
        offset = 0
        for raw in text.splitlines(keepends=True):
            lines.append((offset, raw.rstrip("\r\n")))
            offset += len(raw)

        for index in range(len(lines) - 1):
            _offset, line = lines[index]
            if not self.TWO_LINE_LABEL.fullmatch(line.strip()):
                continue
            is_client = bool(re.search(rf"\b(?:{self.CLIENT_LABELS})\b", line, re.I))
            next_offset, next_line = lines[index + 1]
            first_token = next_line.split("|")[0].strip()
            val = self._clean_value(first_token)
            if len(val) >= 2:
                lead = len(next_line) - len(next_line.lstrip())
                val_start = next_offset + lead
                if is_client:
                    add_hit(val_start, val_start + len(val), "CLIENT", 0.86, "client_twoline")
                elif not self._is_generic_project(val):
                    add_hit(val_start, val_start + len(val), "PROJECT_CODENAME", 0.85, "codename_twoline")

        return findings
