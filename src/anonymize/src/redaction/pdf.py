from __future__ import annotations

from dataclasses import dataclass, field
import html
from pathlib import Path
from typing import Any
import tempfile

from ..models import Detection, ExtractedBlock
from ..normalize import normalize_text
from .text import (
    ACHIEVEMENT_ENTITY_TYPES,
    SAFE_ACHIEVEMENT_LABELS,
    SENSITIVE,
    get_placeholder,
    resolve_spans,
    should_redact,
)


class PdfRedactionError(ValueError):
    """Safe error code for a PDF that cannot be redacted reliably."""


@dataclass(frozen=True)
class PortraitRedactionInfo:
    page_index: int
    rect: tuple[float, float, float, float]
    shape: str
    confidence: float
    strategy: str
    risk_flags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PdfRedactionResult:
    redacted_regions: int
    fallback_regions: int
    embedded_images_redacted: int
    portrait_metadata: list[PortraitRedactionInfo] = field(default_factory=list)
    redaction_entries: list[dict[str, Any]] = field(default_factory=list)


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
        # A text-search rectangle is often rounded to the glyph outline.  A
        # redaction annotation must fully cover that outline or PyMuPDF can
        # retain a character at the edge of the matched phrase in the output
        # text layer.  Add a very small bounded margin before applying the
        # annotation.  This is deliberately limited to one point so adjacent
        # CV fields remain readable.
        for rect in found:
            matches.append(
                page.rect.__class__(
                    max(page.rect.x0, rect.x0 - 1.0),
                    max(page.rect.y0, rect.y0 - 0.75),
                    min(page.rect.x1, rect.x1 + 1.0),
                    min(page.rect.y1, rect.y1 + 0.75),
                )
            )
    return matches


def _detection_regions(
    document,
    blocks: list[ExtractedBlock],
    ranges: list[tuple[ExtractedBlock, int, int]],
    detections: list[Detection],
    policy: object | None = None,
):
    selected = [
        item for item in resolve_spans(detections, policy=policy)
        if item.entity_type in SENSITIVE and should_redact(item, policy)
    ]
    regions: list[tuple[int, object, str | None, str]] = []
    fallback_regions = 0
    emitted_safe_labels: set[str] = set()
    for item in selected:
        item_rects: list[tuple[int, object, str]] = []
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
                    if block.block_type == "ocr_vector_line" and local_start <= 4:
                        sub_x0 = x0
                    else:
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
            item_rects.extend((page_index, rect, phrase) for rect in rects)

        if not item_rects:
            continue

        if item.entity_type in ACHIEVEMENT_ENTITY_TYPES or item.replacement is not None:
            combined_phrase = " ".join(p for _, _, p in item_rects if p)
            label = get_placeholder(item.entity_type, combined_phrase, item.replacement)
            if item.entity_type in ACHIEVEMENT_ENTITY_TYPES:
                if label in emitted_safe_labels:
                    label = ""
                elif label:
                    emitted_safe_labels.add(label)
            if label:
                # Place the safe label once on the first adequately wide rect (or widest rect)
                # while blank-redacting all remaining rects of this multi-line/multi-block entry.
                label_idx = next(
                    (idx for idx, (_, r, _) in enumerate(item_rects) if r.width >= 120.0),
                    max(range(len(item_rects)), key=lambda idx: item_rects[idx][1].width),
                )
            else:
                label_idx = -1
            for idx, (page_index, rect, _phrase) in enumerate(item_rects):
                regions.append((page_index, rect, label if idx == label_idx else "", item.entity_type))
        else:
            for page_index, rect, phrase in item_rects:
                label = get_placeholder(item.entity_type, phrase)
                regions.append((page_index, rect, label, item.entity_type))
    return regions, fallback_regions


