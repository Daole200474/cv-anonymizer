"""One-command schema v1.0 extractor for anonymized CVs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cv_extraction.extractor import SectionClassifier, extract_blocks, extract_document, split_sections
from cv_extraction.llm_extract import MockProvider, extract_by_sections, provider_from_environment
from cv_extraction.schema import normalize_payload, preserve_placeholders, validate_payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--provider", choices=("mock", "gemini"), default="mock")
    parser.add_argument("--model", default=None)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    classifier = SectionClassifier(None)
    provider = MockProvider() if args.provider == "mock" else provider_from_environment()
    rows = []
    for source in sorted(args.input.glob("*.pdf")):
        lines = extract_blocks(source)
        payload = normalize_payload(extract_document(source, classifier), document_id=source.stem)
        sections = {key: "\n".join(value) for key, value in split_sections(lines, classifier).items() if key in payload}
        payload = preserve_placeholders(extract_by_sections(payload, sections, provider), "\n".join(lines))
        errors = validate_payload(payload, "\n".join(lines))
        destination = args.output / f"{source.stem}.json"
        destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        rows.append({"document_id": source.stem, "status": "PASS" if not errors else "FAIL", "errors": errors})
    (args.output / "manifest.json").write_text(json.dumps({"schema_version": "1.0", "provider": args.provider, "documents": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"processed": len(rows), "failed": sum(row["status"] == "FAIL" for row in rows), "output": str(args.output)}))
    return 0 if all(row["status"] == "PASS" for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
