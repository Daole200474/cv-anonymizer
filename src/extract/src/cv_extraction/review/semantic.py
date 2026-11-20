"""Map anonymized PDF text into Paddle layout regions, then CV fields."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from collections import defaultdict
from statistics import median
from pathlib import Path
from typing import Any

import pymupdf

from ..pipeline.document import (
    SectionClassifier,
    _heading_norm,
    classify_mixed_experience_project_entry,
    route_experience_project_section,
)
from .rule_based import FIELD_ACTIONS, FIELD_LABELS, _column_for, _column_starts, _is_clear_unknown_heading, _overlay_html, _page_fragments, _union


_DATE_RANGE_RE = re.compile(
    r"\b(?:0?[1-9]|1[0-2])[/-]\d{4}\s*(?:-|–|—|to)\s*(?:(?:0?[1-9]|1[0-2])[/-]\d{4}|present|current|nay|hiện tại)\b",
    re.IGNORECASE,
)
_DATE_NEARBY_RE = re.compile(
    r"\b(?:(?:0?[1-9]|1[0-2])[/-]\d{4}|(?:19|20)\d{2})(?:\s*(?:-|–|—|to)\s*(?:(?:0?[1-9]|1[0-2])[/-]\d{4}|(?:19|20)\d{2}|present|current|nay|hiện tại))?\b",
    re.IGNORECASE,
)


# These aliases belong only to the experimental review overlay.  Keeping them
# here avoids changing the canonical extractor while the review is evaluated.
_GRID_HEADING_ALIASES = {
    "summary": {"career", "career profile", "professional profile", "gioi thieu"},
    "education": {"school", "truong hoc", "academic background"},
    "skills": {"technical skill", "technical skills", "technical expertise", "competency"},
    "experience": {"employment history", "work history"},
}


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _scale_rect(rect: pymupdf.Rect, scale: float) -> dict[str, float]:
    return {
        "x0": round(rect.x0 * scale, 2),
        "y0": round(rect.y0 * scale, 2),
        "x1": round(rect.x1 * scale, 2),
        "y1": round(rect.y1 * scale, 2),
    }


def _page_font_hints(page: pymupdf.Page, scale: float) -> list[dict[str, Any]]:
    """Return local visual evidence for distinguishing headings from labels."""
    spans: list[dict[str, Any]] = []
    for raw_block in page.get_text("dict").get("blocks", []):
        if raw_block.get("type") != 0:
            continue
        for raw_line in raw_block.get("lines", []):
            line_spans = [span for span in raw_line.get("spans", []) if str(span.get("text", "")).strip()]
            if not line_spans:
                continue
            rects = [pymupdf.Rect(span["bbox"]) for span in line_spans]
            rect = pymupdf.Rect(
                min(item.x0 for item in rects), min(item.y0 for item in rects),
                max(item.x1 for item in rects), max(item.y1 for item in rects),
            )
            spans.append({
                "bbox": _scale_rect(rect, scale),
                "font_size": max(float(span.get("size", 0.0)) * scale for span in line_spans),
                "bold": any("bold" in str(span.get("font", "")).casefold() or int(span.get("flags", 0)) & 16 for span in line_spans),
            })
    if not spans:
        return spans
    ordinary_size = median(item["font_size"] for item in spans)
    for span in spans:
        span["heading_like"] = bool(span["bold"] or span["font_size"] >= ordinary_size * 1.12)
    return spans


def _page_visual_separator_ys(page: pymupdf.Page, scale: float) -> list[float]:
    """Find wide vector dividers and card edges without reading their text."""
    boundaries: set[float] = set()
    page_width, page_height = page.rect.width, page.rect.height
    try:
        drawings = page.get_drawings()
    except Exception:  # noqa: BLE001 - drawing metadata is optional in PDFs
        return []
    for drawing in drawings:
        rect = drawing.get("rect")
        if rect is None:
            continue
        width, height = rect.width, rect.height
        horizontal_divider = width >= page_width * 0.35 and height <= max(5.0, page_height * 0.015)
        card_background = (
            drawing.get("fill") is not None
            and width >= page_width * 0.35
            and 10.0 <= height <= page_height * 0.55
        )
        if horizontal_divider:
            boundaries.add(round((rect.y0 + rect.y1) * scale / 2, 2))
        elif card_background:
            boundaries.add(round(rect.y0 * scale, 2))
            boundaries.add(round(rect.y1 * scale, 2))
    return sorted(boundaries)


def _visual_hint_for_rect(bbox: dict[str, float], hints: list[dict[str, Any]]) -> dict[str, Any]:
    if not hints:
        return {"font_size": None, "is_visually_heading_like": False}
    hint, overlap = max(((item, _overlap_area(bbox, item["bbox"])) for item in hints), key=lambda item: item[1])
    if overlap <= 0:
        return {"font_size": None, "is_visually_heading_like": False}
    return {"font_size": round(float(hint["font_size"]), 2), "is_visually_heading_like": bool(hint["heading_like"])}


def _overlap_area(left: dict[str, float], right: dict[str, float]) -> float:
    width = max(0.0, min(left["x1"], right["x1"]) - max(left["x0"], right["x0"]))
    height = max(0.0, min(left["y1"], right["y1"]) - max(left["y0"], right["y0"]))
    return width * height


def _source_layout_region_id(page: int, bbox: dict[str, float], regions: list[dict[str, Any]]) -> int | None:
    """Choose the model region with the largest text-rectangle overlap."""
    candidates = [region for region in regions if region["page"] == page]
    if not candidates:
        return None
    scored = [(region, _overlap_area(bbox, region["bbox"])) for region in candidates]
    region, area = max(scored, key=lambda item: (item[1], item[0]["confidence"]))
    if area > 0:
        return int(region["id"])
    center_x = (bbox["x0"] + bbox["x1"]) / 2
    center_y = (bbox["y0"] + bbox["y1"]) / 2
    containing = [
        item for item in candidates
        if item["bbox"]["x0"] <= center_x <= item["bbox"]["x1"]
        and item["bbox"]["y0"] <= center_y <= item["bbox"]["y1"]
    ]
    return int(max(containing, key=lambda item: item["confidence"])["id"]) if containing else None


def _ensure_text_fallback_region(page: int, bbox: dict[str, float], regions: list[dict[str, Any]]) -> int:
    """Add an explicit local fallback when the visual model missed text."""
    fallback_id = max((int(region["id"]) for region in regions), default=0) + 1
    regions.append({
        "id": fallback_id,
        "page": page,
        "bbox": bbox,
        "layout_type": "text_fallback",
        "confidence": 1.0,
        "provider": "pymupdf_text_fallback",
        "model": "pymupdf",
    })
    return fallback_id


def _route_experience_project_sections(blocks: list[dict[str, Any]]) -> None:
    groups: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        groups[(block["page"], block["column"])].append(block)
    for column_blocks in groups.values():
        starts = [index for index, block in enumerate(column_blocks) if block["is_section_heading"]]
        if not starts and column_blocks and column_blocks[0]["section_context"] in {"experience", "projects", "experience_projects"}:
            if any(block.get("entry_id") for block in column_blocks):
                # A neighbouring heading lane has already claimed these value
                # cells while assembling its table entries.
                continue
            if any(block["classification_reason"] == "heading geometry" for block in column_blocks):
                # This is a value column attached to a heading in a neighbour
                # lane. It contributes evidence through _entry_table_blocks,
                # but must not open and route a duplicate section by itself.
                continue
            # A later PDF page can be a continuation of a section. It still
            # needs client/employer evidence routing even without its heading.
            starts = [0]
        starts.append(len(column_blocks))
        for start, end in zip(starts, starts[1:]):
            scope = column_blocks[start:end]
            if not scope or scope[0]["section_context"] not in {"experience", "projects", "experience_projects"}:
                continue
            default = scope[0]["section_context"]
            if default == "experience_projects":
                default = "projects"
            entries = _entry_scopes(scope)
            for entry_index, entry in enumerate(entries, start=1):
                next_entry_y = (
                    min(block["bbox"]["y0"] for block in entries[entry_index])
                    if entry_index < len(entries)
                    else None
                )
                related = _entry_table_blocks(entry, blocks, end_y=next_entry_y)
                field, reason = route_experience_project_section([block["text"] for block in related], default)
                entry_id = f"{entry[0]['page']}:{entry[0]['column']}:{start}:{entry_index}"
                for block in related:
                    if block["is_section_heading"] and block not in entry:
                        continue
                    block["field"] = field
                    block["field_label"] = FIELD_LABELS[field]
                    block["action"] = FIELD_ACTIONS[field]
                    block["classification_reason"] = reason
                    block["entry_id"] = entry_id


def _entry_table_blocks(
    entry: list[dict[str, Any]], blocks: list[dict[str, Any]], *, end_y: float | None
) -> list[dict[str, Any]]:
    """Collect both table columns belonging to one dated work/project entry."""
    page = entry[0]["page"]
    source_ids = {block["source_layout_region_id"] for block in entry if block["source_layout_region_id"] is not None}
    if not source_ids:
        return entry
    # Keep the tolerance very small. Consecutive rows in a CV table are close
    # together; a wide tolerance can leak a previous entry's CLIENT value into
    # the next personal-project entry.
    y0 = min(block["bbox"]["y0"] for block in entry) - 2
    y1 = end_y - 2 if end_y is not None else float("inf")
    related = [
        block for block in blocks
        if block["page"] == page
        and block["source_layout_region_id"] in source_ids
        and y0 <= (block["bbox"]["y0"] + block["bbox"]["y1"]) / 2 <= y1
    ]
    return related or entry


def _entry_scopes(scope: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Split repeated work/project entries using date-range rows as boundaries.

    A CV table typically contains title, date range, customer and description.
    Starting a new scope at each later date range lets client evidence decide
    every entry independently instead of deciding an entire PROJECTS section.
    """
    starts = {0}
    for index, block in enumerate(scope):
        if not _DATE_RANGE_RE.search(block["text"]):
            continue
        candidate = max(0, index - 1)
        if candidate == 1 and scope[0]["is_section_heading"]:
            candidate = 0
        starts.add(candidate)
    ordered = sorted(starts)
    return [scope[start:end] for start, end in zip(ordered, [*ordered[1:], len(scope)]) if scope[start:end]]


