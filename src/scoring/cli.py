from __future__ import annotations

import argparse
import json
from pathlib import Path

from .rubric import score_directory


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cv-dir", type=Path, required=True)
    parser.add_argument("--jd", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = score_directory(args.cv_dir, args.jd)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"scored={len(results)} output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
