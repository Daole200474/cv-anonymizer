from __future__ import annotations

from pathlib import Path
from ..models import ExtractedBlock
from .errors import ExtractionError
from .ocr import run_local_ocr


def extract_png(path: Path, languages: str = "vie+eng") -> list[ExtractedBlock]:
    """OCR a PNG locally. Never invent confidence if the engine cannot return one."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise ExtractionError("OCR_ENGINE_UNAVAILABLE") from exc
    try:
        image = Image.open(path)
        result = run_local_ocr(image, languages)
    except Exception as exc:
        raise ExtractionError("OCR_FAILED") from exc
    return [
        ExtractedBlock(page=1, block_type="image", text=result.text, extraction_method="ocr", quality=result.quality),
        ExtractedBlock(page=1, block_type="image", text="", extraction_method="visual_review_required", quality=None),
    ]
