"""Build local-only layout evidence before structured CV extraction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pymupdf

from ..pipeline.document import (
    ROLE_WORDS,
    SectionClassifier,
    classify_mixed_experience_project_entry,
    route_experience_project_section,
)


FIELD_LABELS = {
    "header": "Header / contact",
    "summary": "Summary: candidate profile",
    "skills": "Skills: skills",
    "experience": "Experience: work experience",
    "projects": "Projects: personal projects",
    "experience_projects": "Experience and projects: entry review",
    "education": "Education: education",
    "certifications": "Certifications: certifications",
    "awards": "Awards",
    "activities": "Activities",
    "interests": "Interests / hobbies: ignored",
    "languages": "Languages: skills.languages",
    "courses": "Courses: projects or certifications",
    "portfolio": "Portfolio: ignored",
    "publications": "Publications: projects or certifications",
    "references": "References: ignored",
    "licenses": "Licenses: awards",
    "achievements": "Achievements: awards",
    "other": "Other: excluded from CV JSON",
}

FIELD_ACTIONS = {
    "header": "extract",
    "summary": "extract",
    "skills": "extract",
    "experience": "extract",
    "projects": "extract",
    "experience_projects": "classify_entries",
    "education": "extract",
    "certifications": "extract",
    "awards": "review",
    "activities": "review",
    "interests": "ignore",
    "languages": "extract",
    "courses": "classify_before_extract",
    "portfolio": "ignore",
    "publications": "classify_before_extract",
    "references": "ignore",
    "licenses": "review",
    "achievements": "review",
    "other": "exclude",
}


def _rect_dict(rect: pymupdf.Rect) -> dict[str, float]:
    return {"x0": round(rect.x0, 2), "y0": round(rect.y0, 2), "x1": round(rect.x1, 2), "y1": round(rect.y1, 2)}


def _union(rectangles: list[dict[str, float]]) -> dict[str, float]:
    return {
        "x0": min(item["x0"] for item in rectangles),
        "y0": min(item["y0"] for item in rectangles),
        "x1": max(item["x1"] for item in rectangles),
        "y1": max(item["y1"] for item in rectangles),
    }


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _is_clear_unknown_heading(line: str) -> bool:
    """Return true only for a conservative all-caps heading not otherwise classified."""
    stripped = line.strip().rstrip(":")
    words = stripped.split()
    return (
        stripped.isupper()
        and 1 <= len(words) <= 6
        and any(character.isalpha() for character in stripped)
        and not (stripped.startswith("[") and stripped.endswith("]"))
        and ":" not in stripped
        and not any(character.isdigit() for character in stripped)
        and ROLE_WORDS.search(stripped) is None
    )


def _page_fragments(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, str]]:
    """Rebuild visual text lines and split lines that cross a column gap."""
    lines: dict[tuple[int, int], list[tuple[float, float, float, float, str]]] = {}
    for raw in page.get_text("words"):
        if len(raw) < 8 or not str(raw[4]).strip():
            continue
        x0, y0, x1, y1, word, block_number, line_number, _word_number = raw
        lines.setdefault((block_number, line_number), []).append((x0, y0, x1, y1, str(word)))

    fragments: list[tuple[pymupdf.Rect, str]] = []
    column_gap = max(72.0, page.rect.width * 0.12)
    for words in lines.values():
        chunks: list[list[tuple[float, float, float, float, str]]] = []
        for word in sorted(words, key=lambda item: item[0]):
            if chunks and word[0] - chunks[-1][-1][2] >= column_gap:
                chunks.append([])
            if not chunks:
                chunks.append([])
            chunks[-1].append(word)
        for chunk in chunks:
            if not chunk:
                continue
            text = " ".join(word[4] for word in chunk).strip()
            if text:
                fragments.append((
                    pymupdf.Rect(
                        min(word[0] for word in chunk), min(word[1] for word in chunk),
                        max(word[2] for word in chunk), max(word[3] for word in chunk),
                    ),
                    text,
                ))
    return fragments


def _column_starts(entries: list[tuple[pymupdf.Rect, str]], page_width: float) -> list[float]:
    """Find one, two, or three column starts from visual line positions."""
    positions = sorted({round(rect.x0, 1) for rect, _text in entries if rect.width < page_width * 0.72})
    if not positions:
        return [0.0]
    starts = [positions[0]]
    split_gap = max(80.0, page_width * 0.13)
    previous = positions[0]
    for position in positions[1:]:
        if position - previous >= split_gap:
            starts.append(position)
        previous = position
    return starts


def _column_for(rect: pymupdf.Rect, page_width: float, starts: list[float]) -> str:
    if rect.width >= page_width * 0.72:
        return "full"
    index = min(range(len(starts)), key=lambda item: abs(rect.x0 - starts[item]))
    return f"column-{index}"


def _overlay_html(pages: list[dict[str, Any]], regions: list[dict[str, Any]]) -> str:
    payload = json.dumps({"pages": pages, "regions": regions}, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CV field-region review</title><style>
:root{{color-scheme:light;--ink:#182536;--muted:#526476;--line:#c9d5e1}}
*{{box-sizing:border-box}} body{{margin:0;background:#f4f7fa;color:var(--ink);font:15px/1.5 Arial,sans-serif}}
header{{background:#fff;border-bottom:1px solid var(--line);padding:20px max(20px,calc((100% - 1180px)/2))}} h1{{margin:0;font-size:22px}} p{{margin:6px 0 0;color:var(--muted)}}
main{{max-width:1180px;margin:auto;padding:24px 20px 48px}} .legend{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}} .legend-item{{--field:#526476;border:1px solid var(--line);border-left:4px solid var(--field);padding:4px 8px;background:#fff;font-size:12px;color:var(--ink)}}
.page{{position:relative;margin:0 auto 28px;background:#fff;border:1px solid var(--line);width:fit-content;max-width:100%;overflow:auto}} .page img{{display:block;max-width:100%;height:auto}} .region{{--field:#526476;--fill:rgba(82,104,118,.09);position:absolute;border:2px solid var(--field);background:var(--fill);pointer-events:none}} .tag{{position:absolute;top:-21px;left:-2px;background:var(--field);color:#fff;font-size:11px;line-height:18px;padding:0 5px;white-space:nowrap}}
.field-header{{--field:#175e91;--fill:rgba(23,94,145,.09)}} .field-summary{{--field:#6c4aa0;--fill:rgba(108,74,160,.09)}} .field-skills{{--field:#25684a;--fill:rgba(37,104,74,.09)}} .field-experience{{--field:#a04a36;--fill:rgba(160,74,54,.09)}} .field-projects{{--field:#176f9e;--fill:rgba(23,111,158,.09)}} .field-experience_projects{{--field:#805d19;--fill:rgba(128,93,25,.09)}} .field-education{{--field:#755724;--fill:rgba(117,87,36,.09)}} .field-certifications{{--field:#8b3d66;--fill:rgba(139,61,102,.09)}} .field-awards,.field-achievements,.field-licenses{{--field:#8a5a00;--fill:rgba(138,90,0,.09)}} .field-activities{{--field:#8b4f22;--fill:rgba(139,79,34,.09)}} .field-languages{{--field:#176b77;--fill:rgba(23,107,119,.09)}} .field-courses,.field-publications{{--field:#43607e;--fill:rgba(67,96,126,.09)}} .field-interests,.field-portfolio,.field-references,.field-other{{--field:#596673;--fill:rgba(89,102,115,.09)}}
@media(max-width:600px){{header{{padding:16px}}main{{padding:16px}}h1{{font-size:19px}}}}
</style></head><body><header><h1>Field-region review</h1><p>Khung bao thể hiện vùng PDF được gán cho từng field trước khi trích xuất.</p></header><main><div id="legend" class="legend" aria-label="Field color legend"></div><div id="pages"></div></main>
<script>const data={payload}; const host=document.getElementById('pages'); const legend=document.getElementById('legend'); const fields=new Map(); for(const r of data.regions){{if(!fields.has(r.field))fields.set(r.field,r.field_label)}} for(const [field,label] of fields){{const item=document.createElement('span');item.className='legend-item field-'+field;item.textContent=label;legend.append(item)}} for(const page of data.pages){{const wrap=document.createElement('section');wrap.className='page';wrap.style.width=page.width+'px';wrap.style.height=page.height+'px';const image=document.createElement('img');image.src=page.image;image.width=page.width;image.height=page.height;image.alt='Rendered anonymized CV page '+page.page;wrap.append(image);for(const r of data.regions.filter(x=>x.page===page.page)){{const e=document.createElement('div');e.className='region field-'+r.field;e.style.left=r.bbox.x0+'px';e.style.top=r.bbox.y0+'px';e.style.width=(r.bbox.x1-r.bbox.x0)+'px';e.style.height=(r.bbox.y1-r.bbox.y0)+'px';const tag=document.createElement('span');tag.className='tag';tag.textContent=r.field_label; e.append(tag);wrap.append(e)}}host.append(wrap)}};</script></body></html>"""


