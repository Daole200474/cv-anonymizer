"""Create local-only Paddle field overlays for every anonymized CV in one folder."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXTRACT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = EXTRACT_ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(EXTRACT_ROOT / "src"))

from cv_extraction.paddle_layout_review import _create_layout_model, build_paddle_layout_review  # noqa: E402


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _structural_qa(document_output: Path) -> dict[str, Any]:
    """Check artifact integrity without reading or exporting CV text."""
    layout_regions = json.loads((document_output / "01-layout-regions.json").read_text(encoding="utf-8"))
    blocks = json.loads((document_output / "04-region-text-blocks.json").read_text(encoding="utf-8"))
    field_regions = json.loads((document_output / "05-field-regions.json").read_text(encoding="utf-8"))
    mapped_blocks = sum(block.get("source_layout_region_id") is not None for block in blocks)
    referenced_blocks = {block_id for region in field_regions for block_id in region["block_ids"]}
    invalid_regions = sum(
        region["bbox"]["x0"] >= region["bbox"]["x1"]
        or region["bbox"]["y0"] >= region["bbox"]["y1"]
        or not region["block_ids"]
        for region in field_regions
    )
    return {
        "mapping_rate": round(mapped_blocks / max(len(blocks), 1), 4),
        "orphan_block_count": len({block["id"] for block in blocks} - referenced_blocks),
        "invalid_field_region_count": invalid_regions,
        "fallback_region_count": sum(region.get("provider") == "pymupdf_text_fallback" for region in layout_regions),
        "grid_overlay_exists": document_output.joinpath("08-grid-zone-field-overlay.html").is_file(),
        "manual_semantic_review": "PENDING",
    }


def _index_html(manifest: dict[str, Any]) -> str:
    rows = "".join(
        "<tr><td>{id}</td><td>{status}</td><td>{pages}</td><td>{regions}</td><td>{coverage}</td><td>{fields}</td>"
        "<td><a href=\"{id}/06-field-overlay.html\">Baseline field overlay</a></td>"
        "<td><a href=\"{id}/08-grid-zone-field-overlay.html\">Grid-zone overlay</a></td>"
        "<td><a href=\"{id}/02-layout-overlay.html\">Layout overlay</a></td></tr>".format(
            id=item["document_id"],
            status=item["status"],
            pages=item.get("page_count", "-"),
            regions=item.get("field_region_count", "-"),
            coverage=item.get("qa", {}).get("mapping_rate", "-"),
            fields=", ".join(item.get("fields", [])),
        )
        for item in manifest["documents"]
    )
    return f"""<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\"><title>CV layout batch review</title>
<style>body{{margin:32px auto;max-width:1180px;color:#182536;font:15px/1.5 Arial,sans-serif}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #c9d5e1;padding:9px;text-align:left;vertical-align:top}}th{{background:#f4f7fa}}a{{color:#175e91}}</style>
</head><body><h1>CV layout batch review</h1><p>Created locally at {manifest['created_at']}. Review each field overlay before treating it as extraction evidence.</p>
<table><thead><tr><th>Document ID</th><th>Status</th><th>Pages</th><th>Field regions</th><th>Text coverage</th><th>Detected fields</th><th>Baseline review</th><th>Grid-zone review</th><th>Raw layout</th></tr></thead><tbody>{rows}</tbody></table></body></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=EXTRACT_ROOT / "models" / "paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument("--min-confidence", type=float, default=0.3)
    args = parser.parse_args()
    if not args.input_dir.is_dir():
        raise SystemExit("INPUT_DIR_MUST_BE_ANONYMIZED_CV_DIRECTORY")
    pdfs = sorted(args.input_dir.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("NO_ANONYMIZED_PDFS_FOUND")
    args.output.mkdir(parents=True, exist_ok=True)
    model = _create_layout_model()
    documents: list[dict[str, Any]] = []
    for source in pdfs:
        document_output = args.output / source.stem
        try:
            summary = build_paddle_layout_review(
                source,
                document_output,
                min_confidence=args.min_confidence,
                semantic_model_dir=args.model,
                layout_model=model,
            )
            documents.append({
                "document_id": source.stem,
                "status": "SUCCESS",
                **summary,
                "qa": _structural_qa(document_output),
            })
        except Exception as error:  # noqa: BLE001 - continue QA batch after one local document failure
            documents.append({"document_id": source.stem, "status": "ERROR", "error_type": type(error).__name__})
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "provider": "paddle_pp_doclayout_plus_l",
        "document_count": len(documents),
        "success_count": sum(item["status"] == "SUCCESS" for item in documents),
        "error_count": sum(item["status"] == "ERROR" for item in documents),
        "structural_failure_count": sum(
            item.get("qa", {}).get("orphan_block_count", 0) > 0
            or item.get("qa", {}).get("invalid_field_region_count", 0) > 0
            or item.get("grid_orphan_block_count", 0) > 0
            or item.get("grid_invalid_field_region_count", 0) > 0
            for item in documents
        ),
        "documents": documents,
    }
    _write_json(args.output / "batch-manifest.json", manifest)
    (args.output / "index.html").write_text(_index_html(manifest), encoding="utf-8")
    print(json.dumps({key: manifest[key] for key in ("document_count", "success_count", "error_count")}))


if __name__ == "__main__":
    main()