def _has_face_in_pixmap(pix) -> bool:
    """Detect if an image pixmap contains a human face using OpenCV cascades."""
    try:
        import cv2
        import numpy as np
        import pymupdf

        if pix.width < 24 or pix.height < 24:
            return False

        if pix.colorspace != pymupdf.csRGB:
            try:
                rgb_pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            except Exception:
                rgb_pix = pix
        else:
            rgb_pix = pix

        img = np.frombuffer(rgb_pix.samples, dtype=np.uint8).reshape((rgb_pix.height, rgb_pix.width, rgb_pix.n))
        if rgb_pix.n == 4:
            gray = cv2.cvtColor(img, cv2.COLOR_RGBA2GRAY)
        elif rgb_pix.n == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        else:
            gray = img

        cascades = [
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml",
            cv2.data.haarcascades + "haarcascade_frontalface_alt.xml",
            cv2.data.haarcascades + "haarcascade_profileface.xml",
        ]
        for c_path in cascades:
            classifier = cv2.CascadeClassifier(c_path)
            faces = classifier.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(20, 20))
            if len(faces) > 0:
                return True
        return False
    except Exception:
        return False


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

        cascades = [
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml",
            cv2.data.haarcascades + "haarcascade_frontalface_alt.xml",
            cv2.data.haarcascades + "haarcascade_profileface.xml",
        ]
        faces = []
        for c_path in cascades:
            classifier = cv2.CascadeClassifier(c_path)
            detected = classifier.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(40, 40))
            if len(detected) > 0:
                faces.extend(detected)

        rects = []
        sx = page.rect.width / pix.width
        sy = page.rect.height / pix.height

        for (x, y, w, h) in faces:
            center_y = page.rect.y0 + (y + h / 2) * sy
            if center_y > page.rect.y0 + page.rect.height * 0.45:
                continue
            # Expand face box in pixel space: 10% on 4 sides, and 15% on top
            x0_pix = max(0, x - int(w * 0.10))
            y0_pix = max(0, y - int(h * 0.15))
            x1_pix = min(pix.width, x + w + int(w * 0.10))
            y1_pix = min(pix.height, y + h + int(h * 0.10))

            px0 = max(page.rect.x0, page.rect.x0 + x0_pix * sx)
            py0 = max(page.rect.y0, page.rect.y0 + y0_pix * sy)
            px1 = min(page.rect.x1, page.rect.x0 + x1_pix * sx)
            py1 = min(page.rect.y1, page.rect.y0 + y1_pix * sy)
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


