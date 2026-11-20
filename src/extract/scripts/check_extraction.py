from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cv_extraction.contract.schema import validate_payload
from cv_extraction.contract.timeline import validate_timeline_v2


def validate_cv_json(payload: dict[str, object]) -> list[str]:
    if not isinstance(payload, dict):
        return ["payload_must_be_object"]
    if "schema_version" not in payload:
        return validate_timeline_v2(payload)
    return validate_payload(payload)


def check_directory(input_dir: Path) -> dict[str, object]:
    rows = []
    for path in sorted(input_dir.glob("*.json")):
        # Reports are runtime artifacts and must not be validated as CV files
        # when the output report is written into the same directory.
        if path.name == "manifest.json" or path.name.startswith("qa-report"):
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            errors = validate_cv_json(payload)
            uncertain = len(payload.get("uncertain_fields", []))
            status = "FAIL" if errors else ("REVIEW" if uncertain else "PASS")
        except (OSError, json.JSONDecodeError) as exc:
            errors, uncertain, status = [str(exc)], 0, "FAIL"
        rows.append({"document_id": path.stem, "status": status, "errors": errors, "uncertain_fields": uncertain})
    counts = {status: sum(row["status"] == status for row in rows) for status in ("PASS", "REVIEW", "FAIL")}
    return {"total": len(rows), "counts": counts, "documents": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate extracted CV JSON files")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = check_directory(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"total": report["total"], "counts": report["counts"]}))
    return 0 if report["counts"]["FAIL"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
