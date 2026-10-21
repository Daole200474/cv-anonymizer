from __future__ import annotations

from pathlib import Path

from ..models import ExtractedBlock
from .image import ExtractionError


def extract_text(path: Path) -> list[ExtractedBlock]:
    """Read UTF-8 TXT locally; binary/non-UTF-8 text is rejected at intake."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ExtractionError("TXT_OPEN_FAILED") from exc
    if not text.strip():
        raise ExtractionError("TXT_EMPTY")
    return [ExtractedBlock(page=1, block_type="plain_text", text=text, extraction_method="txt_text", quality=1.0)]
