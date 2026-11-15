"""Canonical validation boundary shared by the extraction stages."""

from __future__ import annotations

from typing import Any

from cv_extraction.schema import normalize_payload, preserve_placeholders, validate_payload
from cv_extraction.timeline_v2 import normalize_timeline_v2, validate_timeline_v2


def validate_canonical_payload(
    payload: dict[str, Any], *, source_text: str, document_id: str, reader: str
) -> dict[str, Any]:
    """Normalize and validate a payload before it becomes scoring input."""
    canonical = normalize_payload(payload, document_id=document_id)
    canonical = preserve_placeholders(canonical, source_text)
    errors = validate_payload(canonical, source_text)
    if errors:
        raise ValueError(f"INVALID_EXTRACTION: {'; '.join(errors)}")
    canonical = normalize_timeline_v2(canonical, document_id=document_id, reader=reader)
    timeline_errors = validate_timeline_v2(canonical)
    if timeline_errors:
        raise ValueError(f"INVALID_TIMELINE_V2: {'; '.join(timeline_errors)}")
    return canonical
