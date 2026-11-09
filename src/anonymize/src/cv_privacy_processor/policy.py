from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import yaml


@dataclass(frozen=True)
class Policy:
    allowed_extensions: frozenset[str] = frozenset({".pdf", ".docx"})
    max_file_mb: int = 15
    max_pdf_pages: int = 20
    supported_languages: frozenset[str] = frozenset({"vi", "en"})
    ocr_languages: str = "vie+eng"
    high_privacy: bool = True
    require_manual_review_for_indirect_identifiers: bool = True
    block_if_unreadable_embedded_media: bool = True
    minimum_ocr_confidence: float = 0.85
    redact_school: bool = True
    redact_company: bool = True
    redact_city: bool = True
    redact_dob: bool = True
    redact_gender: bool = True


def load_policy(path: Path | str | None = None) -> Policy:
    if path is None:
        candidates = [
            Path("config/policy.yaml"),
            Path("src/anonymize/config/policy.yaml"),
            Path(__file__).resolve().parent.parent.parent / "config" / "policy.yaml",
            Path("config/policy.example.yaml"),
            Path("src/anonymize/config/policy.example.yaml"),
            Path(__file__).resolve().parent.parent.parent / "config" / "policy.example.yaml",
        ]
        for candidate in candidates:
            if candidate.is_file():
                path = candidate
                break
    if path is None or not Path(path).is_file():
        return Policy()
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    processing, privacy, quality = (data.get(x, {}) for x in ("processing", "privacy", "quality"))
    return Policy(
        allowed_extensions=frozenset(processing.get("allowed_extensions", [".pdf", ".docx"])),
        max_file_mb=int(processing.get("max_file_mb", 15)),
        max_pdf_pages=int(processing.get("max_pdf_pages", 20)),
        supported_languages=frozenset(processing.get("supported_languages", ["vi", "en"])),
        ocr_languages=str(processing.get("ocr_languages", "vie+eng")),
        high_privacy=privacy.get("policy", "high_privacy") == "high_privacy",
        require_manual_review_for_indirect_identifiers=bool(privacy.get("require_manual_review_for_indirect_identifiers", True)),
        block_if_unreadable_embedded_media=bool(privacy.get("block_if_unreadable_embedded_media", True)),
        minimum_ocr_confidence=float(quality.get("minimum_ocr_confidence", 0.85)),
        redact_school=bool(privacy.get("redact_school", True)),
        redact_company=bool(privacy.get("redact_company", True)),
        redact_city=bool(privacy.get("redact_city", True)),
        redact_dob=bool(privacy.get("redact_dob", True)),
        redact_gender=bool(privacy.get("redact_gender", True)),
    )
