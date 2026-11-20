"""Stable imports for the numbered CV extraction stages."""

from __future__ import annotations

from ..stages.stage_01_coordinate_extraction.reader import extract as extract_coordinate_rules
from ..stages.stage_02_gemini_enrichment.enricher import (
    _merge_evidence as merge_evidence,
    enrich_payload,
)
from ..stages.stage_03_contract_validation.contract import (
    validate_canonical_payload,
)
from ..stages.stage_04_grid_zone_review.extractor import (
    extract_grid_zone_sections,
)

__all__ = [
    "extract_coordinate_rules",
    "enrich_payload",
    "merge_evidence",
    "validate_canonical_payload",
    "extract_grid_zone_sections",
]
