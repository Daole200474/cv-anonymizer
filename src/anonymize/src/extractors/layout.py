from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LayoutBlock:
    """A PDF text block plus local, geometry-only reading-order metadata."""

    raw: tuple
    band: int
    column: str
    reading_order: int
    confidence: float


def _text_blocks(raw_blocks: list[tuple]) -> list[tuple]:
    return [item for item in raw_blocks if item[4].strip()]


def _bands(blocks: list[tuple], page_width: float) -> list[list[tuple]]:
    """Split a page at clear vertical whitespace, without assuming one layout."""
    if not blocks:
        return []
    # A band boundary must be materially larger than normal paragraph spacing.
    gap_threshold = max(48.0, page_width * 0.05)
    result: list[list[tuple]] = []
    current: list[tuple] = []
    bottom = 0.0
    for item in sorted(blocks, key=lambda value: (value[1], value[0])):
        if current and item[1] > bottom + gap_threshold:
            result.append(current)
            current = []
        current.append(item)
        bottom = max(bottom, item[3])
    if current:
        result.append(current)
    return result


def _column_groups(band: list[tuple], page_width: float) -> tuple[list[list[tuple]], float]:
    """Infer one, two or three non-overlapping columns for one horizontal band."""
    candidates = [item for item in band if item[2] - item[0] <= page_width * 0.72]
    starts = sorted({round(item[0], 1) for item in candidates})
    if len(starts) < 2:
        return [band], 1.0

    threshold = page_width * 0.08
    start_groups: list[list[float]] = [[starts[0]]]
    for start in starts[1:]:
        if start - start_groups[-1][-1] > threshold:
            start_groups.append([start])
        else:
            start_groups[-1].append(start)
    if len(start_groups) == 1:
        return [band], 1.0
    if len(start_groups) > 3:
        return [], 0.0

    grouped = [
        [item for item in candidates if group[0] <= item[0] <= group[-1]]
        for group in start_groups
    ]
    if any(not group for group in grouped):
        return [], 0.0
    extents = [(min(item[0] for item in group), max(item[2] for item in group)) for group in grouped]
    minimum_width = page_width * (0.12 if len(grouped) == 3 else 0.22)
    if any(right - left < minimum_width for left, right in extents):
        return [band], 0.70
    if any(next_left - right <= 12 for (_, right), (next_left, _) in zip(extents, extents[1:])):
        return [band], 0.65
    return grouped, 0.90


def _column_name(index: int, total: int) -> str:
    if total == 1:
        return "single"
    if total == 2:
        return ("left", "right")[index]
    return f"column_{index + 1}"


def analyze_page_layout(raw_blocks: list[tuple], page_width: float) -> list[LayoutBlock]:
    """Create a conservative reading order for pages with changing column counts.

    The analysis is geometry-only and scoped to a horizontal band. A band with
    an uncertain/unsupported layout is marked ``unknown`` rather than forced
    into a potentially misleading reading order.
    """
    result: list[LayoutBlock] = []
    order = 0
    for band_number, band in enumerate(_bands(_text_blocks(raw_blocks), page_width), start=1):
        groups, confidence = _column_groups(band, page_width)
        if not groups:
            for item in sorted(band, key=lambda value: (value[1], value[0])):
                order += 1
                result.append(LayoutBlock(item, band_number, "unknown", order, confidence))
            continue

        # A block crossing a real column gutter is a full-width heading or
        # separator. Keep top headings before the column streams.
        extents = [(min(item[0] for item in group), max(item[2] for item in group)) for group in groups]
        gutters = [(left + right) / 2 for (_, left), (right, _) in zip(extents, extents[1:])]
        full = [item for item in band if any(item[0] < gutter < item[2] for gutter in gutters)]
        normal = [item for item in band if item not in full]
        first_normal_y = min((item[1] for item in normal), default=float("inf"))
        header = [item for item in full if item[3] <= first_normal_y]
        tail = [item for item in full if item not in header]

        ordered: list[tuple[tuple, str]] = []
        ordered.extend((item, "full") for item in sorted(header, key=lambda value: (value[1], value[0])))
        for index, group in enumerate(groups):
            name = _column_name(index, len(groups))
            members = [item for item in normal if item in group]
            ordered.extend((item, name) for item in sorted(members, key=lambda value: (value[1], value[0])))
        ordered.extend((item, "full") for item in sorted(tail, key=lambda value: (value[1], value[0])))

        # A normal item can be omitted from candidates because it is wide; it
        # is still full-width and must remain in the protected review.
        emitted = {id(item) for item, _ in ordered}
        ordered.extend(
            (item, "full")
            for item in sorted((item for item in band if id(item) not in emitted), key=lambda value: (value[1], value[0]))
        )
        for item, column in ordered:
            order += 1
            result.append(LayoutBlock(item, band_number, column, order, confidence))
    return result
