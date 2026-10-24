from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from collections import Counter

from .models import Detection, ExtractedBlock
from .normalize import normalize_text
from .redactor import PLACEHOLDERS, SENSITIVE, get_placeholder, resolve_spans, should_redact


class PdfRedactionError(ValueError):
    """Safe error code for a PDF that cannot be redacted reliably."""


@dataclass(frozen=True)
class PdfRedactionResult:
    redacted_regions: int
    fallback_regions: int
    embedded_images_redacted: int


def _intersects(left, right) -> bool:
    return max(left.x0, right.x0) < min(left.x1, right.x1) and max(left.y0, right.y0) < min(left.y1, right.y1)


def _rectangles_for_detection(page, phrase: str, source_region):
    """Locate a local text phrase, limiting search to its extracted block when possible."""
    if not phrase:
        return []
    # PyMuPDF cannot reliably search a phrase that crosses visual lines. Search
    # each line separately so a two-line name does not erase its job title.
    chunks = [chunk.strip() for chunk in phrase.splitlines() if chunk.strip()]
    source = page.rect.__class__(source_region) if source_region is not None else None
    matches = []
    for chunk in chunks:
        found = [rect for rect in page.search_for(chunk) if source_region is None or _intersects(rect, source)]
        if not found:
            import unicodedata
            nfc_chunk = unicodedata.normalize("NFC", chunk)
            nfd_chunk = unicodedata.normalize("NFD", chunk)
            for alt in (nfc_chunk, nfd_chunk):
                if alt != chunk:
                    found = [rect for rect in page.search_for(alt) if source_region is None or _intersects(rect, source)]
                    if found:
                        break
        # A single visible field can be stored in adjacent PDF text runs.
        # Combine fragments on one baseline so it receives one placeholder.
        if len(found) > 1:
            centers = [rect.y0 + rect.height / 2 for rect in found]
            tolerance = max(rect.height for rect in found) * 0.6
            if max(centers) - min(centers) <= tolerance:
                merged = page.rect.__class__(found[0])
                for rect in found[1:]:
                    merged.include_rect(rect)
                found = [merged]
        matches.extend(found)
    return matches


def _detection_regions(
    document,
    blocks: list[ExtractedBlock],
    ranges: list[tuple[ExtractedBlock, int, int]],
    detections: list[Detection],
    policy: object | None = None,
):
    selected = [
        item for item in resolve_spans(detections)
        if item.entity_type in SENSITIVE and should_redact(item, policy)
    ]
    regions: list[tuple[int, object, str]] = []
    fallback_regions = 0
    for item in selected:
        for block, start, end in ranges:
            if item.start >= end or item.end <= start or block.source_region is None:
                continue
            fragment = normalize_text(block.text)
            local_start = max(item.start, start) - start
            local_end = min(item.end, end) - start
            phrase = fragment[local_start:local_end].strip()
            page_index = block.page - 1
            page = document[page_index]
            # OCR lines have no PDF text layer to search. Their coordinates are
            # supplied by Tesseract and are the only safe redaction evidence.
            if block.extraction_method == "ocr":
                if local_start == 0 and local_end == len(fragment):
                    rects = [page.rect.__class__(block.source_region)]
                else:
                    x0, y0, x1, y1 = block.source_region
                    total_chars = max(1, len(fragment))
                    char_width = (x1 - x0) / total_chars
                    sub_x0 = x0 if local_start == 0 else max(x0, x0 + (x1 - x0) * (local_start / total_chars) - max(4.0, char_width * 0.8))
                    sub_x1 = x1 if local_end >= len(fragment) else min(x1, x0 + (x1 - x0) * (local_end / total_chars) + max(4.0, char_width * 0.8))
                    rects = [page.rect.__class__(sub_x0, y0, sub_x1, y1)]
            # A PDF may store one visible line as several adjacent text runs.
            # If the complete extracted block is sensitive, redact its known
            # bounding box once rather than adding one placeholder per run.
            elif local_start == 0 and local_end == len(fragment):
                rects = [page.rect.__class__(block.source_region)]
            else:
                rects = _rectangles_for_detection(page, phrase, block.source_region)
            # Wrapped display headers can have overlapping font bounding boxes
            # for the name and the following title line. Keep the redaction
            # inside the name's upper area so the non-sensitive title survives.
            if item.source == "header_layout_name" and "\n" in phrase and rects:
                # A split display name has two adjacent text lines. Use one
                # region/placeholder for the whole name, while keeping a title
                # in a separate following block untouched.
                merged = page.rect.__class__(rects[0])
                for rect in rects[1:]:
                    merged.include_rect(rect)
                rects = [merged]
            elif item.source == "header_layout_name" and "\n" in fragment:
                rects = [
                    page.rect.__class__(rect.x0, rect.y0, rect.x1, rect.y0 + rect.height * 0.8)
                    for rect in rects
                ]
            if not rects:
                # Failing to map exact words must never leave a known sensitive block readable.
                rects = [page.rect.__class__(block.source_region)]
                fallback_regions += 1
            label = get_placeholder(item.entity_type, phrase)
            regions.extend((page_index, rect, label) for rect in rects)
    return regions, fallback_regions