def _apply_heading_geometry(blocks: list[dict[str, Any]], pages: list[dict[str, Any]]) -> None:
    """Assign text by the nearest section heading in its visual lane.

    A table often puts labels in one narrow column and values in another.  A
    column-only parser leaves the value cells as ``header``. Conversely, CVs
    with Education, Skills and Aims on one row need independent lanes. This
    geometry pass handles both cases from the actual heading positions.
    """
    page_widths = {int(page["page"]): float(page["width"]) for page in pages}
    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        by_page[int(block["page"])].append(block)
    for page_number, page_blocks in by_page.items():
        headings = [
            block for block in page_blocks
            if block["is_section_heading"] and block["field"] != "header"
        ]
        if not headings:
            continue
        rows: list[list[dict[str, Any]]] = []
        for heading in sorted(headings, key=lambda block: (block["bbox"]["y0"], block["bbox"]["x0"])):
            if not rows or heading["bbox"]["y0"] - rows[-1][0]["bbox"]["y0"] > 42:
                rows.append([heading])
            else:
                rows[-1].append(heading)
        contexts: list[dict[str, Any]] = []
        for row in rows:
            ordered = sorted(row, key=lambda block: block["bbox"]["x0"])
            for index, heading in enumerate(ordered):
                left = 0.0 if index == 0 else (ordered[index - 1]["bbox"]["x1"] + heading["bbox"]["x0"]) / 2
                right = page_widths[page_number] if index == len(ordered) - 1 else (heading["bbox"]["x1"] + ordered[index + 1]["bbox"]["x0"]) / 2
                contexts.append({
                    "field": heading["field"],
                    "y0": heading["bbox"]["y0"],
                    "left": left,
                    "right": right,
                })
        for block in page_blocks:
            if block["is_section_heading"]:
                continue
            center_x = (block["bbox"]["x0"] + block["bbox"]["x1"]) / 2
            candidates = [
                context for context in contexts
                if context["y0"] <= block["bbox"]["y0"] and context["left"] <= center_x <= context["right"]
            ]
            if not candidates:
                continue
            context = max(candidates, key=lambda item: item["y0"])
            block["field"] = context["field"]
            block["field_label"] = FIELD_LABELS[context["field"]]
            block["action"] = FIELD_ACTIONS[context["field"]]
            block["section_context"] = context["field"]
            block["classification_reason"] = "heading geometry"


