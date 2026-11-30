"""Local Tesseract OCR fallback for anonymized raster/scanned CV PDF pages.

Security invariant: this module is only invoked by ``src/extract`` on already
anonymized PDFs where sensitive regions have been physically masked on the page
image and stamped with ``[PLACEHOLDER]`` text tokens. Native placeholder tokens
are preserved at their exact PDF coordinates while non-overlapping body text is
recovered via local Tesseract TSV output.
"""

from __future__ import annotations

from collections import OrderedDict
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import pymupdf

PLACEHOLDER_TOKEN_RE = re.compile(r"^\[[A-Z0-9_+ -]+\]$")
PLACEHOLDER_SUB_RE = re.compile(r"\[[A-Z0-9_+ -]+\]")
_MANGLED_PLACEHOLDER_RE = re.compile(
    r"(?:\b(?:FULL_NAME|EMAIL|ADDRESS|PROFILE_URL|ORGANIZATION|SCHOOL|CLIENT|PHONE|DOB)\b"
    r"|[\(\[I1\|][A-Z0-9_+]{3,}[\)\]]|[A-Z0-9_+]{4,}\])"
)
_MIN_NON_PLACEHOLDER_WORDS = 10
_MIN_IMAGE_AREA_RATIO = 0.12
_MAX_OCR_CACHE = 256
_OCR_WORD_CACHE: OrderedDict[tuple[str, int, int, int], list[tuple]] = OrderedDict()


def has_meaningful_cv_text(text: str) -> bool:
    """Return True only when text contains real alphanumeric words beyond ``[PLACEHOLDER]`` tags."""
    without_tags = PLACEHOLDER_SUB_RE.sub(" ", str(text or ""))
    compact = re.sub(r"[\W_]+", "", without_tags, flags=re.UNICODE)
    return len(compact) >= 3


def _non_placeholder_word_count(words: list[tuple]) -> int:
    count = 0
    for item in words:
        if len(item) < 5:
            continue
        token = PLACEHOLDER_SUB_RE.sub("", str(item[4]).strip()).strip()
        if re.search(r"[^\W_]", token, re.UNICODE):
            count += 1
    return count


def _has_large_raster_image(page) -> bool:
    page_area = max(1.0, float(page.rect.width * page.rect.height))
    try:
        infos = page.get_image_info()
    except Exception:  # noqa: BLE001
        infos = []
    for info in infos:
        bbox = info.get("bbox")
        if isinstance(bbox, (tuple, list)) and len(bbox) == 4:
            area = max(0.0, float(bbox[2] - bbox[0])) * max(0.0, float(bbox[3] - bbox[1]))
            if area / page_area >= _MIN_IMAGE_AREA_RATIO:
                return True
    return bool(page.get_images()) and len(page.get_images()) > 0


def page_needs_ocr_fallback(page, native_words: list[tuple]) -> bool:
    if os.environ.get("EXTRACT_DISABLE_OCR", "").strip().lower() in {"1", "true", "yes"}:
        return False
    if _non_placeholder_word_count(native_words) >= _MIN_NON_PLACEHOLDER_WORDS:
        return False
    return _has_large_raster_image(page)


