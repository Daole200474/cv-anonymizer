from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pymupdf

EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d .()-]{7,}\d)(?!\d)")


def scan(path: Path) -> dict[str, object]:
    doc = pymupdf.open(path)
    text = "\n".join(page.get_text() for page in doc)
    doc.close()
    return {"file": path.name, "status": "FAIL" if EMAIL.search(text) or PHONE.search(text) else "PASS", "email_matches": EMAIL.findall(text), "phone_matches": PHONE.findall(text)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [scan(path) for path in sorted(args.input.glob("*.pdf"))]
    report = {"total": len(rows), "leaks": sum(row["status"] == "FAIL" for row in rows), "files": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"total": report["total"], "leaks": report["leaks"]}))
    return 0 if report["leaks"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
