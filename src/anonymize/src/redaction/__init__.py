from __future__ import annotations

from .pdf import (
    PdfRedactionError,
    PdfRedactionResult,
    PortraitRedactionInfo,
    classify_and_mask_portrait,
    flatten_pdf_with_safe_text_layer,
    redact_pdf,
    repair_residual_text_layer,
    verify_pdf_redaction,
    _detect_faces_on_page,
    _has_face_in_pixmap,
)
from .text import (
    DIRECT,
    INDIRECT,
    PLACEHOLDERS,
    PRIORITY,
    SENSITIVE,
    get_placeholder,
    redact,
    resolve_spans,
    should_redact,
    _is_standalone_city,
)

__all__ = [
    "PdfRedactionError",
    "PdfRedactionResult",
    "PortraitRedactionInfo",
    "classify_and_mask_portrait",
    "flatten_pdf_with_safe_text_layer",
    "redact_pdf",
    "repair_residual_text_layer",
    "verify_pdf_redaction",
    "_detect_faces_on_page",
    "_has_face_in_pixmap",
    "DIRECT",
    "INDIRECT",
    "PLACEHOLDERS",
    "PRIORITY",
    "SENSITIVE",
    "get_placeholder",
    "redact",
    "resolve_spans",
    "should_redact",
    "_is_standalone_city",
]
