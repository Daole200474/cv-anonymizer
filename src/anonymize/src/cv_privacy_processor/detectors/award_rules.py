from __future__ import annotations

import re

from .base import EntityDetector
from ..models import Detection


class AwardDetector(EntityDetector):
    """Detect unique superlative honors and titles that pose high re-identification risk.

    Policy (Option 2):
    - Retains general competition prizes, rankings, scholarships, and performance honors
      (e.g. First Prize, Top 3, Giải Nhất, Học bổng tài năng, Best performance QC)
      as valuable professional achievements for candidate evaluation.
    - Redacts unique superlative honors (e.g. Thủ khoa, Á khoa, Valedictorian,
      Salutatorian, Sinh viên tiêu biểu) that uniquely identify a single person
      within an institution or province.
    """

    available = True

    UNIQUE_HONOR = re.compile(
        r"(?i)\b(?:"
        r"thủ\s*khoa|á\s*khoa|valedictorian|salutatorian|"
        r"sinh\s*viên\s*tiêu\s*biểu|gương\s*mặt\s*trẻ\s*tiêu\s*biểu|exemplary\s*student"
        r")"
        r"(?:[ \t]*[:：\-–—][ \t]*)?"
        r"(?:[ \t]*(?:đầu\s*ra|đầu\s*vào|toàn\s*khoá|toàn\s*khóa|cấp\s*tỉnh|cấp\s*thành\s*phố|cấp\s*trường|toàn\s*quốc))?"
        r"(?:[ \t]+(?:ngành[ \t]+[A-Za-zÀ-ỹĐđ]+|[A-Za-zÀ-ỹĐđ0-9&'’.-]+)){0,8}\b"
    )

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        findings: list[Detection] = []
        seen: set[tuple[int, int]] = set()

        # Only redact unique superlative honors anywhere in the text
        for match in self.UNIQUE_HONOR.finditer(text):
            val = match.group().strip().rstrip(",;.- ")
            if len(val) >= 4:
                span = (match.start(), match.start() + len(val))
                if span not in seen:
                    seen.add(span)
                    findings.append(
                        Detection(
                            start=span[0],
                            end=span[1],
                            entity_type="AWARD",
                            confidence=0.95,
                            source="unique_honor",
                        )
                    )

        return findings
