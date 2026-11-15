"""Generate local-only field-region evidence for one anonymized CV PDF."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

EXTRACT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = EXTRACT_ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(EXTRACT_ROOT / "src"))

from cv_extraction.layout_review import build_layout_review  # noqa: E402
from cv_extraction.paddle_layout_review import build_paddle_layout_review  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=EXTRACT_ROOT / "models" / "paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument(
        "--layout-provider",
        choices=("paddle", "rules"),
        default="paddle",
        help="paddle detects visual layout regions; rules keeps the previous field-region review.",
    )
    parser.add_argument("--min-confidence", type=float, default=0.3)
    args = parser.parse_args()
    if args.input.suffix.lower() != ".pdf" or not args.input.is_file():
        raise SystemExit("INPUT_MUST_BE_ANONYMIZED_PDF")
    if args.layout_provider == "paddle":
        summary = build_paddle_layout_review(
            args.input.resolve(),
            args.output.resolve(),
            min_confidence=args.min_confidence,
            semantic_model_dir=args.model,
        )
    else:
        summary = build_layout_review(args.input.resolve(), args.output.resolve(), model_dir=args.model)
    print(json.dumps({"status": "SUCCESS", "layout_provider": args.layout_provider, "output": str(args.output.resolve()), **summary}))


if __name__ == "__main__":
    main()
