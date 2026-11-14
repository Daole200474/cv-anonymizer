from __future__ import annotations

from io import BytesIO
from pathlib import Path

from ..models import ExtractedBlock
from .errors import ExtractionError
from .ocr import run_local_ocr
from .layout import analyze_page_layout


def _span_font_sizes(page) -> list[tuple[tuple[float, float, float, float], float]]:
    """Read font sizes locally from PDF spans without changing reading order."""
    result: list[tuple[tuple[float, float, float, float], float]] = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                bbox = span.get("bbox")
                size = span.get("size")
                if isinstance(bbox, tuple | list) and len(bbox) == 4 and isinstance(size, (int, float)):
                    result.append(((float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])), float(size)))
    return result


def _font_size_for_block(item: tuple, spans: list[tuple[tuple[float, float, float, float], float]]) -> float | None:
    x0, y0, x1, y1 = item[:4]
    sizes = [
        size
        for (sx0, sy0, sx1, sy1), size in spans
        if max(x0, sx0) < min(x1, sx1) and max(y0, sy0) < min(y1, sy1)
    ]
    return max(sizes) if sizes else None


def _ocr_page(page, index: int, languages: str, *, scan_page: bool = False) -> list[ExtractedBlock]:
    """Render only in memory and send pixels to the local Tesseract process."""
    try:
        from PIL import Image
        import pymupdf

        # Render at ~1400px width for optimal OCR readability. Standard 72 DPI PDFs (595pt)
        # scale by 2x; high-res image PDFs (1240pt+) use scale ~1x to avoid blur.
        scale = max(1.0, min(2.0, 1400.0 / max(1.0, page.rect.width)))
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        image = Image.open(BytesIO(pixmap.tobytes("png")))
        result = run_local_ocr(image, languages)
        # Preserve line rectangles. These coordinates are the evidence used to
        # redact a scanned image; a text-only OCR result is not enough.
        lines: dict[tuple[int, int, int], list] = {}
        for word in result.words:
            lines.setdefault(word.line_key, []).append(word)
        blocks: list[ExtractedBlock] = []
        reading_order = 1
        for words in lines.values():
            line_text = " ".join(word.text for word in words).strip()
            if not line_text:
                continue
            x0 = min(word.left for word in words) / scale
            y0 = min(word.top for word in words) / scale
            x1 = max(word.left + word.width for word in words) / scale
            y1 = max(word.top + word.height for word in words) / scale
            confidences = [word.confidence for word in words if word.confidence is not None]
            line_quality = round(sum(confidences) / len(confidences), 4) if confidences else None
            blocks.append(
                ExtractedBlock(
                    page=index,
                    block_type="scan_ocr_line" if scan_page else "ocr_line",
                    text=line_text,
                    extraction_method="ocr",
                    quality=line_quality,
                    source_region=(x0, y0, x1, y1),
                    page_height=page.rect.height,
                    reading_order=reading_order,
                )
            )
            reading_order += 1
        return blocks
    except ExtractionError as exc:
        # A blank trailing page can still contain a header decoration image.
        # It has no personal text to OCR and must not block a safe document.
        if exc.code in {"OCR_NO_READABLE_TEXT", "OCR_ENGINE_UNAVAILABLE"} and _is_visually_blank(image):
            return [ExtractedBlock(page=index, block_type="blank_page", text="", extraction_method="blank_page")]
        return [ExtractedBlock(page=index, block_type="page_image", text="", extraction_method="ocr_required")]
    except Exception:
        # Engine details could disclose paths/source details.
        return [ExtractedBlock(page=index, block_type="page_image", text="", extraction_method="ocr_required")]


def _is_visually_blank(image) -> bool:
    """Accept pages with only a decorative top header after OCR finds no text."""
    grayscale = image.convert("L")
    # CV templates can put a coloured line/logo at the top of an otherwise
    # blank trailing page. Exclude that narrow band; any actual page content
    # below it must keep the page in OCR-required state.
    body = grayscale.crop((0, round(grayscale.height * 0.12), grayscale.width, grayscale.height))
    histogram = body.histogram()
    dark_pixels = sum(histogram[:245])
    return dark_pixels / max(1, body.width * body.height) < 0.002