def _promote_unheaded_profile_paragraphs(blocks: list[dict[str, Any]], pages: list[dict[str, Any]]) -> None:
    """Recognize a long profile paragraph when a template omits its heading."""
    page_sizes = {int(page["page"]): (float(page["width"]), float(page["height"])) for page in pages}
    groups: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        if block["field"] == "header" and not block["is_section_heading"]:
            groups[(int(block["page"]), str(block["column"]))].append(block)
    for (page_number, _column), header_blocks in groups.items():
        header_blocks.sort(key=lambda block: (block["bbox"]["y0"], block["bbox"]["x0"]))
        runs: list[list[dict[str, Any]]] = []
        for block in header_blocks:
            if not runs or block["bbox"]["y0"] - runs[-1][-1]["bbox"]["y1"] > 42:
                runs.append([block])
            else:
                runs[-1].append(block)
        page_width, page_height = page_sizes[page_number]
        for run in runs:
            y0 = min(block["bbox"]["y0"] for block in run)
            character_count = sum(len(block["text"]) for block in run)
            widest_line = max(block["bbox"]["x1"] - block["bbox"]["x0"] for block in run)
            if y0 < page_height * 0.15 or len(run) < 3 or character_count < 90 or widest_line < page_width * 0.25:
                continue
            for block in run:
                block["field"] = "summary"
                block["field_label"] = FIELD_LABELS["summary"]
                block["action"] = FIELD_ACTIONS["summary"]
                block["section_context"] = "summary"
                block["classification_reason"] = "unheaded profile geometry"


def _attach_nested_blocks_to_entries(blocks: list[dict[str, Any]]) -> None:
    """Attach full-width body fragments that sit inside an already routed entry."""
    entries: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        if block.get("entry_id"):
            entries[block["entry_id"]].append(block)
    entry_boxes = []
    for entry_id, entry_blocks in entries.items():
        first = entry_blocks[0]
        entry_boxes.append({
            "entry_id": entry_id,
            "page": first["page"],
            "field": first["field"],
            "bbox": _union([block["bbox"] for block in entry_blocks]),
        })
    for block in blocks:
        if block.get("entry_id") or block["is_section_heading"]:
            continue
        center_x = (block["bbox"]["x0"] + block["bbox"]["x1"]) / 2
        center_y = (block["bbox"]["y0"] + block["bbox"]["y1"]) / 2
        candidates = [
            entry for entry in entry_boxes
            if entry["page"] == block["page"]
            and entry["bbox"]["x0"] <= center_x <= entry["bbox"]["x1"]
            and entry["bbox"]["y0"] <= center_y <= entry["bbox"]["y1"]
        ]
        if not candidates:
            continue
        entry = min(candidates, key=lambda item: (item["bbox"]["x1"] - item["bbox"]["x0"]) * (item["bbox"]["y1"] - item["bbox"]["y0"]))
        block["field"] = entry["field"]
        block["field_label"] = FIELD_LABELS[entry["field"]]
        block["action"] = FIELD_ACTIONS[entry["field"]]
        block["section_context"] = entry["field"]
        block["entry_id"] = entry["entry_id"]
        block["classification_reason"] = "contained by entry geometry"


