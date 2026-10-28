from __future__ import annotations

import argparse
from pathlib import Path

from extractor import extract_directory

BASE_DIR = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract structured JSON from anonymized CV PDFs")
    parser.add_argument("--input", type=Path, default=BASE_DIR / "../../data/private/anonymized")
    parser.add_argument("--output", type=Path, default=BASE_DIR / "../../data/private/extracted")
    parser.add_argument("--model", type=Path, default=BASE_DIR / "models/paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument(
        "--reader",
        choices=("auto", "docling", "mineru", "pymupdf"),
        default="auto",
        help="PDF layout reader; auto tries Docling, MinerU, then PyMuPDF",
    )
    args = parser.parse_args()
    outputs = extract_directory(
        args.input.resolve(), args.output.resolve(), args.model.resolve(), reader=args.reader
    )
    print(f"extracted={len(outputs)} output={args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
