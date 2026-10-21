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


def _ocr_page(page, index: int, languages: str) -> ExtractedBlock:
    """Render only in memory and send pixels to the local Tesseract process."""
    try:
        from PIL import Image
        import pymupdf

        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        image = Image.open(BytesIO(pixmap.tobytes("png")))
        result = run_local_ocr(image, languages)
        return ExtractedBlock(
            page=index,
            block_type="page_image",
            text=result.text,
            extraction_method="ocr",
            quality=result.quality,
        )
    except ExtractionError as exc:
        # A blank trailing page can still contain a header decoration image.
        # It has no personal text to OCR and must not block a safe document.
        if exc.code == "OCR_NO_READABLE_TEXT" and _is_visually_blank(image):
            return ExtractedBlock(page=index, block_type="blank_page", text="", extraction_method="blank_page")
        return ExtractedBlock(page=index, block_type="page_image", text="", extraction_method="ocr_required")
    except Exception:
        # Engine details could disclose paths/source details.
        return ExtractedBlock(page=index, block_type="page_image", text="", extraction_method="ocr_required")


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
            if len(text) < 20 and image_heavy:
                blocks.append(_ocr_page(page, index, ocr_languages))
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
                if image_heavy:
                    blocks.append(_ocr_page(page, index, ocr_languages))
            else:
                blocks.append(ExtractedBlock(page=index, block_type="unreadable", text="", extraction_method="unreadable"))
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
