from __future__ import annotations

from .redaction.pdf import (
    PdfRedactionError,
    PdfRedactionResult,
    PortraitRedactionInfo,
    classify_and_mask_portrait,
    redact_pdf,
    verify_pdf_redaction,
    _detection_regions,
    _rectangles_for_detection,
    _intersects,
    _image_regions,
    _add_placeholder,
    _detect_faces_on_page,
    _has_face_in_pixmap,
)

__all__ = [
    "PdfRedactionError",
    "PdfRedactionResult",
    "PortraitRedactionInfo",
    "classify_and_mask_portrait",
    "redact_pdf",
    "verify_pdf_redaction",
    "_detection_regions",
    "_rectangles_for_detection",
    "_intersects",
    "_image_regions",
    "_add_placeholder",
    "_detect_faces_on_page",
    "_has_face_in_pixmap",
]
