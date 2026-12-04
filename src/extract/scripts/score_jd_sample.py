"""Score a private JD run against a frozen source-derived reference."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

os.environ["LLM_ENV_ONLY"] = "1"
ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "src/extract/src"):
    sys.path.insert(0, str(path))
from jd_extraction.evaluation import evaluate_case, summarize  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", required=True, type=Path)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overrides", type=Path)
    args = parser.parse_args()
    private = (ROOT / "data/private").resolve()
    if any(not path.resolve().is_relative_to(private) for path in
           (args.gold, args.run, args.output, *([args.overrides] if args.overrides else []))):
        parser.error("All evidence must remain under data/private")
    reference = json.loads(args.gold.read_text(encoding="utf-8"))
    overrides = json.loads(args.overrides.read_text(encoding="utf-8")) if args.overrides else {}
    rows = []
    run_report = json.loads((args.run / "run-report.json").read_text(encoding="utf-8"))
    for run_row in run_report["results"]:
        case_id = run_row["case_id"]
        path = args.run / case_id / "normalized-jd.json"
        normalized = json.loads(path.read_text(encoding="utf-8")) if run_row["status"] == "normalized" else {}
        result = evaluate_case(reference["cases"][case_id], normalized, overrides.get(case_id))
        rows.append({"case_id": case_id, "status": run_row["status"], **result})
    report = {"gold_sha256": hashlib.sha256(args.gold.read_bytes()).hexdigest(),
              "protocol": reference["protocol"], "summary": summarize(rows),
              "normalized_documents": sum(row["status"] == "normalized" for row in rows),
              "successful_extractions_only": summarize([row for row in rows if row["status"] == "normalized"]),
              "results": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
