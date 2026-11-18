"""Compatibility entry point for the canonical CV contract.

The historic timeline-v2 shape is retired.  Callers retain this module name,
but it now returns and validates the sole privacy-safe contract.
"""

from __future__ import annotations

from typing import Any

from cv_extraction.schema import normalize_payload, validate_payload


def normalize_timeline_v2(
    payload: dict[str, Any], *, document_id: str | None = None, reader: str = "unknown"
) -> dict[str, Any]:
    result = normalize_payload(
        payload, document_id=str(document_id or payload.get("document_id") or "unknown")
    )
    result["extraction_metadata"]["reader"] = reader
    return result


def validate_timeline_v2(payload: object) -> list[str]:
    return ["payload_must_be_object"] if not isinstance(payload, dict) else validate_payload(payload)
