from __future__ import annotations

import argparse
import sys
from pathlib import Path

EXTRACT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = EXTRACT_ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))
sys.path.insert(0, str(EXTRACT_ROOT / "src"))

from cv_extraction.pipeline.document import extract_directory  # noqa: E402

BASE_DIR = EXTRACT_ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract structured JSON from anonymized CV PDFs")
    parser.add_argument("--input", type=Path, default=BASE_DIR / "../../data/private/cv/anonymized")
    parser.add_argument("--output", type=Path, default=BASE_DIR / "../../data/private/cv/extracted")
    parser.add_argument("--model", type=Path, default=BASE_DIR / "models/paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument(
        "--reader",
        choices=("layout-gemini", "pymupdf", "baseline", "docling", "mineru", "auto"),
        default="layout-gemini",
        help="Default layout-gemini sends anonymized text to Gemini; other readers are local benchmarks",
    )
    parser.add_argument(
        "--llm", action="store_true",
        help="Enrich the deterministic result with Gemini using LLM_API_KEY",
    )
    parser.add_argument(
        "--workers", type=int, default=1,
        help="Optional parallel worker count for batch extraction (default: 1)",
    )
    parser.add_argument(
        "--resume", action="store_true",
        help="Skip CVs that already have a valid extracted JSON in the output directory",
    )
    args = parser.parse_args()
    if args.reader == "layout-gemini":
        print("WARNING: layout-gemini sends anonymized CV text to Gemini. Set LLM_API_KEY before running.", file=sys.stderr)
    outputs = extract_directory(
        args.input.resolve(), args.output.resolve(), args.model.resolve(),
        reader=args.reader, use_llm=args.llm, workers=max(1, args.workers),
        resume=args.resume,
    )
    print(f"extracted={len(outputs)} output={args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
