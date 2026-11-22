"""Normalize a private JD corpus without exposing its text in console output.

The script is intentionally local-only: input/output paths normally point into
``data/private/jd`` and must never be committed. Gemini receives only the
sanitized matchable portions produced by ``normalize_jd_text``.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import sys
import time
from pathlib import Path

_EXTRACT_ROOT = Path(__file__).resolve().parents[1]
_REPOSITORY_ROOT = _EXTRACT_ROOT.parents[1]
for _path in (str(_REPOSITORY_ROOT), str(_EXTRACT_ROOT / "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from jd_extraction.parser import (  # noqa: E402
    JDParserBlocked,
    JDValidationError,
    load_and_normalize,
    sanitize_jd_text_for_llm,
)


SUPPORTED_SUFFIXES = {".md", ".txt", ".json"}


def source_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def holdout_digests(digests: list[str], holdout_percent: int) -> set[str]:
    """Create an exact, stable split without keeping source filenames in reports."""
    unique = sorted(set(digests))
    holdout_size = round(len(unique) * holdout_percent / 100)
    return set(unique[:holdout_size])


def discover(input_dir: Path) -> list[Path]:
    return sorted(path for path in input_dir.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES)


def safe_error_code(exc: Exception) -> str:
    """Return a non-sensitive aggregate error category for corpus reports."""
    message = str(exc).casefold()
    if "needs minimum_years" in message:
        return "experience_missing_years"
    if "alternatives are only valid" in message:
        return "unsupported_alternative_criterion"
    if "minimum_matches" in message:
        return "invalid_choice_group"
    if "job_profile.title" in message:
        return "missing_job_title"
    if "review requirement" in message:
        return "invalid_review_requirement"
    if "requirement" in message:
        return "invalid_requirement"
    return type(exc).__name__


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize a private JD corpus with the approved JD parser")
    parser.add_argument("--input-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--holdout-percent", type=int, default=25)
    parser.add_argument("--limit", type=int, default=0, help="Maximum files to process; 0 processes every file")
    parser.add_argument(
        "--include-holdout",
        action="store_true",
        help="Also normalize holdout documents; use only for a final evaluation run",
    )
    parser.add_argument(
        "--only-holdout",
        action="store_true",
        help="Normalize only the holdout split for a final evaluation run",
    )
    parser.add_argument(
        "--normalization-attempts",
        type=int,
        default=2,
        help="Retry a JD only when its LLM response fails schema validation",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Keep existing normalized JSON and retry only documents without output",
    )
    parser.add_argument("--dry-run", action="store_true", help="Check filtering and corpus split without calling Gemini")
    args = parser.parse_args()
    if not 0 <= args.holdout_percent <= 100:
        parser.error("--holdout-percent must be between 0 and 100")
    if args.normalization_attempts < 1:
        parser.error("--normalization-attempts must be at least 1")
    if args.only_holdout:
        args.include_holdout = True
    if not args.input_dir.is_dir():
        parser.error("--input-dir must be an existing directory")

    paths = discover(args.input_dir)
    if args.limit:
        paths = paths[:args.limit]
    sources = [(path, source_digest(path)) for path in paths]
    holdout = holdout_digests([digest for _, digest in sources], args.holdout_percent)
    rows: list[dict[str, object]] = []
    errors: Counter[str] = Counter()
    counts = {
        "development": 0, "holdout": 0, "held_out": 0,
        "normalized": 0, "blocked": 0, "invalid": 0,
    }
    for path, digest in sources:
        split = "holdout" if digest in holdout else "development"
        counts[split] += 1
        if split == "development" and args.only_holdout:
            rows.append({"source_sha256": digest, "split": split, "status": "not_selected"})
            continue
        if split == "holdout" and not args.include_holdout:
            counts["held_out"] += 1
            rows.append({"source_sha256": digest, "split": split, "status": "held_out"})
            continue
        destination = args.output_dir / digest / "normalized-jd.json"
        if args.resume and destination.is_file():
            counts["normalized"] += 1
            rows.append({"source_sha256": digest, "split": split, "status": "normalized_cached"})
            continue
        try:
            # Validate that a non-empty, privacy-filtered prompt can be formed.
            if path.suffix.lower() != ".json":
                sanitize_jd_text_for_llm(path.read_text(encoding="utf-8"))
            if args.dry_run:
                rows.append({"source_sha256": digest, "split": split, "status": "ready"})
                continue
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            counts["invalid"] += 1
            rows.append({"source_sha256": digest, "split": split, "status": "invalid"})
            continue

        try:
            for attempt in range(1, args.normalization_attempts + 1):
                try:
                    normalized = load_and_normalize(path)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
                    counts["normalized"] += 1
                    rows.append({
                        "source_sha256": digest, "split": split,
                        "status": "normalized", "attempts": attempt,
                    })
                    break
                except JDValidationError:
                    if attempt == args.normalization_attempts:
                        raise
                    time.sleep(attempt)
        except JDParserBlocked:
            counts["blocked"] += 1
            rows.append({"source_sha256": digest, "split": split, "status": "blocked"})
        except (JDValidationError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            counts["invalid"] += 1
            errors[safe_error_code(exc)] += 1
            rows.append({
                "source_sha256": digest, "split": split, "status": "invalid",
                "error_code": safe_error_code(exc),
            })

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "corpus-manifest.json").write_text(
        json.dumps({
            "total": len(paths), "holdout_percent": args.holdout_percent,
            "counts": counts, "error_counts": dict(errors), "documents": rows,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({"total": len(paths), "counts": counts}, ensure_ascii=False))
    return 0 if not counts["blocked"] and not counts["invalid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