def _find_tesseract_binary() -> str | None:
    candidates = [
        os.environ.get("TESSERACT_CMD", "").strip(),
        shutil.which("tesseract") or "",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    return None


def _resolve_tessdata_and_lang(tesseract_bin: str) -> tuple[str | None, str]:
    repo_root = Path(__file__).resolve().parents[6]
    candidate_dirs = [
        Path(os.environ["TESSDATA_PREFIX"]) if os.environ.get("TESSDATA_PREFIX") else None,
        repo_root / "models" / "tessdata",
        repo_root / "src" / "anonymize" / "models" / "tessdata",
        repo_root / "src" / "extract" / "models" / "tessdata",
        Path(tesseract_bin).resolve().parent / "tessdata",
    ]
    best_eng_dir: str | None = None
    for folder in candidate_dirs:
        if folder is None or not folder.is_dir():
            continue
        has_eng = (folder / "eng.traineddata").is_file()
        has_vie = (folder / "vie.traineddata").is_file()
        if has_eng and has_vie:
            return str(folder), "vie+eng"
        if has_eng and best_eng_dir is None:
            best_eng_dir = str(folder)
    return best_eng_dir, "eng"


def _overlaps_native_box(
    ox0: float,
    oy0: float,
    ox1: float,
    oy1: float,
    native_boxes: list[tuple[float, float, float, float]],
) -> bool:
    for nx0, ny0, nx1, ny1 in native_boxes:
        # Check padded rectangle intersection so OCR noise around stamped tags is dropped
        if max(ox0, nx0 - 6.0) < min(ox1, nx1 + 6.0) and max(oy0, ny0 - 4.0) < min(oy1, ny1 + 4.0):
            return True
    return False


def _run_tesseract_words_on_page(page, native_words: list[tuple]) -> list[tuple]:
    tesseract_bin = _find_tesseract_binary()
    if not tesseract_bin:
        return []
    tessdata_dir, lang = _resolve_tessdata_and_lang(tesseract_bin)
    scale = max(1.0, min(2.5, 1800.0 / max(1.0, float(page.rect.width or 595.0))))
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)

    cmd = [tesseract_bin, "", "stdout"]
    if tessdata_dir:
        cmd.extend(["--tessdata-dir", tessdata_dir])
    cmd.extend(["-l", lang, "--psm", "3", "-c", "tessedit_create_tsv=1"])

    with tempfile.TemporaryDirectory(prefix="cv-extract-ocr-") as temp_dir:
        png_path = Path(temp_dir) / "page.png"
        pixmap.save(str(png_path))
        cmd[1] = str(png_path)
        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return []

    if completed.returncode != 0 or not completed.stdout.strip():
        return []

    native_boxes = [
        (float(w[0]), float(w[1]), float(w[2]), float(w[3]))
        for w in native_words
        if len(w) >= 5 and str(w[4]).strip()
    ]
    raw_items: list[tuple[float, float, float, float, str, int, int, int]] = []
    lines = completed.stdout.splitlines()
    for row in lines[1:]:
        parts = row.split("\t")
        if len(parts) < 12 or parts[0] != "5":
            continue
        token = parts[11].strip()
        if not token or _MANGLED_PLACEHOLDER_RE.search(token):
            continue
        try:
            conf = float(parts[10])
            left, top, width, height = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
            block_num, par_num, line_num, word_num = int(parts[2]), int(parts[3]), int(parts[4]), int(parts[5])
        except ValueError:
            continue
        if conf < 20.0 or width <= 0 or height <= 0:
            continue
        x0 = left / scale
        y0 = top / scale
        x1 = (left + width) / scale
        y1 = (top + height) / scale
        if _overlaps_native_box(x0, y0, x1, y1, native_boxes):
            continue
        raw_items.append((
            x0,
            y0,
            x1,
            y1,
            token,
            1000 + block_num,
            par_num * 100 + line_num,
            word_num,
        ))

    # Align short punctuation tokens (such as '-' in '09/2023 - 12/2023') to their
    # Tesseract line's top y0 so downstream y0-based row grouping keeps dates intact.
    by_line: dict[tuple[int, int], list[tuple[float, float, float, float, str, int, int, int]]] = {}
    for entry in raw_items:
        by_line.setdefault((entry[5], entry[6]), []).append(entry)

    ocr_words: list[tuple] = []
    for line_entries in by_line.values():
        line_entries.sort(key=lambda item: item[0])
        tall_y0 = [e[1] for e in line_entries if (e[3] - e[1]) >= 5.0]
        anchor_y0 = min(tall_y0) if tall_y0 else min(e[1] for e in line_entries)
        for x0, y0, x1, y1, token, b_no, l_no, w_no in line_entries:
            aligned_y0 = anchor_y0 if abs(y0 - anchor_y0) <= 7.0 else y0
            ocr_words.append((x0, aligned_y0, x1, max(y1, aligned_y0 + 6.0), token, b_no, l_no, w_no))
    return ocr_words


def get_page_words(page) -> list[tuple]:
    """Return PyMuPDF word tuples, transparently running local OCR on rasterized anonymized pages."""
    native_words = list(page.get_text("words"))
    if not page_needs_ocr_fallback(page, native_words):
        return native_words

    doc_name = str(getattr(getattr(page, "parent", None), "name", "") or "")
    cache_key = (
        doc_name,
        int(getattr(page, "number", 0)),
        round(float(page.rect.width or 0.0)),
        round(float(page.rect.height or 0.0)),
    )
    if doc_name and cache_key in _OCR_WORD_CACHE:
        if hasattr(_OCR_WORD_CACHE, "move_to_end"):
            _OCR_WORD_CACHE.move_to_end(cache_key)
        return list(_OCR_WORD_CACHE[cache_key])

    ocr_words = _run_tesseract_words_on_page(page, native_words)
    merged = native_words + ocr_words if ocr_words else native_words
    if doc_name and ocr_words:
        _OCR_WORD_CACHE[cache_key] = list(merged)
        while len(_OCR_WORD_CACHE) > _MAX_OCR_CACHE:
            _OCR_WORD_CACHE.popitem(last=False)
    return merged
