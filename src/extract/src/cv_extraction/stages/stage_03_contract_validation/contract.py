"""Canonical validation boundary shared by the extraction stages."""

from __future__ import annotations

from typing import Any

from cv_extraction.contract.schema import normalize_payload, preserve_placeholders, validate_payload


def validate_canonical_payload(
    payload: dict[str, Any], *, source_text: str, document_id: str, reader: str
) -> dict[str, Any]:
    """Normalize and validate a payload before it becomes scoring input."""
    canonical = normalize_payload(payload, document_id=document_id)
    canonical = preserve_placeholders(canonical, source_text)
    errors = validate_payload(canonical, source_text)
    if errors:
        raise ValueError(f"INVALID_EXTRACTION: {'; '.join(errors)}")
    canonical["extraction_metadata"]["reader"] = reader
    return canonical
