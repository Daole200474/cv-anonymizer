from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import yaml


@dataclass(frozen=True)
class Policy:
    allowed_extensions: frozenset[str] = frozenset({".pdf", ".docx", ".png", ".txt"})
    max_file_mb: int = 15
    max_pdf_pages: int = 20
    supported_languages: frozenset[str] = frozenset({"vi", "en"})
    ocr_languages: str = "vie+eng"
    high_privacy: bool = True
    require_manual_review_for_indirect_identifiers: bool = True
    block_if_unreadable_embedded_media: bool = True
    minimum_ocr_confidence: float = 0.85
    require_ner_for_auto_approval: bool = True


def load_policy(path: Path | None = None) -> Policy:
    if path is None:
        return Policy()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    processing, privacy, quality = (data.get(x, {}) for x in ("processing", "privacy", "quality"))
    return Policy(
        allowed_extensions=frozenset(processing.get("allowed_extensions", [".pdf", ".docx", ".png", ".txt"])),
        max_file_mb=int(processing.get("max_file_mb", 15)),
        max_pdf_pages=int(processing.get("max_pdf_pages", 20)),
        supported_languages=frozenset(processing.get("supported_languages", ["vi", "en"])),
        ocr_languages=str(processing.get("ocr_languages", "vie+eng")),
        high_privacy=privacy.get("policy", "high_privacy") == "high_privacy",
        require_manual_review_for_indirect_identifiers=bool(privacy.get("require_manual_review_for_indirect_identifiers", True)),
        block_if_unreadable_embedded_media=bool(privacy.get("block_if_unreadable_embedded_media", True)),
        minimum_ocr_confidence=float(quality.get("minimum_ocr_confidence", 0.85)),
        require_ner_for_auto_approval=bool(quality.get("require_ner_for_auto_approval", True)),
    )
