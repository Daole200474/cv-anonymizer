"""Run a preselected, local-only JD sample through the real parser.

The manifest and all model/source artifacts must remain under data/private.
Only case IDs, status codes and aggregate counts are printed.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

os.environ["LLM_ENV_ONLY"] = "1"
ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "src/extract/src"):
    sys.path.insert(0, str(path))

from jd_extraction.parser import load_and_normalize, provider_from_environment  # noqa: E402


def run_case(row: dict, output: Path) -> dict:
    start = time.monotonic()
    case_id = row["case_id"]
    destination = output / case_id
    class RecordingParser:
        def parse(self, text: str) -> dict:
            payload = provider_from_environment().parse(text)
            (destination / "model-output.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8",
            )
            return payload

    try:
        destination.mkdir(parents=True, exist_ok=True)
        raw = Path(row["source_path"]).read_text(encoding="utf-8-sig")
        if hashlib.sha256(raw.encode()).hexdigest() != row["sha256"]:
            return {"case_id": case_id, "split": row["split"], "status": "source_changed"}
        normalized = load_and_normalize(Path(row["source_path"]), parser=RecordingParser())
        (destination / "normalized-jd.json").write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        status = "normalized"
        counts = {"requirements": len(normalized["requirements"]),
                  "review": len(normalized["review_requirements"]),
                  "responsibilities": len(normalized["responsibilities"])}
    except Exception as exc:
        status = "failed"
        counts = {"error_code": type(exc).__name__}
        if match := re.search(r"Gemini HTTP (\d{3})", str(exc)):
            counts["http_status"] = int(match.group(1))
        if "API_KEY_INVALID" in str(exc):
            counts["provider_reason"] = "API_KEY_INVALID"
    return {"case_id": case_id, "split": row["split"], "status": status,
            "seconds": round(time.monotonic() - start, 2), **counts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--split", choices=("development", "holdout"), required=True)
    parser.add_argument("--workers", type=int, default=2, choices=(1, 2))
    args = parser.parse_args()
    private = (ROOT / "data/private").resolve()
    if not args.manifest.resolve().is_relative_to(private) or not args.output.resolve().is_relative_to(private):
        parser.error("Manifest and output must remain in data/private")
    rows = json.loads(args.manifest.read_text(encoding="utf-8"))["documents"]
    rows = [row for row in rows if row["split"] == args.split]
    for row in rows:
        if not Path(row["source_path"]).resolve().is_relative_to((private / "jd/raw").resolve()):
            parser.error("Sources must remain in data/private/jd/raw")
        if not row["case_id"].startswith("jd-") or not row["case_id"][3:].isdigit():
            parser.error("Case IDs must use jd-NN")
    if args.output.exists():
        parser.error("Use a fresh output directory to preserve earlier evidence")
    args.output.mkdir(parents=True)
    code_hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in (ROOT / "src/extract/src/jd_extraction").glob("*.py")}
    configured = provider_from_environment().model
    os.environ["LLM_FALLBACK_MODELS"] = configured
    os.environ.setdefault("LLM_RETRY_ATTEMPTS", "3")
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = [pool.submit(run_case, row, args.output) for row in rows]
        for future in as_completed(pending):
            result = future.result()
            results.append(result)
            print(json.dumps(result), flush=True)
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "model": configured,
              "split": args.split, "results": sorted(results, key=lambda row: row["case_id"]),
              "source_code_sha256": code_hashes,
              "source_unchanged_during_run": all(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
                                                 for name, digest in code_hashes.items())}
    (args.output / "run-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["source_unchanged_during_run"] and all(row["status"] == "normalized" for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
