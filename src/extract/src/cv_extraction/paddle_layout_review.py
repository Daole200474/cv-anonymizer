"""Local Paddle layout detection review for anonymized CV PDFs.

This module detects document-layout regions, not recruitment fields. The
semantic field classifier runs later, after text has been assigned to a region.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pymupdf


MODEL_NAME = "PP-DocLayout_plus-L"
PROVIDER_NAME = "paddle_pp_doclayout_plus_l"
_PALETTE = ("#175e91", "#25684a", "#8b3d66", "#a04a36", "#755724", "#176b77", "#805d19")


class PaddleLayoutUnavailableError(RuntimeError):
    """Raised when the optional local Paddle layout dependency is unavailable."""


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _bbox(coordinate: Any) -> dict[str, float]:
    """Normalize Paddle's xyxy layout coordinate to a JSON-safe rectangle."""
    if not isinstance(coordinate, (list, tuple)) or len(coordinate) != 4:
        raise ValueError("PADDLE_LAYOUT_BOX_INVALID")
    x0, y0, x1, y1 = (float(value) for value in coordinate)
    if x1 < x0 or y1 < y0:
        raise ValueError("PADDLE_LAYOUT_BOX_INVALID")
    return {"x0": round(x0, 2), "y0": round(y0, 2), "x1": round(x1, 2), "y1": round(y1, 2)}


def _reading_order(regions: list[dict[str, Any]]) -> None:
    """Set a stable visual reading order within each page for later assignment."""
    for page in sorted({int(region["page"]) for region in regions}):
        ordered = sorted(
            (region for region in regions if region["page"] == page),
            key=lambda region: (region["bbox"]["y0"], region["bbox"]["x0"], region["id"]),
        )
        for order, region in enumerate(ordered, start=1):
            region["reading_order"] = order


