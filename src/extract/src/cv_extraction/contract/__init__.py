"""Canonical CV JSON contract: normalization and validation."""

from .schema import normalize_payload, preserve_placeholders, validate_payload

__all__ = ["normalize_payload", "preserve_placeholders", "validate_payload"]