def _row_groups(blocks: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group visual text lines that share a horizontal row.

    This deliberately uses geometry only.  A grid zone must be available before
    we decide whether a line is a CV section heading.
    """
    if not blocks:
        return []
    heights = [block["bbox"]["y1"] - block["bbox"]["y0"] for block in blocks]
    tolerance = max(12.0, median(heights) * 1.3)
    rows: list[list[dict[str, Any]]] = []
    for block in sorted(blocks, key=lambda item: (item["bbox"]["y0"], item["bbox"]["x0"])):
        center_y = (block["bbox"]["y0"] + block["bbox"]["y1"]) / 2
        if rows:
            previous = rows[-1]
            previous_center = median(
                (item["bbox"]["y0"] + item["bbox"]["y1"]) / 2 for item in previous
            )
            if abs(center_y - previous_center) <= tolerance:
                previous.append(block)
                continue
        rows.append([block])
    return rows


def _cluster_x_starts(starts: list[float], page_width: float) -> list[float]:
    """Collapse ordinary text indentation into one visual lane start."""
    if not starts:
        return []
    tolerance = max(54.0, page_width * 0.07)
    groups: list[list[float]] = []
    for start in sorted(starts):
        if not groups or start - groups[-1][-1] > tolerance:
            groups.append([start])
        else:
            groups[-1].append(start)
    return [round(median(group), 2) for group in groups]


def _detect_grid_zones(
    blocks: list[dict[str, Any]], pages: list[dict[str, Any]], visual_separators_by_page: dict[int, list[float]] | None = None
) -> list[dict[str, Any]]:
    """Find independent one-, two-, or three-lane zones on every page.

    A page can change grid part way down.  Heading rows are the strongest
    evidence of that change: table cells and indented bullet text must never
    inflate a section into four or five lanes.  Geometry still creates a zone
    at a large vertical gap when no heading is present.
    """
    page_widths = {int(page["page"]): float(page["width"]) for page in pages}
    visual_separators_by_page = visual_separators_by_page or {}
    zones: list[dict[str, Any]] = []
    next_zone_id = 1
    by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        by_page[int(block["page"])].append(block)

    for page_number, page_blocks in sorted(by_page.items()):
        rows = _row_groups(page_blocks)
        if not rows:
            continue
        page_width = page_widths[page_number]
        heights = [block["bbox"]["y1"] - block["bbox"]["y0"] for block in page_blocks]
        large_gap = max(72.0, median(heights) * 4.5)
        starts = [0]
        initial_heading_starts = [item["bbox"]["x0"] for item in rows[0] if item.get("is_grid_heading_candidate")]
        previous_heading_signature: tuple[float, ...] | None = (
            tuple(_cluster_x_starts(initial_heading_starts, page_width)) if initial_heading_starts else None
        )
        for index in range(1, len(rows)):
            previous_row, current_row = rows[index - 1], rows[index]
            gap = min(item["bbox"]["y0"] for item in current_row) - max(item["bbox"]["y1"] for item in previous_row)
            heading_starts = [item["bbox"]["x0"] for item in current_row if item.get("is_grid_heading_candidate")]
            heading_signature = tuple(_cluster_x_starts(heading_starts, page_width)) if heading_starts else None
            heading_grid_changed = (
                heading_signature is not None
                and previous_heading_signature is not None
                and heading_signature != previous_heading_signature
                and len(heading_signature) != len(previous_heading_signature)
            )
            has_visual_separator = any(
                max(item["bbox"]["y1"] for item in previous_row) <= separator <= min(item["bbox"]["y0"] for item in current_row)
                for separator in visual_separators_by_page.get(page_number, [])
            )
            if gap > large_gap or heading_grid_changed or has_visual_separator:
                starts.append(index)
            if heading_signature is not None:
                previous_heading_signature = heading_signature
        starts.append(len(rows))
        for row_start, row_end in zip(starts, starts[1:]):
            zone_blocks = [block for row in rows[row_start:row_end] for block in row]
            if not zone_blocks:
                continue
            bbox = _union([block["bbox"] for block in zone_blocks])
            heading_starts = [block["bbox"]["x0"] for block in zone_blocks if block.get("is_grid_heading_candidate")]
            lane_starts = _cluster_x_starts(heading_starts, page_width)
            if not lane_starts:
                lane_starts = _cluster_x_starts(
                    [block["bbox"]["x0"] for block in zone_blocks if block["bbox"]["x1"] - block["bbox"]["x0"] < page_width * 0.72],
                    page_width,
                )
            # CV review supports at most a three-column grid.  Without a
            # heading, many starts normally mean table label/value cells, not
            # actual document columns, so keep only the outer visual lanes.
            if len(lane_starts) > 3:
                lane_starts = [lane_starts[0], lane_starts[len(lane_starts) // 2], lane_starts[-1]]
            if not lane_starts:
                lane_starts = [0.0]
            lane_bounds: list[dict[str, float | int]] = []
            for lane_index, start in enumerate(lane_starts, start=1):
                left = 0.0 if lane_index == 1 else (lane_starts[lane_index - 2] + start) / 2
                right = page_width if lane_index == len(lane_starts) else (start + lane_starts[lane_index]) / 2
                lane_bounds.append({"lane": lane_index, "x0": round(left, 2), "x1": round(right, 2)})
            zones.append({
                "id": next_zone_id,
                "page": page_number,
                "bbox": bbox,
                "lane_count": len(lane_bounds),
                "lanes": lane_bounds,
                "confidence": 0.9 if len(rows[row_start:row_end]) >= 2 else 0.65,
                "heading_anchor_ids": [],
            })
            next_zone_id += 1
    return zones


def _zone_for_block(block: dict[str, Any], zones: list[dict[str, Any]]) -> dict[str, Any] | None:
    center_y = (block["bbox"]["y0"] + block["bbox"]["y1"]) / 2
    matches = [
        zone for zone in zones
        if zone["page"] == block["page"] and zone["bbox"]["y0"] <= center_y <= zone["bbox"]["y1"]
    ]
    return min(matches, key=lambda zone: zone["bbox"]["y1"] - zone["bbox"]["y0"]) if matches else None


def _assign_grid_lanes(blocks: list[dict[str, Any]], zones: list[dict[str, Any]]) -> None:
    for block in blocks:
        zone = _zone_for_block(block, zones)
        if zone is None:
            block["grid_zone_id"] = None
            block["grid_lane_id"] = None
            continue
        center_x = (block["bbox"]["x0"] + block["bbox"]["x1"]) / 2
        lane = min(
            zone["lanes"],
            key=lambda item: abs(center_x - (float(item["x0"]) + float(item["x1"])) / 2),
        )
        block["grid_zone_id"] = zone["id"]
        block["grid_lane_id"] = lane["lane"]
        # The existing entry router groups by `column`; use a dynamic lane key
        # only in the new review clone, never in the extraction pipeline.
        block["column"] = f"zone-{zone['id']}-lane-{lane['lane']}"


def _is_heading_candidate(block: dict[str, Any], classifier: SectionClassifier) -> tuple[str | None, bool]:
    first_line = next((line.strip() for line in block["text"].splitlines() if line.strip()), "")
    detected = classifier.classify(first_line)
    if detected:
        return detected, True
    normalized = _heading_norm(first_line.rstrip(":"))
    for field, aliases in _GRID_HEADING_ALIASES.items():
        if normalized in {_heading_norm(alias) for alias in aliases}:
            # A word such as "School" can be a table label.  Treat review-only
            # aliases as headings only when the PDF typography supports it.
            return field, bool(block.get("is_visually_heading_like"))
    if block.get("is_visually_heading_like") and _is_clear_unknown_heading(first_line):
        return "other", True
    return None, False


def _anchor_accepts_block(anchor: dict[str, Any], block: dict[str, Any], zone_by_id: dict[int, dict[str, Any]]) -> bool:
    """Keep an anchor inside its lane; a one-lane anchor spans its whole zone."""
    if anchor["page"] != block["page"] or anchor["bbox"]["y0"] > block["bbox"]["y0"]:
        return False
    zone = zone_by_id.get(anchor.get("grid_zone_id"))
    if zone is None or zone["lane_count"] == 1:
        return True
    lane = next((item for item in zone["lanes"] if item["lane"] == anchor.get("grid_lane_id")), None)
    if lane is None:
        return False
    center_x = (block["bbox"]["x0"] + block["bbox"]["x1"]) / 2
    return float(lane["x0"]) <= center_x <= float(lane["x1"])


def _nearest_date_anchor(
    block: dict[str, Any], anchors: list[dict[str, Any]], zone_by_id: dict[int, dict[str, Any]]
) -> dict[str, Any] | None:
    """Attach a date row to the nearest preceding section when lane geometry is ambiguous."""
    if not _DATE_NEARBY_RE.search(block["text"]):
        return None
    candidates = [
        anchor for anchor in anchors
        if anchor["page"] == block["page"]
        and anchor["bbox"]["y0"] <= block["bbox"]["y0"]
        and _anchor_accepts_block(anchor, block, zone_by_id)
    ]
    if not candidates:
        candidates = [
            anchor for anchor in anchors
            if anchor["page"] == block["page"] and anchor["bbox"]["y0"] <= block["bbox"]["y0"]
        ]
    if not candidates:
        return None
    center_x = (block["bbox"]["x0"] + block["bbox"]["x1"]) / 2
    return min(
        candidates,
        key=lambda anchor: (
            block["bbox"]["y0"] - anchor["bbox"]["y0"],
            abs(center_x - (anchor["bbox"]["x0"] + anchor["bbox"]["x1"]) / 2),
        ),
    )


def _apply_anchor(block: dict[str, Any], anchor: dict[str, Any], *, reason: str) -> None:
    block["field"] = anchor["field"]
    block["field_label"] = FIELD_LABELS[anchor["field"]]
    block["action"] = FIELD_ACTIONS[anchor["field"]]
    block["section_context"] = anchor["field"]
    block["heading_anchor_id"] = anchor["id"]
    block["classification_reason"] = reason


def _assign_heading_anchor_fields(
    blocks: list[dict[str, Any]], zones: list[dict[str, Any]], classifier: SectionClassifier
) -> None:
    """Only a recognized heading opens or closes a field in its visual lane."""
    zone_by_id = {zone["id"]: zone for zone in zones}
    anchors_by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        field = block.get("grid_heading_field")
        is_anchor = bool(block.get("is_grid_heading_candidate"))
        if not is_anchor:
            field, is_anchor = _is_heading_candidate(block, classifier)
        block["is_section_heading"] = is_anchor
        if is_anchor:
            block["field"] = field or "other"
            _apply_anchor(block, block, reason="grid-zone heading anchor")
            if block["grid_zone_id"] is not None:
                zone_by_id[int(block["grid_zone_id"])]["heading_anchor_ids"].append(block["id"])
            anchors_by_page[int(block["page"])].append(block)

    for anchors in anchors_by_page.values():
        anchors.sort(key=lambda block: (block["bbox"]["y0"], block["bbox"]["x0"]))

    for block in blocks:
        if block["is_section_heading"]:
            continue
        anchors = anchors_by_page.get(int(block["page"]), [])
        eligible = [anchor for anchor in anchors if _anchor_accepts_block(anchor, block, zone_by_id)]
        if eligible:
            _apply_anchor(block, max(eligible, key=lambda item: item["bbox"]["y0"]), reason="nearest heading anchor")
            continue
        date_anchor = _nearest_date_anchor(block, anchors, zone_by_id)
        if date_anchor is not None:
            _apply_anchor(block, date_anchor, reason="nearest heading anchor for date")
            continue
        # Grid-zone review is fail-closed: content can validate the field
        # opened by a heading, but it cannot silently open a new field.  A
        # reviewer sees these blocks as `other` instead of training/scoring
        # against a guessed label.
        block["field"] = "other"
        block["field_label"] = FIELD_LABELS["other"]
        block["action"] = FIELD_ACTIONS["other"]
        block["section_context"] = "other"
        block["classification_reason"] = "no recognized heading anchor"


def _grid_field_regions(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    regions: list[dict[str, Any]] = []
    active: list[dict[str, Any]] = []
    active_key: tuple[Any, ...] | None = None
    non_entry_blocks = [block for block in blocks if not block.get("entry_id")]
    for block in sorted(non_entry_blocks, key=lambda item: (item["page"], item["bbox"]["y0"], item["bbox"]["x0"])):
        anchor_id = block.get("heading_anchor_id")
        key = (
            (block["page"], "anchor", anchor_id)
            if anchor_id is not None
            else (block["page"], "unanchored", block.get("grid_zone_id"), block.get("grid_lane_id"), block["field"])
        )
        if active and key != active_key:
            regions.append(_grid_field_region(active))
            active = []
        active.append(block)
        active_key = key
    if active:
        regions.append(_grid_field_region(active))
    entries: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        if block.get("entry_id"):
            entries[block["entry_id"]].append(block)
    regions.extend(_grid_field_region(entry_blocks) for entry_blocks in entries.values())
    return sorted(regions, key=lambda region: (region["page"], region["bbox"]["y0"], region["bbox"]["x0"]))


def _grid_field_region(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    region = _field_region(blocks)
    first = blocks[0]
    return {
        **region,
        "grid_zone_id": first.get("grid_zone_id"),
        "grid_lane_id": first.get("grid_lane_id"),
        "heading_anchor_id": first.get("heading_anchor_id"),
    }


def _grid_zone_overlay_html(
    pages: list[dict[str, Any]], zones: list[dict[str, Any]], regions: list[dict[str, Any]]
) -> str:
    """Render the new review separately so the existing baseline remains intact."""
    payload = json.dumps({"pages": pages, "zones": zones, "regions": regions}, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang=\"vi\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">
<style>.legend{{position:fixed;top:76px;right:20px;z-index:19;flex-direction:column;align-items:stretch;max-width:280px;max-height:calc(100vh - 96px);overflow:auto;margin:0}}.legend-item{{white-space:normal}}@media(max-width:600px){{.legend{{top:68px;right:12px;max-width:calc(100vw - 24px)}}}}</style>
<title>CV grid-zone field review</title><style>
:root{{color-scheme:light;--ink:#182536;--muted:#526476;--line:#c9d5e1}}*{{box-sizing:border-box}}body{{margin:0;background:#f4f7fa;color:var(--ink);font:15px/1.5 Arial,sans-serif}}header{{background:#fff;border-bottom:1px solid var(--line);padding:20px max(20px,calc((100% - 1180px)/2))}}h1{{margin:0;font-size:22px}}p{{margin:6px 0 0;color:var(--muted)}}main{{max-width:1180px;margin:auto;padding:24px 20px 48px}}.controls{{position:fixed;top:20px;right:20px;z-index:20}}.controls button{{min-height:44px;border:1px solid #315778;border-radius:4px;background:#fff;color:#183b59;padding:8px 12px;font:inherit;font-size:14px;cursor:pointer;box-shadow:0 2px 8px rgba(24,59,89,.18)}}.controls button:hover{{background:#edf4f9}}.controls button:focus-visible{{outline:3px solid #175e91;outline-offset:2px}}.legend{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}}.legend-item{{--field:#526476;border:1px solid var(--line);border-left:4px solid var(--field);padding:4px 8px;background:#fff;font-size:12px}}.page{{position:relative;margin:0 auto 28px;background:#fff;border:1px solid var(--line);width:fit-content;max-width:100%;overflow:auto}}.page img{{display:block;max-width:100%;height:auto}}.zone{{position:absolute;border:1px dashed #536b83;background:rgba(83,107,131,.035);pointer-events:none}}.zone-label{{position:absolute;top:1px;left:2px;background:#536b83;color:#fff;font-size:10px;padding:0 4px;white-space:nowrap}}.lane{{position:absolute;top:0;bottom:0;border-left:1px dotted #536b83;pointer-events:none}}.region{{--field:#526476;--fill:rgba(82,104,118,.09);position:absolute;border:2px solid var(--field);background:var(--fill);pointer-events:none}}.tag{{position:absolute;top:-20px;left:-2px;background:var(--field);color:#fff;font-size:10px;line-height:17px;padding:0 4px;white-space:nowrap}}.overlays-hidden .zone,.overlays-hidden .region{{display:none}}.field-header{{--field:#175e91;--fill:rgba(23,94,145,.09)}}.field-summary{{--field:#6c4aa0;--fill:rgba(108,74,160,.09)}}.field-skills{{--field:#25684a;--fill:rgba(37,104,74,.09)}}.field-experience{{--field:#a04a36;--fill:rgba(160,74,54,.09)}}.field-projects{{--field:#176f9e;--fill:rgba(23,111,158,.09)}}.field-experience_projects{{--field:#805d19;--fill:rgba(128,93,25,.09)}}.field-education{{--field:#755724;--fill:rgba(117,87,36,.09)}}.field-certifications{{--field:#8b3d66;--fill:rgba(139,79,34,.09)}}.field-awards,.field-achievements,.field-licenses{{--field:#8a5a00;--fill:rgba(138,90,0,.09)}}.field-activities{{--field:#8b4f22;--fill:rgba(139,79,34,.09)}}.field-languages{{--field:#176b77;--fill:rgba(23,111,158,.09)}}.field-courses,.field-publications{{--field:#43607e;--fill:rgba(67,96,126,.09)}}.field-interests,.field-portfolio,.field-references,.field-other{{--field:#596673;--fill:rgba(89,102,115,.09)}}@media(max-width:600px){{header{{padding:16px}}main{{padding:16px}}h1{{font-size:19px}}.controls{{top:12px;right:12px}}}}
</style></head><body><header><h1>Grid-zone field review</h1><p>Nét đứt là grid zone và lane. Khung màu là field được gán sau khi đọc heading và nội dung trong lane.</p><div class=\"controls\"><button id=\"toggleOverlays\" type=\"button\" aria-controls=\"pages\" aria-pressed=\"true\">Ẩn vùng bao</button></div></header><main><div id=\"legend\" class=\"legend\"></div><div id=\"pages\"></div></main><script>const data={payload};const host=document.getElementById('pages'),legend=document.getElementById('legend'),toggle=document.getElementById('toggleOverlays'),fields=new Map();let overlaysVisible=true;toggle.addEventListener('click',()=>{{overlaysVisible=!overlaysVisible;document.body.classList.toggle('overlays-hidden',!overlaysVisible);toggle.textContent=overlaysVisible?'Ẩn vùng bao':'Hiện vùng bao';toggle.setAttribute('aria-pressed',String(overlaysVisible))}});for(const r of data.regions){{if(!fields.has(r.field))fields.set(r.field,r.field_label)}}for(const [field,label]of fields){{const e=document.createElement('span');e.className='legend-item field-'+field;e.textContent=label;legend.append(e)}}for(const page of data.pages){{const wrap=document.createElement('section');wrap.className='page';wrap.style.width=page.width+'px';wrap.style.height=page.height+'px';const image=document.createElement('img');image.src=page.image;image.width=page.width;image.height=page.height;image.alt='Rendered anonymized CV page '+page.page;wrap.append(image);for(const z of data.zones.filter(x=>x.page===page.page)){{const box=document.createElement('div');box.className='zone';box.style.left=z.bbox.x0+'px';box.style.top=z.bbox.y0+'px';box.style.width=(z.bbox.x1-z.bbox.x0)+'px';box.style.height=(z.bbox.y1-z.bbox.y0)+'px';const label=document.createElement('span');label.className='zone-label';label.textContent='Zone '+z.id+' | '+z.lane_count+' lane(s)';box.append(label);for(const lane of z.lanes){{const line=document.createElement('span');line.className='lane';line.style.left=(lane.x0-z.bbox.x0)+'px';box.append(line)}}wrap.append(box)}}for(const r of data.regions.filter(x=>x.page===page.page)){{const e=document.createElement('div');e.className='region field-'+r.field;e.style.left=r.bbox.x0+'px';e.style.top=r.bbox.y0+'px';e.style.width=(r.bbox.x1-r.bbox.x0)+'px';e.style.height=(r.bbox.y1-r.bbox.y0)+'px';const tag=document.createElement('span');tag.className='tag';tag.textContent='Zone '+r.grid_zone_id+' | Lane '+r.grid_lane_id+' | '+r.field_label;e.append(tag);wrap.append(e)}}host.append(wrap)}};</script></body></html>"""


def _build_grid_zone_review(
    blocks: list[dict[str, Any]],
    pages: list[dict[str, Any]],
    classifier: SectionClassifier,
    output: Path,
    visual_separators_by_page: dict[int, list[float]],
) -> dict[str, Any]:
    """Create a second, independent overlay without changing baseline artifacts."""
    grid_blocks = deepcopy(blocks)
    for grid_block in grid_blocks:
        field, is_anchor = _is_heading_candidate(grid_block, classifier)
        grid_block["grid_heading_field"] = field
        grid_block["is_grid_heading_candidate"] = is_anchor
    zones = _detect_grid_zones(grid_blocks, pages, visual_separators_by_page)
    _assign_grid_lanes(grid_blocks, zones)
    _assign_heading_anchor_fields(grid_blocks, zones, classifier)
    _promote_unheaded_profile_paragraphs(grid_blocks, pages)
    _route_experience_project_sections(grid_blocks)
    _attach_nested_blocks_to_entries(grid_blocks)
    grid_regions = _grid_field_regions(grid_blocks)
    referenced_blocks = {block_id for region in grid_regions for block_id in region["block_ids"]}
    invalid_regions = sum(
        region["bbox"]["x0"] >= region["bbox"]["x1"]
        or region["bbox"]["y0"] >= region["bbox"]["y1"]
        or not region["block_ids"]
        for region in grid_regions
    )
    _write_json(output / "07-grid-zones.json", zones)
    (output / "08-grid-zone-field-overlay.html").write_text(
        _grid_zone_overlay_html(pages, zones, grid_regions), encoding="utf-8"
    )
    # Keep the labelled source blocks as local-only evidence.  A separate
    # extractor can now read only blocks that the grid-zone review assigned to
    # an extractable field, without changing the canonical extraction path.
    _write_json(output / "09-grid-zone-text-blocks.json", grid_blocks)
    return {
        "grid_zone_count": len(zones),
        "grid_field_region_count": len(grid_regions),
        "grid_fields": sorted({region["field"] for region in grid_regions}),
        "grid_orphan_block_count": len({block["id"] for block in grid_blocks} - referenced_blocks),
        "grid_invalid_field_region_count": invalid_regions,
    }


def build_semantic_field_review(
    source: Path,
    output: Path,
    *,
    pages: list[dict[str, Any]],
    layout_regions: list[dict[str, Any]],
    model_dir: Path | None = None,
) -> dict[str, Any]:
    """Write local-only text-to-layout mappings and semantic field overlays."""
    output.mkdir(parents=True, exist_ok=True)
    classifier = SectionClassifier(model_dir if model_dir and model_dir.is_dir() else None)
    page_scales = {int(page["page"]): float(page["scale"]) for page in pages}
    blocks: list[dict[str, Any]] = []
    current_field_by_column: dict[str, str] = {"full": "header"}
    context_by_column: dict[str, str] = {"full": "header"}
    seen_section_by_column: dict[str, bool] = {"full": False}
    visual_separators_by_page: dict[int, list[float]] = {}

    with pymupdf.open(source) as document:
        for page_number, page in enumerate(document, start=1):
            entries = _page_fragments(page)
            font_hints = _page_font_hints(page, page_scales[page_number])
            visual_separators_by_page[page_number] = _page_visual_separator_ys(page, page_scales[page_number])
            column_starts = _column_starts(entries, page.rect.width)
            page_columns = [f"column-{index}" for index in range(len(column_starts))]
            for column in ["full", *page_columns]:
                current_field_by_column.setdefault(column, "header")
                context_by_column.setdefault(column, "header")
                seen_section_by_column.setdefault(column, False)
                column_entries = [
                    (rect, text) for rect, text in entries
                    if _column_for(rect, page.rect.width, column_starts) == column
                ]
                for rect, text in sorted(column_entries, key=lambda item: (item[0].y0, item[0].x0)):
                    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
                    detected = classifier.classify(first_line)
                    if not detected and seen_section_by_column[column] and _is_clear_unknown_heading(first_line):
                        detected = "other"
                    is_heading = detected is not None
                    if detected:
                        current_field_by_column[column] = detected
                        context_by_column[column] = detected
                        if detected != "other":
                            seen_section_by_column[column] = True
                        if column == "full":
                            for other_column in page_columns:
                                current_field_by_column[other_column] = detected
                                context_by_column[other_column] = detected
                                seen_section_by_column[other_column] = detected != "other"
                    field = current_field_by_column[column]
                    context = context_by_column[column]
                    reason = "explicit section heading" if is_heading else "section context"
                    if context == "experience_projects" and not is_heading:
                        field, reason = classify_mixed_experience_project_entry(text)
                    bbox = _scale_rect(rect, page_scales[page_number])
                    visual_hint = _visual_hint_for_rect(bbox, font_hints)
                    source_layout_region_id = _source_layout_region_id(page_number, bbox, layout_regions)
                    if source_layout_region_id is None:
                        source_layout_region_id = _ensure_text_fallback_region(page_number, bbox, layout_regions)
                    blocks.append({
                        "id": len(blocks) + 1,
                        "page": page_number,
                        "column": column,
                        "bbox": bbox,
                        "source_layout_region_id": source_layout_region_id,
                        "field": field,
                        "field_label": FIELD_LABELS[field],
                        "action": FIELD_ACTIONS[field],
                        "section_context": context,
                        "classification_reason": reason,
                        "is_section_heading": is_heading,
                        **visual_hint,
                        "text": text,
                    })

    # Keep the established overlay as a baseline.  The grid-zone review below
    # receives an untouched clone and cannot affect extraction or this output.
    grid_review_source = deepcopy(blocks)

    _apply_heading_geometry(blocks, pages)
    _promote_unheaded_profile_paragraphs(blocks, pages)
    _route_experience_project_sections(blocks)
    _attach_nested_blocks_to_entries(blocks)
    field_regions: list[dict[str, Any]] = []
    active: list[dict[str, Any]] = []
    active_key: tuple[int, str, str, str | None] | None = None
    non_entry_blocks = [block for block in blocks if not block.get("entry_id")]
    for block in non_entry_blocks:
        key = (block["page"], block["column"], block["field"], None)
        if active and key != active_key:
            field_regions.append(_field_region(active))
            active = []
        active.append(block)
        active_key = key
    if active:
        field_regions.append(_field_region(active))
    entries: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        if block.get("entry_id"):
            entries[block["entry_id"]].append(block)
    field_regions.extend(_field_region(entry_blocks) for entry_blocks in entries.values())
    field_regions.sort(key=lambda region: (region["page"], region["bbox"]["y0"], region["bbox"]["x0"]))

    _write_json(output / "04-region-text-blocks.json", blocks)
    _write_json(output / "05-field-regions.json", field_regions)
    (output / "06-field-overlay.html").write_text(_overlay_html(pages, field_regions), encoding="utf-8")
    grid_summary = _build_grid_zone_review(
        grid_review_source, pages, classifier, output, visual_separators_by_page
    )
    return {
        "semantic_block_count": len(blocks),
        "field_region_count": len(field_regions),
        "fields": sorted({region["field"] for region in field_regions}),
        **grid_summary,
    }


def _field_region(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    first = blocks[0]
    return {
        "page": first["page"],
        "column": first["column"],
        "field": first["field"],
        "field_label": FIELD_LABELS[first["field"]],
        "action": FIELD_ACTIONS[first["field"]],
        "bbox": _union([block["bbox"] for block in blocks]),
        "block_ids": [block["id"] for block in blocks],
        "source_layout_region_ids": sorted({block["source_layout_region_id"] for block in blocks if block["source_layout_region_id"] is not None}),
        "entry_id": first.get("entry_id"),
    }
