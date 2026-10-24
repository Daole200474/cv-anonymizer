"""Shared local OCR with conservative, non-destructive preprocessing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os

from .errors import ExtractionError


@dataclass(frozen=True)
class OcrWord:
    """One OCR token and its pixel rectangle in the prepared image."""

    text: str
    left: int
    top: int
    width: int
    height: int
    confidence: float | None
    line_key: tuple[int, int, int]


@dataclass(frozen=True)
class OcrResult:
    text: str
    quality: float | None
    word_count: int
    words: tuple[OcrWord, ...]


def preprocess_for_ocr(image):
    """Normalise orientation/contrast and upscale small images locally.

    This deliberately does not perform spelling correction or content rewrite:
    the OCR text remains direct engine output and low confidence stays subject
    to the quality gate.
    """
    from PIL import Image, ImageOps

    prepared = ImageOps.exif_transpose(image).convert("L")
    prepared = ImageOps.autocontrast(prepared, cutoff=1)
    longest = max(prepared.size)
    scale = 1.0
    if 0 < longest < 1800:
        scale = min(2.0, 1800 / longest)
        prepared = prepared.resize(
            (round(prepared.width * scale), round(prepared.height * scale)),
            resample=Image.Resampling.LANCZOS,
        )
    prepared.info["ocr_scale"] = scale
    return prepared


def run_local_ocr(image, languages: str) -> OcrResult:
    try:
        import pytesseract
    except ImportError as exc:
        raise ExtractionError("OCR_ENGINE_UNAVAILABLE") from exc
    project_root = Path(__file__).resolve().parents[3]
    tessdata = project_root / "models" / "tessdata"
    if tessdata.is_dir():
        # Keep language assets under the project so ``vie+eng`` does not depend
        # on a user-level environment variable.  This is local-only data.
        os.environ["TESSDATA_PREFIX"] = str(tessdata)
    if os.name == "nt" and not Path(str(getattr(pytesseract.pytesseract, "tesseract_cmd", ""))).exists():
        installed = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
        if installed.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(installed)
    prepared = preprocess_for_ocr(image)
    prep_scale = float(prepared.info.get("ocr_scale", 1.0))
    try:
        data = pytesseract.image_to_data(
            prepared, lang=languages, output_type=pytesseract.Output.DICT
        )
    except Exception as exc:
        raise ExtractionError("OCR_FAILED") from exc
    words: list[OcrWord] = []
    for index, raw_word in enumerate(data["text"]):
        word = str(raw_word).strip()
        if not word:
            continue
        raw_confidence = str(data["conf"][index])
        confidence = float(raw_confidence) / 100 if raw_confidence not in {"-1", ""} and float(raw_confidence) >= 0 else None
        words.append(
            OcrWord(
                text=word,
                left=round(int(data["left"][index]) / prep_scale),
                top=round(int(data["top"][index]) / prep_scale),
                width=round(int(data["width"][index]) / prep_scale),
                height=round(int(data["height"][index]) / prep_scale),
                confidence=confidence,
                line_key=(int(data["block_num"][index]), int(data["par_num"][index]), int(data["line_num"][index])),
            )
        )
    scores = [
        float(score) / 100
        for score in data["conf"]
        if str(score) not in {"-1", ""} and float(score) >= 0
    ]
    if not words:
        raise ExtractionError("OCR_NO_READABLE_TEXT")
    # Mean alone hides a few unreadable words.  Use the lower decile when
    # enough evidence exists, making the approval gate deliberately cautious.
    ordered = sorted(scores)
    low_decile = ordered[max(0, len(ordered) // 10 - 1)] if ordered else None
    average = sum(scores) / len(scores) if scores else None
    quality = min(average, low_decile) if average is not None and low_decile is not None else average
    return OcrResult(text=" ".join(word.text for word in words), quality=quality, word_count=len(words), words=tuple(words))