def classify_and_mask_portrait(
    page,
    rect,
    zoom: float = 2.0,
) -> tuple[str, float, bytes | None, list[str]]:
    """Classify visible portrait frame shape (circle, rounded_rect, rect) and produce a redacted crop.

    Uses OpenCV contour and circle analysis to permanently redact only the actual portrait frame,
    preserving outer backgrounds and preventing overlap with adjacent text.
    """
    try:
        import cv2
        import numpy as np
        import pymupdf
    except ImportError:
        return "rectangle", 0.5, None, ["PORTRAIT_SHAPE_UNCERTAIN"]

    risk_flags: list[str] = []
    mat = pymupdf.Matrix(zoom, zoom)
    try:
        pix = page.get_pixmap(matrix=mat, clip=rect)
    except Exception:
        return "rectangle", 0.5, None, ["PORTRAIT_SHAPE_UNCERTAIN"]

    if pix.width < 4 or pix.height < 4:
        return "rectangle", 0.5, None, ["PORTRAIT_SHAPE_UNCERTAIN"]

    raw_img = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.width, pix.n))
    h, w = pix.height, pix.width
    has_alpha = (pix.n == 4)

    fill_color = (224, 224, 224) if pix.n == 3 else (224, 224, 224, 255)
    border_color = (122, 122, 122) if pix.n == 3 else (122, 122, 122, 255)
    border_width = max(1, int(zoom * 0.75))

    shape = "rectangle"
    confidence = 0.85
    circle_center = (w // 2, h // 2)
    circle_radius = min(w, h) // 2
    corner_radius = 0

    if has_alpha:
        alpha = raw_img[:, :, 3]
        corner_pixels = [int(alpha[0, 0]), int(alpha[0, -1]), int(alpha[-1, 0]), int(alpha[-1, -1])]
        center_pixel = int(alpha[h // 2, w // 2])
        if sum(corner_pixels) / 4.0 < 64 and center_pixel > 192:
            mask = (alpha > 96).astype(np.uint8) * 255
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                cnt = max(contours, key=cv2.contourArea)
                area = cv2.contourArea(cnt)
                perimeter = cv2.arcLength(cnt, True)
                if perimeter > 0:
                    circularity = 4 * np.pi * area / (perimeter * perimeter)
                    bx, by, bw, bh = cv2.boundingRect(cnt)
                    aspect = bw / float(bh) if bh > 0 else 0
                    if circularity >= 0.78 and 0.82 <= aspect <= 1.22:
                        shape = "circle"
                        confidence = 0.96
                        (cx, cy), r = cv2.minEnclosingCircle(cnt)
                        circle_center = (int(cx), int(cy))
                        circle_radius = int(r)
                    elif area / float(bw * bh) < 0.96:
                        shape = "rounded_rectangle"
                        confidence = 0.90
                        corner_radius = int(min(bw, bh) * 0.18)
                    else:
                        shape = "rectangle"
                        confidence = 0.95

    if shape == "rectangle" and not has_alpha:
        rgb = raw_img[:, :, :3]
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        min_r = int(min(w, h) * 0.35)
        max_r = int(min(w, h) * 0.55)
        circles = cv2.HoughCircles(
            gray, cv2.HOUGH_GRADIENT, dp=1.2, minDist=min(w, h) * 0.5,
            param1=50, param2=32, minRadius=min_r, maxRadius=max_r
        )
        if circles is not None and len(circles) > 0:
            c = circles[0][0]
            cx, cy, r = int(c[0]), int(c[1]), int(c[2])
            if abs(cx - w / 2) <= w * 0.18 and abs(cy - h / 2) <= h * 0.18:
                corner_box_size = max(2, int(min(w, h) * 0.10))
                corners = [
                    gray[0:corner_box_size, 0:corner_box_size],
                    gray[0:corner_box_size, w - corner_box_size:w],
                    gray[h - corner_box_size:h, 0:corner_box_size],
                    gray[h - corner_box_size:h, w - corner_box_size:w],
                ]
                corner_stds = [float(np.std(c_mat)) for c_mat in corners]
                if sum(corner_stds) / 4.0 < 30.0:
                    shape = "circle"
                    confidence = 0.90
                    circle_center = (cx, cy)
                    circle_radius = r

        if shape == "rectangle":
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            thresh = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 11, 2)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                cnt = max(contours, key=cv2.contourArea)
                area = cv2.contourArea(cnt)
                peri = cv2.arcLength(cnt, True)
                if peri > 0:
                    circ = 4 * np.pi * area / (peri * peri)
                    bx, by, bw, bh = cv2.boundingRect(cnt)
                    aspect = bw / float(bh) if bh > 0 else 0
                    if circ >= 0.80 and 0.85 <= aspect <= 1.18 and area >= (w * h * 0.35):
                        shape = "circle"
                        confidence = 0.88
                        (cx, cy), r = cv2.minEnclosingCircle(cnt)
                        circle_center = (int(cx), int(cy))
                        circle_radius = int(r)
                    elif 0.80 <= area / float(bw * bh) < 0.95 and area >= (w * h * 0.50):
                        shape = "rounded_rectangle"
                        confidence = 0.85
                        corner_radius = int(min(bw, bh) * 0.15)

    if confidence < 0.70:
        shape = "rectangle"
        risk_flags.append("PORTRAIT_SHAPE_UNCERTAIN")

    redacted_crop = raw_img.copy()
    if shape == "circle":
        cv2.circle(redacted_crop, circle_center, circle_radius, fill_color, -1)
        cv2.circle(redacted_crop, circle_center, circle_radius, border_color, border_width)
    elif shape == "rounded_rectangle":
        r_box = corner_radius if corner_radius > 0 else int(min(w, h) * 0.15)
        cv2.rectangle(redacted_crop, (r_box, 0), (w - r_box, h), fill_color, -1)
        cv2.rectangle(redacted_crop, (0, r_box), (w, h - r_box), fill_color, -1)
        cv2.circle(redacted_crop, (r_box, r_box), r_box, fill_color, -1)
        cv2.circle(redacted_crop, (w - r_box, r_box), r_box, fill_color, -1)
        cv2.circle(redacted_crop, (r_box, h - r_box), r_box, fill_color, -1)
        cv2.circle(redacted_crop, (w - r_box, h - r_box), r_box, fill_color, -1)
        cv2.line(redacted_crop, (r_box, 0), (w - r_box, 0), border_color, border_width)
        cv2.line(redacted_crop, (r_box, h - 1), (w - r_box, h - 1), border_color, border_width)
        cv2.line(redacted_crop, (0, r_box), (0, h - r_box), border_color, border_width)
        cv2.line(redacted_crop, (w - 1, r_box), (w - 1, h - r_box), border_color, border_width)
    else:  # rectangle
        cv2.rectangle(redacted_crop, (0, 0), (w, h), fill_color, -1)
        cv2.rectangle(redacted_crop, (0, 0), (w, h), border_color, border_width)

    if pix.n == 3:
        bgr_crop = cv2.cvtColor(redacted_crop, cv2.COLOR_RGB2BGR)
    elif pix.n == 4:
        bgr_crop = cv2.cvtColor(redacted_crop, cv2.COLOR_RGBA2BGRA)
    else:
        bgr_crop = redacted_crop

    _, png_bytes = cv2.imencode(".png", bgr_crop)
    return shape, confidence, png_bytes.tobytes(), risk_flags


def _image_regions(document) -> list[tuple[int, object, None]]:
    """Return portrait-like images; skip backgrounds and non-face content illustrations."""
    import pymupdf

    regions: list[tuple[int, object, None]] = []
    seen: set[tuple[int, tuple[float, float, float, float]]] = set()

    for page_index, page in enumerate(document):
        page_area = page.rect.width * page.rect.height
        for image in page.get_images(full=True):
            xref = image[0]
            for rect in page.get_image_rects(xref):
                relative_area = (rect.width * rect.height) / page_area if page_area else 1.0
                aspect_ratio = rect.width / rect.height if rect.height else 0.0

                # Skip full-page background images
                if relative_area >= 0.50:
                    continue

                # Skip obvious horizontal divider lines or ultra-wide banners
                if aspect_ratio >= 3.0 or aspect_ratio <= 0.20:
                    continue

                # Strategy 1: Direct face detection on the embedded image pixmap
                # Detects human faces anywhere on any page, regardless of layout or dimensions
                has_face = False
                try:
                    pix = pymupdf.Pixmap(document, xref)
                    has_face = _has_face_in_pixmap(pix)
                except Exception:
                    pass

                if has_face:
                    exact_rect = page.rect.__class__(rect.x0, rect.y0, rect.x1, rect.y1)
                    key = (page_index, tuple(round(value, 2) for value in exact_rect))
                    if key not in seen:
                        seen.add(key)
                        regions.append((page_index, exact_rect, None))
                    continue

                # Strategy 2: First-page header layout avatar fallback
                # Protects against low-contrast or artistic portraits where cascades may fail
                if page_index == 0:
                    is_header = rect.y0 <= page.rect.height * 0.45
                    is_small_header_photo = 0.002 <= relative_area <= 0.06 and 0.45 <= aspect_ratio <= 1.35
                    is_large_vertical_portrait = 0.06 < relative_area <= 0.16 and 0.45 <= aspect_ratio <= 0.85
                    is_tiny_avatar = (
                        0.0003 <= relative_area < 0.002
                        and 0.80 <= aspect_ratio <= 1.25
                        and rect.y0 <= page.rect.height * 0.12
                    )
                    if is_header and (is_small_header_photo or is_large_vertical_portrait or is_tiny_avatar):
                        exact_rect = page.rect.__class__(rect.x0, rect.y0, rect.x1, rect.y1)
                        key = (page_index, tuple(round(value, 2) for value in exact_rect))
                        if key not in seen:
                            seen.add(key)
                            regions.append((page_index, exact_rect, None))

    # Fallback for scanned/raster pages where images are not individually embedded
    if not regions and len(document) > 0:
        for page_idx, page in enumerate(document):
            for rect in _detect_faces_on_page(page):
                key = (page_idx, tuple(round(value, 2) for value in rect))
                if key not in seen:
                    seen.add(key)
                    regions.append((page_idx, rect, None))

    return regions


def _add_placeholder(page, rect, label: str) -> None:
    """Fit one placeholder or Unicode safe label inside its original region."""
    import pymupdf

    if not label:
        return
    padding = 0.8
    available_width = max(1.0, rect.width - 2 * padding)
    available_height = max(1.0, rect.height - 2 * padding)
    if not label.isascii():
        # Base-14 Helvetica corrupts Vietnamese diacritics; insert_htmlbox uses MuPDF's
        # built-in Unicode CID fonts so diacritics stay visually clear and extractable.
        target_y1 = min(page.rect.y1 - 0.5, max(rect.y1 - padding, rect.y0 + 11.0))
        target_x1 = min(page.rect.x1 - 0.5, max(rect.x1 - padding, rect.x0 + 120.0))
        target = pymupdf.Rect(rect.x0 + padding, rect.y0 + padding, target_x1, target_y1)
        font_size = max(6.5, min(9.5, available_height * 0.78))
        escaped = html.escape(label)
        markup = (
            f'<div style="font-family:sans-serif;font-size:{font_size:.1f}pt;'
            f'line-height:1.1;margin:0;padding:0;color:#000;white-space:nowrap;">'
            f"{escaped}</div>"
        )
        page.insert_htmlbox(target, markup)
        return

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

        image_mask_data: dict[tuple[int, tuple[float, float, float, float]], tuple[str, float, bytes | None, list[str]]] = {}
        portrait_metadata: list[PortraitRedactionInfo] = []
        for page_index, rect, _ in image_regions:
            key = (page_index, tuple(round(value, 2) for value in rect))
            shape, conf, png_bytes, flags = classify_and_mask_portrait(document[page_index], rect)
            image_mask_data[key] = (shape, conf, png_bytes, flags)
            portrait_metadata.append(
                PortraitRedactionInfo(
                    page_index=page_index,
                    rect=tuple(round(v, 2) for v in rect),
                    shape=shape,
                    confidence=conf,
                    strategy="reinsert_redacted_crop" if png_bytes else "exact_rectangle",
                    risk_flags=flags,
                )
            )

        # Only suppress text redaction if it is entirely contained inside an image region
        # (e.g. text on a badge or business card) and not a primary identifier like a name.
        # Merely touching or intersecting must NEVER discard text redactions.
        regions = [
            (page_index, rect, label, entity_type)
            for page_index, rect, label, entity_type in regions
            if not any(
                image_page == page_index and image_rect.contains(rect) and label != "[FULL_NAME]"
                for image_page, image_rect, _image_label in image_regions
            )
        ]
        regions.extend((page_index, rect, None, "PORTRAIT_IMAGE") for page_index, rect, _ in image_regions)
        # Redact and strip clickable PDF hyperlink annotations (social, contact, DOI/academic, awards)
        import re
        from ..detectors.organization_guard import is_public_domain
        social_uri_re = re.compile(
            r"(?:github\.com|gitlab\.com|linkedin\.com|facebook\.com|fb\.com|instagram\.com|"
            r"twitter\.com|x\.com|behance\.net|dribbble\.com|t\.me|zalo\.me|medium\.com|"
            r"stackoverflow\.com/users|hub\.docker\.com/(?:u|r)|kaggle\.com|leetcode\.com|hackerrank\.com|linktr\.ee|"
            r"github\.io|vercel\.app|netlify\.app|onrender\.com|"
            r"drive\.google\.com/(?:file/d|drive/folders)|docs\.google\.com/(?:document|spreadsheets|presentation)/d|"
            r"coursera\.org/(?:share|account/accomplishments/verify|verify)|"
            r"udemy\.com/certificate|verified\.sertifier\.com/[a-z]{2}/verify|"
            r"university\.atlassian\.com/student/award|figma\.com/(?:file|design|proto))",
            re.IGNORECASE,
        )
        academic_uri_re = re.compile(
            r"(?:(?:dx\.)?doi\.org/10\.\d{4,9}/|arxiv\.org/(?:abs|pdf)/|"
            r"ieeexplore\.ieee\.org/|dl\.acm\.org/doi/|link\.springer\.com/|"
            r"sciencedirect\.com/science/article/|aclanthology\.org/|openreview\.net/forum|"
            r"pubmed\.ncbi\.nlm\.nih\.gov/|researchgate\.net/publication/|"
            r"scholar\.google\.[a-z.]+/|orcid\.org/\d{4}-\d{4}-\d{4}-[\dX]{4}|ssrn\.com/abstract)",
            re.IGNORECASE,
        )
        for page_index, page in enumerate(document):
            # Remove non-redaction PDF annotations (comments, notes, popups, attachments, highlights)
            # so original titles, authors, awards, or PII cannot survive in annotation metadata.
            for annot in list(page.annots() or []):
                annot_type = annot.type[1] if isinstance(annot.type, tuple) and len(annot.type) > 1 else ""
                if annot_type != "Redact":
                    page.delete_annot(annot)
            page_height = float(page.rect.height or 0.0)
            for link in list(page.get_links()):
                uri = str(link.get("uri") or "").strip()
                link_rect = link.get("from")
                if not uri or link_rect is None:
                    continue
                low_uri = uri.casefold()
                link_label: str | None = None
                link_entity = "PERSONAL_URL"
                if low_uri.startswith("mailto:"):
                    link_label = "[EMAIL]"
                    link_entity = "EMAIL"
                elif low_uri.startswith("tel:"):
                    link_label = "[+84_PHONE]"
                    link_entity = "PHONE"
                elif academic_uri_re.search(uri):
                    link_label = ""
                    link_entity = "PUBLICATION"
                elif social_uri_re.search(uri):
                    link_label = "[PROFILE_URL]"
                elif (
                    low_uri.startswith(("http://", "https://"))
                    and page_index == 0
                    and page_height > 0
                    and link_rect.y0 < page_height * 0.35
                    and not is_public_domain(uri)
                ):
                    link_label = "[PROFILE_URL]"
                if link_label is not None:
                    clip_txt = (page.get_text("text", clip=link_rect) or "").strip()
                    already_covered = any(
                        r_page == page_index and _intersects(r_rect, link_rect)
                        for r_page, r_rect, _, _ in regions
                    )
                    # Only draw visual redaction over the link box when the visible text looks like a URL,
                    # email, handle, or short contact token (not a broad project title paragraph).
                    if not already_covered and (link_entity == "PUBLICATION" or len(clip_txt.split()) <= 4):
                        regions.append((page_index, link_rect, link_label, link_entity))
                    # Always strip the clickable URI annotation so no link can be clicked or hovered.
                    page.delete_link(link)
                elif low_uri.startswith(("http://", "https://")) and not is_public_domain(uri):
                    page.delete_link(link)
                elif any(
                    r_page == page_index and _intersects(r_rect, link_rect)
                    for r_page, r_rect, _, _ in regions
                ):
                    page.delete_link(link)

        unique: dict[tuple[int, tuple[float, float, float, float]], tuple[object, str | None, str]] = {}
        for page_index, rect, label, entity_type in regions:
            key = (page_index, tuple(round(value, 2) for value in rect))
            if key not in unique:
                unique[key] = (rect, label, entity_type)
            elif unique[key][1] == "" and label:
                # Preserve non-empty safe label if an earlier deduplicated span shared the exact rect.
                unique[key] = (rect, label, entity_type)

        for (page_index, _), (rect, _label, _entity_type) in unique.items():
            fill = (1, 1, 1)
            document[page_index].add_redact_annot(rect, fill=fill)
        for page in document:
            page.apply_redactions(images=2)
        for (page_index, coords), (rect, label, _entity_type) in unique.items():
            page = document[page_index]
            if label is None:
                mask_info = image_mask_data.get((page_index, coords))
                png_bytes = mask_info[2] if mask_info else None
                if png_bytes:
                    page.insert_image(rect, stream=png_bytes, overlay=True)
                else:
                    page.draw_rect(rect, color=(0.48, 0.48, 0.48), fill=(0.90, 0.90, 0.90), width=0.8, overlay=True)
            elif label:
                _add_placeholder(page, rect, label)

        redaction_entries: list[dict[str, Any]] = []
        for (page_index, coords), (rect, label, entity_type) in unique.items():
            if label is None:
                mask_info = image_mask_data.get((page_index, coords))
                shape = mask_info[0] if mask_info else "rectangle"
                conf = mask_info[1] if mask_info else 0.85
                strat = "reinsert_redacted_crop" if (mask_info and mask_info[2]) else "exact_rectangle"
                flags = mask_info[3] if mask_info else []
                redaction_entries.append({
                    "page": page_index + 1,
                    "entity_type": "PORTRAIT_IMAGE",
                    "detector_source": "frame_aware_portrait_masker",
                    "confidence": conf,
                    "redaction_geometry": {"bbox": list(coords), "shape": shape},
                    "image_masking_strategy": strat,
                    "risk_flags": flags,
                    "reviewer_verdict": "accepted" if not flags else "image_shape_error",
                })
            else:
                redaction_entries.append({
                    "page": page_index + 1,
                    "entity_type": entity_type or label.strip("[]"),
                    "detector_source": "pdf_text_redactor",
                    "confidence": 0.90,
                    "redaction_geometry": {"bbox": list(coords), "shape": "rectangle"},
                    "image_masking_strategy": None,
                    "risk_flags": [],
                    "reviewer_verdict": "accepted",
                })

        destination.parent.mkdir(parents=True, exist_ok=True)
        # Sanitize both PDF Info and XMP XML metadata to prevent leaking candidate/title/award details.
        document.set_metadata({
            "author": "Anonymized",
            "title": "Anonymized CV",
            "subject": "",
            "keywords": "",
            "creator": "CV Anonymizer",
            "producer": "CV Anonymizer",
        })
        document.del_xml_metadata()
        document.save(destination, garbage=4, deflate=True)
        return PdfRedactionResult(
            redacted_regions=len(unique),
            fallback_regions=fallback_regions,
            embedded_images_redacted=len(image_regions),
            portrait_metadata=portrait_metadata,
            redaction_entries=redaction_entries,
        )
    finally:
        document.close()


def repair_residual_text_layer(
    pdf_path: Path,
    original_source_text: str,
    detections: list[Detection],
    *,
    policy: object | None = None,
) -> int:
    """Remove detected values that remain after a PDF save/reopen cycle.

    This is a fail-closed repair pass, used only after post-redaction
    verification reports residual direct PII.  It never scans for or stores
    new source text: it uses only the values already detected in the source
    document and writes no value to logs or audit data.
    """
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - package dependency
        raise PdfRedactionError("PDF_ENGINE_UNAVAILABLE") from exc

    selected = [
        item
        for item in resolve_spans(detections, policy=policy)
        if item.entity_type in SENSITIVE and should_redact(item, policy)
    ]
    if not pdf_path.is_file():
        return 0

    document = pymupdf.open(pdf_path)
    repairs: dict[tuple[int, tuple[float, float, float, float]], tuple[object, str]] = {}
    try:
        output_text = "\n".join(page.get_text() for page in document)
        emitted_safe_labels = {lbl for lbl in SAFE_ACHIEVEMENT_LABELS if lbl in output_text}
        for item in selected:
            value = original_source_text[item.start:item.end].strip()
            if not value or (value.startswith("[") and value.endswith("]")):
                continue
            label = get_placeholder(item.entity_type, value, item.replacement)
            if item.entity_type in ACHIEVEMENT_ENTITY_TYPES:
                if label in emitted_safe_labels:
                    label = ""
                elif label:
                    emitted_safe_labels.add(label)
            first_hit = True
            for page_index, page in enumerate(document):
                for rect in _rectangles_for_detection(page, value, None):
                    key = (page_index, tuple(round(coordinate, 2) for coordinate in rect))
                    rep_for_rect = label if (first_hit or item.entity_type not in ACHIEVEMENT_ENTITY_TYPES) else ""
                    repairs.setdefault(key, (rect, rep_for_rect))
                    first_hit = False

        # Re-run the direct-format detector against the temporary output.  A
        # PDF writer can split or duplicate a URL text run during saving, so a
        # source-bound phrase search alone may not locate the surviving run.
        # The values stay in-memory only and are immediately removed.
        from ..detectors.regex_rules import RegexDetector

        for item in RegexDetector().detect(output_text):
            if item.entity_type not in {"EMAIL", "PHONE", "PERSONAL_URL", "NATIONAL_ID", "PASSPORT"}:
                continue
            value = output_text[item.start:item.end].strip()
            if not value:
                continue
            label = get_placeholder(item.entity_type, value)
            for page_index, page in enumerate(document):
                for rect in _rectangles_for_detection(page, value, None):
                    key = (page_index, tuple(round(coordinate, 2) for coordinate in rect))
                    repairs.setdefault(key, (rect, label))

        if not repairs:
            return 0

        for (page_index, _), (rect, _label) in repairs.items():
            document[page_index].add_redact_annot(rect, fill=(1, 1, 1))
        for page in document:
            page.apply_redactions(images=2)
        for (page_index, _), (rect, label) in repairs.items():
            if label:
                _add_placeholder(document[page_index], rect, label)
        document.del_xml_metadata()

        with tempfile.NamedTemporaryFile(
            dir=pdf_path.parent,
            prefix=f".{pdf_path.stem}.repair-",
            suffix=".pdf",
            delete=False,
        ) as handle:
            repaired_path = Path(handle.name)
        try:
            document.save(repaired_path, garbage=4, deflate=True)
        finally:
            document.close()
        repaired_path.replace(pdf_path)
        return len(repairs)
    except Exception:
        if not document.is_closed:
            document.close()
        raise


def flatten_pdf_with_safe_text_layer(pdf_path: Path, safe_text: str) -> None:
    """Rasterize a redacted PDF and attach only its already-redacted text.

    Some producer-generated PDF form objects retain selectable text even after
    an otherwise valid redaction annotation.  Flattening is the final local
    fallback: rendered redacted pixels are copied to a fresh PDF and the old
    text objects are discarded.  The invisible text layer contains only the
    caller-supplied, already-redacted text so later extraction remains useful.
    """
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - package dependency
        raise PdfRedactionError("PDF_ENGINE_UNAVAILABLE") from exc

    source = pymupdf.open(pdf_path)
    flattened = pymupdf.open()
    try:
        for source_page in source:
            page = flattened.new_page(width=source_page.rect.width, height=source_page.rect.height)
            pixmap = source_page.get_pixmap(dpi=180, alpha=False)
            page.insert_image(page.rect, pixmap=pixmap)
        # Windows does not allow the target file to be replaced while its
        # source handle is still open.
        source.close()
        if len(flattened):
            if safe_text.isascii():
                # Render mode 3 keeps this safe text searchable but invisible.
                flattened[0].insert_text(
                    (1, 1),
                    safe_text,
                    fontname="helv",
                    fontsize=1,
                    render_mode=3,
                    color=(1, 1, 1),
                )
            else:
                lines_html = "<br>".join(html.escape(ln) for ln in safe_text.splitlines())
                flattened[0].insert_htmlbox(
                    pymupdf.Rect(1, 1, flattened[0].rect.width - 1, flattened[0].rect.height - 1),
                    f'<div style="font-family:sans-serif;font-size:1pt;line-height:1.1;opacity:0;">{lines_html}</div>',
                )
        flattened.set_metadata({
            "author": "Anonymized",
            "title": "Anonymized CV",
            "subject": "",
            "keywords": "",
            "creator": "CV Anonymizer",
            "producer": "CV Anonymizer",
        })
        flattened.del_xml_metadata()
        with tempfile.NamedTemporaryFile(
            dir=pdf_path.parent,
            prefix=f".{pdf_path.stem}.flattened-",
            suffix=".pdf",
            delete=False,
        ) as handle:
            flattened_path = Path(handle.name)
        try:
            flattened.save(flattened_path, garbage=4, deflate=True)
        finally:
            flattened.close()
        flattened_path.replace(pdf_path)
    except Exception:
        if not flattened.is_closed:
            flattened.close()
        raise
    finally:
        if not source.is_closed:
            source.close()


def verify_pdf_redaction(
    path: Path,
    source_text: str,
    detections: list[Detection],
    policy: object | None = None,
    portrait_metadata: list | None = None,
) -> bool:
    """Return false if post-redaction verification fails or any residual direct PII is detected."""
    from ..verification import verify_post_redaction
    from ..models import Status

    res = verify_post_redaction(
        path,
        source_text,
        detections,
        portrait_metadata=portrait_metadata,
        policy=policy,  # type: ignore[arg-type]
    )
    return res.status != Status.BLOCKED