def _detect_faces_on_page(page) -> list[object]:
    """Detect portrait face in header region of a scanned or raster page."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return []

    try:
        pix = page.get_pixmap(dpi=150)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.width, pix.n))
        if pix.n == 4:
            gray = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY)
        elif pix.n == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        else:
            gray = img

        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(60, 60))

        rects = []
        sx = page.rect.width / pix.width
        sy = page.rect.height / pix.height

        for (x, y, w, h) in faces:
            center_y = (y + h / 2) * sy
            if center_y > page.rect.height * 0.45:
                continue
            # Expand face box modestly to encompass hair, neck, and portrait frame
            px0 = max(0, x - int(w * 0.15)) * sx
            py0 = max(0, y - int(h * 0.25)) * sy
            px1 = min(pix.width, x + w + int(w * 0.15)) * sx
            py1 = min(pix.height, y + h + int(h * 0.35)) * sy
            rects.append(page.rect.__class__(px0, py0, px1, py1))

        # Merge overlapping face boxes for the same portrait
        merged_rects = []
        for r in rects:
            merged = False
            for i, mr in enumerate(merged_rects):
                if _intersects(r, mr):
                    new_r = page.rect.__class__(mr)
                    new_r.include_rect(r)
                    merged_rects[i] = new_r
                    merged = True
                    break
            if not merged:
                merged_rects.append(r)
        return merged_rects
    except Exception:
        return []


def _image_regions(document) -> list[tuple[int, object, None]]:
    """Return portrait-like header images; skip backgrounds and content illustrations."""
    regions: list[tuple[int, object, None]] = []
    seen: set[tuple[float, float, float, float]] = set()
    for page_index, page in enumerate(document):
        # Portraits belong in the first-page header. Later-page images are often
        # decorations, screenshots or page elements and require human review.
        if page_index != 0:
            continue
        for image in page.get_images(full=True):
            for rect in page.get_image_rects(image[0]):
                page_area = page.rect.width * page.rect.height
                relative_area = (rect.width * rect.height) / page_area if page_area else 1.0
                aspect_ratio = rect.width / rect.height if rect.height else 0.0
                # A portrait is normally a modest, near-square/vertical image in
                # the header. A full-page image is typically a background or scan
                # and must never be turned into a page-sized privacy mask.
                is_header = rect.y0 <= page.rect.height * 0.45
                # Small square-ish header images are commonly portraits. Larger
                # images need to be distinctly vertical; that admits full-height
                # CV photos while still rejecting wide/near-square illustrations.
                is_small_header_photo = 0.002 <= relative_area <= 0.06 and 0.45 <= aspect_ratio <= 1.35
                is_large_vertical_portrait = 0.06 < relative_area <= 0.16 and 0.45 <= aspect_ratio <= 0.85
                # Some visual CV templates use a tiny square avatar in the
                # top navigation. It is below the normal area threshold but
                # still personally identifying. Limit this exception to a
                # genuinely thumbnail-sized, near-square image at the page top.
                is_tiny_header_avatar = (
                    0.0003 <= relative_area < 0.002
                    and 0.80 <= aspect_ratio <= 1.25
                    and rect.y0 <= page.rect.height * 0.12
                )
                if not (is_header and (is_small_header_photo or is_large_vertical_portrait or is_tiny_header_avatar)):
                    continue
                padded = page.rect.__class__(rect.x0 - 1.5, rect.y0 - 1.5, rect.x1 + 1.5, rect.y1 + 1.5)
                key = tuple(round(value, 2) for value in padded)
                if key not in seen:
                    seen.add(key)
                    regions.append((page_index, padded, None))
    if not regions and len(document) > 0:
        for rect in _detect_faces_on_page(document[0]):
            key = tuple(round(value, 2) for value in rect)
            if key not in seen:
                seen.add(key)
                regions.append((0, rect, None))
    return regions


def _add_placeholder(page, rect, label: str) -> None:
    """Fit one ASCII placeholder inside its original region without wrapping it."""
    import pymupdf

    padding = 0.8
    available_width = max(1.0, rect.width - 2 * padding)
    available_height = max(1.0, rect.height - 2 * padding)
    label_width_at_one_point = pymupdf.get_text_length(label, fontname="helv", fontsize=1)
    width_limited_size = available_width / label_width_at_one_point if label_width_at_one_point else 9.0
    height_limited_size = available_height / 1.25
    # 2.5pt remains extractable while allowing [DOB] in narrow CV fields.
    font_size = max(2.5, min(9.0, width_limited_size, height_limited_size))
    target = pymupdf.Rect(rect.x0 + padding, rect.y0 + padding, rect.x1 - padding, rect.y1 - padding)
    inserted = page.insert_textbox(target, label, fontname="helv", fontsize=font_size, color=(0, 0, 0), align=0)
    if inserted < 0:
        # The source text is already permanently removed. This fallback keeps the
        # placeholder visible even for unusually short text boxes.
        baseline = min(page.rect.y1 - 0.5, rect.y0 + font_size)
        page.insert_text((rect.x0 + padding, baseline), label, fontname="helv", fontsize=font_size, color=(0, 0, 0))


def redact_pdf(
    source: Path,
    destination: Path,
    blocks: list[ExtractedBlock],
    ranges: list[tuple[ExtractedBlock, int, int]],
    detections: list[Detection],
    *,
    redact_embedded_images: bool = True,
    policy: object | None = None,
) -> PdfRedactionResult:
    """Create a new PDF with sensitive text removed from its underlying text layer."""
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - package is a project dependency
        raise PdfRedactionError("PDF_ENGINE_UNAVAILABLE") from exc

    document = pymupdf.open(source)
    try:
        regions, fallback_regions = _detection_regions(document, blocks, ranges, detections, policy=policy)
        image_regions = _image_regions(document) if redact_embedded_images else []
        # Only suppress text redaction if it is entirely contained inside an image region
        # (e.g. text on a badge or business card) and not a primary identifier like a name.
        # Merely touching or intersecting must NEVER discard text redactions.
        regions = [
            (page_index, rect, label)
            for page_index, rect, label in regions
            if not any(
                image_page == page_index and image_rect.contains(rect) and label != "[FULL_NAME]"
                for image_page, image_rect, _image_label in image_regions
            )
        ]
        regions.extend(image_regions)
        unique: dict[tuple[int, tuple[float, float, float, float]], tuple[object, str | None]] = {}
        for page_index, rect, label in regions:
            key = (page_index, tuple(round(value, 2) for value in rect))
            unique.setdefault(key, (rect, label))

        for (page_index, _), (rect, label) in unique.items():
            fill = (0.90, 0.90, 0.90) if label is None else (1, 1, 1)
            document[page_index].add_redact_annot(rect, fill=fill)
        for page in document:
            page.apply_redactions(images=2)
        for (page_index, _), (rect, label) in unique.items():
            page = document[page_index]
            if label is None:
                page.draw_rect(rect, color=(0.48, 0.48, 0.48), width=0.8, overlay=True)
            else:
                _add_placeholder(page, rect, label)

        destination.parent.mkdir(parents=True, exist_ok=True)
        # Sanitize metadata to prevent leaking candidate name or document author/title
        document.set_metadata({
            "author": "Anonymized",
            "title": "Anonymized CV",
            "subject": "",
            "keywords": "",
            "creator": "CV Anonymizer",
            "producer": "CV Anonymizer",
        })
        document.save(destination, garbage=4, deflate=True)
        return PdfRedactionResult(
            redacted_regions=len(unique),
            fallback_regions=fallback_regions,
            embedded_images_redacted=len(image_regions),
        )
    finally:
        document.close()


def verify_pdf_redaction(
    path: Path,
    source_text: str,
    detections: list[Detection],
    policy: object | None = None,
) -> bool:
    """Return false if a detected direct identifier remains more often than allowed.

    A city can legitimately occur in both the contact header and a work-history
    entry. If only the header occurrence was detected as PII, one identical
    value may remain in the PDF. Count the detected occurrences rather than
    rejecting every identical string left elsewhere in the document.
    """
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover
        raise PdfRedactionError("PDF_ENGINE_UNAVAILABLE") from exc
    document = pymupdf.open(path)
    try:
        output_text = normalize_text("\n".join(page.get_text() for page in document)).casefold()
    finally:
        document.close()
    normalized_source = normalize_text(source_text).casefold()
    required_removals: Counter[str] = Counter()
    for item in resolve_spans(detections):
        if item.entity_type not in SENSITIVE or not should_redact(item, policy):
            continue
        source_value = normalize_text(source_text[item.start:item.end]).casefold()
        if source_value:
            required_removals[source_value] += 1
    for source_value, removal_count in required_removals.items():
        source_count = normalized_source.count(source_value)
        output_count = output_text.count(source_value)
        # If an identical value exists in a non-sensitive context, it may stay.
        # Never allow more values in output than source occurrences not selected
        # for redaction.
        allowed_remaining = max(0, source_count - removal_count)
        if output_count > allowed_remaining:
            return False
    return True