def _extract_hybrid_vector_ocr_blocks(
    page,
    page_index: int,
    languages: str,
    existing_order: int,
) -> list[ExtractedBlock]:
    """Scan page for text rendered as vector curves or graphics that are absent from text layer."""
    try:
        from io import BytesIO
        from PIL import Image
        import pymupdf
        from .ocr import run_local_ocr

        # Only run hybrid OCR if page has vector drawings or embedded graphics
        drawings = page.get_drawings()
        if not drawings and not page.get_images():
            return []

        scale = max(1.0, min(2.0, 1400.0 / max(1.0, page.rect.width)))
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        image = Image.open(BytesIO(pixmap.tobytes("png")))
        result = run_local_ocr(image, languages)

        lines: dict[tuple[int, int, int], list] = {}
        for word in result.words:
            lines.setdefault(word.line_key, []).append(word)

        missing_blocks: list[ExtractedBlock] = []
        order = existing_order + 1
        for words in lines.values():
            line_text = " ".join(word.text for word in words).strip()
            if not line_text or len(line_text) < 3:
                continue
            x0 = min(word.left for word in words) / scale
            y0 = min(word.top for word in words) / scale
            x1 = max(word.left + word.width for word in words) / scale
            y1 = max(word.top + word.height for word in words) / scale

            # If the PDF text layer already has text in this visual box, skip
            clip_rect = page.rect.__class__(x0, y0, x1, y1)
            text_in_rect = page.get_text("text", clip=clip_rect).strip()
            if not text_in_rect:
                confidences = [w.confidence for w in words if w.confidence is not None]
                quality = round(sum(confidences) / len(confidences), 4) if confidences else None
                missing_blocks.append(
                    ExtractedBlock(
                        page=page_index,
                        block_type="ocr_vector_line",
                        text=line_text,
                        extraction_method="ocr",
                        quality=quality,
                        source_region=(x0, y0, x1, y1),
                        page_height=page.rect.height,
                        reading_order=order,
                    )
                )
                order += 1
        return missing_blocks
    except Exception:
        return []


def order_text_blocks(raw_blocks: list[tuple], page_width: float) -> list[tuple]:
    """Compatibility helper returning raw blocks in layout-analyzer order."""
    return [item.raw for item in analyze_page_layout(raw_blocks, page_width)]


def extract_pdf(path: Path, max_pages: int, ocr_languages: str = "vie+eng") -> list[ExtractedBlock]:
    try:
        import pymupdf
    except ImportError as exc:
        raise ExtractionError("PDF_ENGINE_UNAVAILABLE") from exc
    try:
        document = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError("PDF_OPEN_FAILED") from exc
    try:
        if document.needs_pass:
            raise ExtractionError("PDF_ENCRYPTED")
        if document.page_count > max_pages:
            raise ExtractionError("PDF_PAGE_LIMIT")

        blocks: list[ExtractedBlock] = []
        for index, page in enumerate(document, start=1):
            layout_blocks = analyze_page_layout(page.get_text("blocks", sort=False), page.rect.width)
            spans = _span_font_sizes(page)
            text = "\n".join(item.raw[4].strip() for item in layout_blocks)
            image_heavy = bool(page.get_images(full=True))
            if not text and image_heavy:
                blocks.extend(_ocr_page(page, index, ocr_languages, scan_page=True))
            elif text:
                for layout in layout_blocks:
                    item = layout.raw
                    blocks.append(
                        ExtractedBlock(
                            page=index,
                            block_type="text",
                            text=item[4].strip(),
                            extraction_method="pdf_text",
                            quality=1.0,
                            source_region=(item[0], item[1], item[2], item[3]),
                            page_height=page.rect.height,
                            font_size=_font_size_for_block(item, spans),
                            layout_band=layout.band,
                            layout_column=layout.column,
                            reading_order=layout.reading_order,
                            layout_confidence=layout.confidence,
                        )
                    )
                # Hybrid OCR scan for vector curves or missing text layers
                hybrid_blocks = _extract_hybrid_vector_ocr_blocks(page, index, ocr_languages, len(blocks))
                blocks.extend(hybrid_blocks)
            else:
                blocks.append(ExtractedBlock(page=index, block_type="blank_page", text="", extraction_method="blank_page"))
            if image_heavy:
                blocks.append(
                    ExtractedBlock(
                        page=index,
                        block_type="embedded_media",
                        text="",
                        extraction_method="visual_review_required",
                    )
                )
        return blocks
    finally:
        document.close()
