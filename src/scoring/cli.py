from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from .jd import DEFAULT_WEIGHTS, JDParserBlocked, MockJDParser, load_and_normalize
from .report import write_normalized_jd, write_report
from .rubric import score_directory


def _weights(value: str | None) -> dict[str, float] | None:
    if not value:
        return None
    parsed = json.loads(value)
    return {key: float(number) for key, number in parsed.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize a JD and score extracted CV JSON files")
    parser.add_argument("--cv-dir", type=Path, required=True)
    parser.add_argument("--jd", type=Path, required=True, help="Canonical JD JSON or TXT/Markdown")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--weights-json", help="Weights JSON for TXT/Markdown JD input")
    parser.add_argument("--mock-jd-json", type=Path, help="Test-only mock parser payload for TXT input")
    parser.add_argument("--normalize-only", action="store_true", help="Only normalize and validate the JD; do not score CVs")
    args = parser.parse_args()

    parser_provider = None
    if args.mock_jd_json:
        parser_provider = MockJDParser(json.loads(args.mock_jd_json.read_text(encoding="utf-8")))
    try:
        jd = load_and_normalize(args.jd, parser=parser_provider, weights=_weights(args.weights_json))
    except JDParserBlocked as exc:
        raise SystemExit(f"PARSER_BLOCKED: {exc}") from exc
    if args.output_dir:
        output_dir = args.output_dir
    elif args.normalize_only:
        output_dir = Path("data/private/jd/normalized") / args.jd.stem
    else:
        output_dir = Path("data/private/scored") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.normalize_only:
        write_normalized_jd(output_dir, jd)
        print(f"normalized_jd={output_dir / 'normalized-jd.json'}")
        return 0
    results = score_directory(args.cv_dir, jd)
    write_report(output_dir, jd, results)
    print(f"normalized_jd={output_dir / 'normalized-jd.json'}")
    print(f"scored={len(results)} output={output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