def _overlay_html(pages: list[dict[str, Any]], regions: list[dict[str, Any]]) -> str:
    payload = json.dumps({"pages": pages, "regions": regions, "palette": _PALETTE}, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Paddle layout-region review</title><style>
:root{{color-scheme:light;--ink:#182536;--muted:#526476;--line:#c9d5e1}} *{{box-sizing:border-box}}
body{{margin:0;background:#f4f7fa;color:var(--ink);font:15px/1.5 Arial,sans-serif}} header{{background:#fff;border-bottom:1px solid var(--line);padding:20px max(20px,calc((100% - 1180px)/2))}}
h1{{margin:0;font-size:22px}} p{{margin:6px 0 0;color:var(--muted)}} main{{max-width:1180px;margin:auto;padding:24px 20px 48px}}
.legend{{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}} .legend-item{{--color:#526476;border:1px solid var(--line);border-left:4px solid var(--color);padding:4px 8px;background:#fff;font-size:12px;color:var(--ink)}}
.page{{position:relative;margin:0 auto 28px;background:#fff;border:1px solid var(--line);width:fit-content;max-width:100%;overflow:auto}} .page img{{display:block;max-width:100%;height:auto}}
.region{{--color:#526476;position:absolute;border:2px solid var(--color);background:color-mix(in srgb,var(--color) 12%,transparent);pointer-events:none}} .tag{{position:absolute;top:-21px;left:-2px;background:var(--color);color:#fff;font-size:11px;line-height:18px;padding:0 5px;white-space:nowrap}}
@media(max-width:600px){{header{{padding:16px}}main{{padding:16px}}h1{{font-size:19px}}}}
</style></head><body><header><h1>Paddle layout-region review</h1><p>Đây là vùng bố cục do model phát hiện. Nhãn field CV chỉ được gán ở bước đọc và phân loại tiếp theo.</p></header><main><div id="legend" class="legend" aria-label="Layout type color legend"></div><div id="pages"></div></main>
<script>const data={payload};const color=(label)=>data.palette[[...new Set(data.regions.map(x=>x.layout_type))].indexOf(label)%data.palette.length];const host=document.getElementById('pages'),legend=document.getElementById('legend');for(const label of [...new Set(data.regions.map(x=>x.layout_type))]){{const e=document.createElement('span');e.className='legend-item';e.style.setProperty('--color',color(label));e.textContent=label;legend.append(e)}}for(const page of data.pages){{const wrap=document.createElement('section');wrap.className='page';wrap.style.width=page.width+'px';wrap.style.height=page.height+'px';const image=document.createElement('img');image.src=page.image;image.width=page.width;image.height=page.height;image.alt='Rendered anonymized CV page '+page.page;wrap.append(image);for(const r of data.regions.filter(x=>x.page===page.page)){{const e=document.createElement('div');e.className='region';e.style.setProperty('--color',color(r.layout_type));e.style.left=r.bbox.x0+'px';e.style.top=r.bbox.y0+'px';e.style.width=(r.bbox.x1-r.bbox.x0)+'px';e.style.height=(r.bbox.y1-r.bbox.y0)+'px';const tag=document.createElement('span');tag.className='tag';tag.textContent=r.layout_type+' '+Math.round(r.confidence*100)+'%';e.append(tag);wrap.append(e)}}host.append(wrap)}};</script></body></html>"""


def _create_layout_model() -> Any:
    """Create the local Paddle model with oneDNN disabled on Windows CPU."""
    os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "False")
    try:
        from paddlex import create_model
    except ImportError as error:
        raise PaddleLayoutUnavailableError(
            "PADDLE_LAYOUT_DEPENDENCY_MISSING: install paddleocr and paddlepaddle in src/extract/.venv"
        ) from error
    return create_model(MODEL_NAME)


def build_paddle_layout_review(
    source: Path,
    output: Path,
    *,
    min_confidence: float = 0.3,
    semantic_model_dir: Path | None = None,
    layout_model: Any | None = None,
) -> dict[str, Any]:
    """Render an anonymized PDF and write Paddle layout regions plus an overlay."""
    if not 0.0 <= min_confidence <= 1.0:
        raise ValueError("MIN_CONFIDENCE_MUST_BE_BETWEEN_0_AND_1")
    output.mkdir(parents=True, exist_ok=True)
    pages: list[dict[str, Any]] = []
    rendered_pages: list[tuple[int, Path]] = []
    with pymupdf.open(source) as document:
        for page_number, page in enumerate(document, start=1):
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False)
            image_name = f"page-{page_number}.png"
            image_path = output / image_name
            pixmap.save(image_path)
            pages.append({"page": page_number, "width": pixmap.width, "height": pixmap.height, "image": image_name, "scale": 1.5})
            rendered_pages.append((page_number, image_path))

    model = layout_model or _create_layout_model()
    regions: list[dict[str, Any]] = []
    for page_number, image_path in rendered_pages:
        result = next(model.predict(str(image_path)))
        payload = result.json
        details = payload.get("res", payload) if isinstance(payload, dict) else {}
        for item in details.get("boxes", []):
            score = float(item.get("score", 0.0))
            if score < min_confidence:
                continue
            regions.append({
                "id": len(regions) + 1,
                "page": page_number,
                "bbox": _bbox(item.get("coordinate")),
                "layout_type": str(item.get("label", "unknown")),
                "confidence": round(score, 4),
                "provider": PROVIDER_NAME,
                "model": MODEL_NAME,
            })
    paddle_region_count = len(regions)
    from .semantic_layout import build_semantic_field_review

    semantic_summary = build_semantic_field_review(
        source,
        output,
        pages=pages,
        layout_regions=regions,
        model_dir=semantic_model_dir,
    )
    _reading_order(regions)
    _write_json(output / "01-layout-regions.json", regions)
    (output / "02-layout-overlay.html").write_text(_overlay_html(pages, regions), encoding="utf-8")
    summary = {
        "provider": PROVIDER_NAME,
        "model": MODEL_NAME,
        "page_count": len(pages),
        "region_count": paddle_region_count,
        "fallback_region_count": len(regions) - paddle_region_count,
        "total_layout_region_count": len(regions),
        "min_confidence": min_confidence,
        "layout_types": sorted({str(region["layout_type"]) for region in regions}),
        **semantic_summary,
    }
    _write_json(output / "03-layout-summary.json", summary)
    return summary
