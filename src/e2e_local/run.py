from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from uuid import uuid4

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
EXTRACT = ROOT / "src" / "extract"
sys.path.insert(0, str(EXTRACT))
from extractor import SectionClassifier, extract_document  # noqa: E402
from schema import normalize_payload, validate_payload  # noqa: E402
from src.scoring.rubric import score_directory  # noqa: E402


def make_fixture(path: Path, index: int) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), f"[FULL_NAME] Synthetic Candidate {index}\n[EMAIL]\n[+84_PHONE]")
    page.insert_text((50, 150), "SUMMARY\nAnonymized QA engineer with API testing experience.")
    page.insert_text((50, 240), "EDUCATION\nBachelor of Information Technology\nGPA: 3.3/4.0\n[SCHOOL]")
    page.insert_text((50, 340), "SKILLS\nPython, SQL, Postman, Jira, Manual Testing")
    page.insert_text((50, 440), "EXPERIENCE\n[ORGANIZATION_1]\nManual Tester\n2024 - Present\nAPI testing and regression testing")
    page.insert_text((50, 540), "PROJECTS\nSynthetic QA project\nRole: Tester\nPostman, Jira")
    doc.save(path)
    doc.close()


def run(output_root: Path) -> dict[str, object]:
    input_dir = output_root / "anonymized"
    extract_dir = output_root / "extracted"
    report_dir = output_root / "reports"
    input_dir.mkdir(parents=True, exist_ok=True)
    extract_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    for index in range(1, 6):
        make_fixture(input_dir / f"{uuid4()}.pdf", index)
    jd = {"title": "Manual Tester", "required_skills": ["manual testing", "postman", "sql"], "preferred_skills": ["jira", "python"], "minimum_years_experience": 0, "weights": {"required_skills": 0.6, "preferred_skills": 0.2, "experience": 0.1, "education": 0.1}}
    jd_path = output_root / "synthetic-jd.json"
    jd_path.write_text(json.dumps(jd, indent=2), encoding="utf-8")
    classifier = SectionClassifier(None)
    validation: list[dict[str, object]] = []
    for source in sorted(input_dir.glob("*.pdf")):
        payload = normalize_payload(extract_document(source, classifier), document_id=source.stem)
        errors = validate_payload(payload, "\n".join(payload.get("skills", {}).get("technical_skills", [])))
        (extract_dir / f"{source.stem}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        validation.append({"document_id": source.stem, "status": "PASS" if not errors else "FAIL", "errors": errors})
    (extract_dir / "manifest.json").write_text(json.dumps({"input_count": 5, "schema_version": "1.0", "outputs": [x["document_id"] + ".json" for x in validation]}, indent=2), encoding="utf-8")
    scores = score_directory(extract_dir, jd_path)
    (report_dir / "scores.json").write_text(json.dumps(scores, ensure_ascii=False, indent=2), encoding="utf-8")
    status = "PASS" if all(item["status"] == "PASS" for item in validation) else "REVIEW"
    rows = "".join(f"<tr><td>{html.escape(str(item['document_id']))}</td><td>{item['status']}</td><td>{html.escape(str(item['errors']))}</td></tr>" for item in validation)
    (report_dir / "index.html").write_text(f"<h1>E2E local report</h1><p>Extract: {status}</p><table><tr><th>CV</th><th>Status</th><th>Errors</th></tr>{rows}</table>", encoding="utf-8")
    return {"extract_status": status, "input_count": 5, "report": str(report_dir / "index.html")}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the synthetic local E2E MVP")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "private" / "e2e-local")
    args = parser.parse_args()
    print(json.dumps(run(args.output.resolve()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
