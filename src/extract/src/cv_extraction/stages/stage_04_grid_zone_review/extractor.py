"""Build section-text extraction evidence from labelled Grid-zone blocks."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from cv_extraction.review.rule_based import FIELD_ACTIONS


def extract_grid_zone_sections(document_id: str, blocks: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep text only from fields explicitly opened by a Grid-zone heading."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    excluded_blocks = 0
    for block in sorted(blocks, key=lambda item: (item["page"], item["bbox"]["y0"], item["bbox"]["x0"], item["id"])):
        field = str(block.get("field", "other"))
        if FIELD_ACTIONS.get(field) != "extract" or block.get("is_section_heading"):
            excluded_blocks += 1
            continue
        text = str(block.get("text", "")).strip()
        if text:
            grouped[field].append(block)

    sections: dict[str, dict[str, Any]] = {}
    for field, field_blocks in grouped.items():
        sections[field] = {
            "content": "\n".join(str(block["text"]).strip() for block in field_blocks),
            "pages": sorted({int(block["page"]) for block in field_blocks}),
            "block_ids": [int(block["id"]) for block in field_blocks],
            "grid_zone_ids": sorted({int(block["grid_zone_id"]) for block in field_blocks if block.get("grid_zone_id") is not None}),
            "grid_lane_ids": sorted({int(block["grid_lane_id"]) for block in field_blocks if block.get("grid_lane_id") is not None}),
            "status": "review_required",
        }

    return {
        "document_id": document_id,
        "reader": "grid_zone",
        "sections": sections,
        "excluded_block_count": excluded_blocks,
        "review_required": True,
    }