def _route_explicit_experience_project_sections(blocks: list[dict[str, Any]]) -> None:
    """Let employment or personal-project evidence override an explicit heading."""
    groups: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for block in blocks:
        groups.setdefault((block["page"], block["column"]), []).append(block)
    for column_blocks in groups.values():
        starts = [index for index, block in enumerate(column_blocks) if block["is_section_heading"]]
        starts.append(len(column_blocks))
        for start, end in zip(starts, starts[1:]):
            scope = column_blocks[start:end]
            if not scope:
                continue
            context = scope[0]["section_context"]
            if context not in {"experience", "projects"}:
                continue
            field, reason = route_experience_project_section([block["text"] for block in scope], context)
            for block in scope:
                block["field"] = field
                block["field_label"] = FIELD_LABELS[field]
                block["action"] = FIELD_ACTIONS[field]
                block["classification_reason"] = reason


def build_layout_review(source: Path, output: Path, *, model_dir: Path | None = None) -> dict[str, Any]:
    """Write blocks, grouped field regions, page images and one local HTML overlay."""
    output.mkdir(parents=True, exist_ok=True)
    classifier = SectionClassifier(model_dir if model_dir and model_dir.is_dir() else None)
    blocks: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    current_field_by_column: dict[str, str] = {"full": "header"}
    section_context_by_column: dict[str, str] = {"full": "header"}
    has_seen_recognized_section_by_column: dict[str, bool] = {"full": False}
    with pymupdf.open(source) as document:
        for page_number, page in enumerate(document, start=1):
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
            image_name = f"page-{page_number}.png"
            pixmap.save(output / image_name)
            pages.append({"page": page_number, "width": pixmap.width, "height": pixmap.height, "image": image_name, "scale": 1.5})
            entries = _page_fragments(page)
            column_starts = _column_starts(entries, page.rect.width)
            page_columns = [f"column-{index}" for index in range(len(column_starts))]
            for column in ["full", *page_columns]:
                current_field_by_column.setdefault(column, "header")
                section_context_by_column.setdefault(column, "header")
                has_seen_recognized_section_by_column.setdefault(column, False)
                column_entries = [
                    (rect, text) for rect, text in entries
                    if _column_for(rect, page.rect.width, column_starts) == column
                ]
                for rect, text in sorted(column_entries, key=lambda item: (item[0].y0, item[0].x0)):
                    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
                    detected = classifier.classify(first_line)
                    if (
                        not detected
                        and has_seen_recognized_section_by_column[column]
                        and _is_clear_unknown_heading(first_line)
                    ):
                        detected = "other"
                    is_heading = detected is not None
                    if detected:
                        current_field_by_column[column] = detected
                        section_context_by_column[column] = detected
                        if detected != "other":
                            has_seen_recognized_section_by_column[column] = True
                        if column == "full":
                            for other_column in page_columns:
                                current_field_by_column[other_column] = detected
                                section_context_by_column[other_column] = detected
                                has_seen_recognized_section_by_column[other_column] = detected != "other"
                    field = current_field_by_column[column]
                    section_context = section_context_by_column[column]
                    classification_reason = "explicit section heading" if is_heading else "section context"
                    if section_context == "experience_projects" and not is_heading:
                        field, classification_reason = classify_mixed_experience_project_entry(text)
                    blocks.append({
                        "id": len(blocks) + 1,
                        "page": page_number,
                        "column": column,
                        "bbox": _rect_dict(rect),
                        "field": field,
                        "field_label": FIELD_LABELS[field],
                        "action": FIELD_ACTIONS[field],
                        "section_context": section_context,
                        "classification_reason": classification_reason,
                        "is_section_heading": is_heading,
                        "text": text,
                    })

    _route_explicit_experience_project_sections(blocks)

    regions: list[dict[str, Any]] = []
    active: list[dict[str, Any]] = []
    active_page: int | None = None
    active_column: str | None = None
    active_field: str | None = None
    for block in blocks:
        if active and (block["page"] != active_page or block["column"] != active_column or block["field"] != active_field):
            regions.append({"page": active_page, "column": active_column, "field": active_field, "field_label": FIELD_LABELS[active_field], "action": FIELD_ACTIONS[active_field], "bbox": _union([item["bbox"] for item in active]), "block_ids": [item["id"] for item in active]})
            active = []
        active.append(block)
        active_page, active_column, active_field = block["page"], block["column"], block["field"]
    if active:
        regions.append({"page": active_page, "column": active_column, "field": active_field, "field_label": FIELD_LABELS[active_field], "action": FIELD_ACTIONS[active_field], "bbox": _union([item["bbox"] for item in active]), "block_ids": [item["id"] for item in active]})

    scaled_regions = []
    for region in regions:
        bbox = {key: round(value * 1.5, 2) for key, value in region["bbox"].items()}
        scaled_regions.append({**region, "bbox": bbox})
    _write_json(output / "01-layout-blocks.json", blocks)
    _write_json(output / "02-field-regions.json", regions)
    (output / "03-layout-overlay.html").write_text(_overlay_html(pages, scaled_regions), encoding="utf-8")
    summary = {"page_count": len(pages), "block_count": len(blocks), "region_count": len(regions), "fields": sorted({item["field"] for item in regions})}
    _write_json(output / "04-layout-summary.json", summary)
    return summary
