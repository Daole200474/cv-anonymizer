"""Create local-only Grid-zone section-text JSON from review artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

EXTRACT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = EXTRACT_ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(EXTRACT_ROOT / "src"))

from cv_extraction.pipeline.stages import extract_grid_zone_sections  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest_path = args.review_root / "batch-manifest.json"
    if not manifest_path.is_file():
        raise SystemExit("GRID_ZONE_BATCH_MANIFEST_NOT_FOUND")
    if args.output.exists() and any(args.output.iterdir()):
        raise SystemExit("GRID_ZONE_OUTPUT_MUST_BE_EMPTY")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    completed = 0
    for item in manifest["documents"]:
        if item.get("status") != "SUCCESS":
            continue
        document_id = str(item["document_id"])
        blocks_path = args.review_root / document_id / "09-grid-zone-text-blocks.json"
        if not blocks_path.is_file():
            raise SystemExit("GRID_ZONE_TEXT_BLOCKS_NOT_FOUND")
        blocks = json.loads(blocks_path.read_text(encoding="utf-8"))
        payload = extract_grid_zone_sections(document_id, blocks)
        (args.output / f"{document_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        completed += 1
    (args.output / "manifest.json").write_text(
        json.dumps({"reader": "grid_zone", "document_count": completed, "review_required": True}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"document_count": completed, "reader": "grid_zone"}))


if __name__ == "__main__":
    main()
