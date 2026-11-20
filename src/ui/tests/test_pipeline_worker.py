from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from src.ui import app as ui
from src.ui.pipeline_worker import process_submission


ROOT = Path(__file__).resolve().parents[3]


def _pdf_bytes(text: str) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((50, 72), text)
    return document.tobytes()


def test_scoring_retry_works_after_raw_upload_retention(tmp_path: Path):
    """A scoring retry uses persisted extraction, even after raw CV cleanup."""
    db_path = tmp_path / "runtime.sqlite3"
    runtime = tmp_path / "runtime"
    submission_id = "synthetic-submission"
    cv_path = ROOT / "src" / "scoring" / "examples" / "cv" / "candidate-qa.json"
    extracted_json = cv_path.read_text(encoding="utf-8")
    jd_json = {
        "jd_id": "synthetic-job",
        "job_profile": {"title": "QA Engineer", "role": "Manual Tester", "target_level": None},
        "requirements": [{"id": "skill-1", "criterion": "skills", "priority": "required", "name": "API Testing"}],
        "responsibilities": [],
        "weights": {"skills": 0.3, "tools": 0.25, "experience": 0.2, "projects": 0.1, "education_certifications": 0.1, "languages": 0.05},
        "scoring_policy": {}, "uncertain_fields": [],
        "source": {"type": "synthetic", "parser": "test", "confidence": 1.0},
    }

    with sqlite3.connect(db_path) as conn:
        conn.execute("create table jobs (id text primary key, jd_input text, jd_version integer)")
        conn.execute(
            """create table submissions (
                id text primary key, job_id text, path text, file_sha256 text,
                status text, extracted_json text, score real, score_json text,
                last_error text, updated_at text
            )"""
        )
        conn.execute(
            "insert into jobs values (?, ?, ?)",
            ("synthetic-job", json.dumps({"normalized": jd_json}), 1),
        )
        conn.execute(
            """insert into submissions
               (id, job_id, path, file_sha256, status, extracted_json, last_error)
               values (?, ?, ?, ?, ?, ?, ?)""",
            (
                submission_id,
                "synthetic-job",
                str(tmp_path / "expired-raw-upload.pdf"),
                "synthetic-sha256",
                "SCORING_FAILED",
                extracted_json,
                "synthetic prior scoring failure",
            ),
        )

    process_submission(submission_id, db_path=db_path, runtime=runtime, start_at="SCORING")

    with sqlite3.connect(db_path) as conn:
        status, score, error = conn.execute(
            "select status, score, last_error from submissions where id=?", (submission_id,)
        ).fetchone()
    assert status == "DONE"
    assert score is not None
    assert error is None


def test_anonymization_failure_is_not_reported_as_extraction_failure(tmp_path: Path):
    """A failure before an anonymized artifact exists remains at step 2."""
    db_path = tmp_path / "runtime.sqlite3"
    runtime = tmp_path / "runtime"
    with sqlite3.connect(db_path) as conn:
        conn.execute("create table jobs (id text primary key, jd_input text, jd_version integer)")
        conn.execute(
            """create table submissions (
                id text primary key, job_id text, path text, filename text,
                status text, last_error text, updated_at text
            )"""
        )
        conn.execute("insert into jobs values (?, ?, ?)", ("synthetic-job", "{}", 1))
        conn.execute(
            "insert into submissions values (?, ?, ?, ?, ?, ?, ?)",
            (
                "missing-source",
                "synthetic-job",
                str(tmp_path / "missing.pdf"),
                "missing.pdf",
                "RECEIVED",
                None,
                "",
            ),
        )

    process_submission("missing-source", db_path=db_path, runtime=runtime)

    with sqlite3.connect(db_path) as conn:
        status, error = conn.execute(
            "select status, last_error from submissions where id='missing-source'"
        ).fetchone()
    assert status == "ANONYMIZATION_FAILED"
    assert error == "SOURCE_FILE_MISSING"


def test_scoring_uses_submission_jd_version_snapshot(tmp_path: Path):
    """A pending submission must score against its own JD snapshot, not a later job edit."""
    db_path = tmp_path / "versioned-runtime.sqlite3"
    runtime = tmp_path / "runtime"
    submission_id = "versioned-submission"
    extracted_json = (ROOT / "src" / "scoring" / "examples" / "cv" / "candidate-qa.json").read_text(encoding="utf-8")
    base = {
        "jd_id": "synthetic-job", "job_profile": {"title": "QA Engineer", "role": None, "target_level": None},
        "responsibilities": [], "weights": {"skills": 0.3, "tools": 0.25, "experience": 0.2, "projects": 0.1, "education_certifications": 0.1, "languages": 0.05},
        "scoring_policy": {}, "uncertain_fields": [], "source": {"type": "synthetic", "parser": "test", "confidence": 1.0},
    }
    v1 = {**base, "requirements": [{"id": "v1-skill", "criterion": "skills", "priority": "required", "name": "API Testing"}]}
    v2 = {**base, "requirements": [{"id": "v2-skill", "criterion": "skills", "priority": "required", "name": "Unrelated requirement"}]}
    with sqlite3.connect(db_path) as conn:
        conn.execute("create table jobs (id text primary key, jd_input text, jd_version integer)")
        conn.execute("create table jd_versions (id text primary key, normalized_json text)")
        conn.execute("""create table submissions (
            id text primary key, job_id text, path text, file_sha256 text, status text,
            extracted_json text, score real, score_json text, last_error text, updated_at text,
            jd_version_id text
        )""")
        conn.execute("insert into jobs values (?, ?, ?)", ("synthetic-job", json.dumps({"normalized": v2}), 2))
        conn.execute("insert into jd_versions values (?, ?)", ("synthetic-job:v1", json.dumps(v1)))
        conn.execute(
            "insert into submissions (id,job_id,path,file_sha256,status,extracted_json,jd_version_id) values (?,?,?,?,?,?,?)",
            (submission_id, "synthetic-job", str(tmp_path / "expired.pdf"), "synthetic-sha256", "SCORING_FAILED", extracted_json, "synthetic-job:v1"),
        )

    process_submission(submission_id, db_path=db_path, runtime=runtime, start_at="SCORING")

    with sqlite3.connect(db_path) as conn:
        stored = conn.execute("select status,score_json from submissions where id=?", (submission_id,)).fetchone()
    result = json.loads(stored[1])
    assert stored[0] == "DONE"
    assert result["requirement_results"][0]["requirement"] == "API Testing"


def test_synthetic_pdf_submission_runs_the_complete_pipeline(tmp_path: Path, monkeypatch):
    """The public upload route reaches anonymization, layout-Gemini extraction and scoring."""
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(ui, "DB_PATH", runtime / "ui.sqlite3")
    monkeypatch.setattr(ui, "RUNTIME", runtime)
    monkeypatch.setattr(ui, "UPLOAD_ROOT", runtime / "uploads")
    extract_src = ROOT / "src" / "extract" / "src"
    if str(extract_src) not in sys.path:
        sys.path.insert(0, str(extract_src))
    from cv_extraction.pipeline import stages as pipeline_stages

    observed: dict[str, object] = {}

    def fake_enrich(payload, source_text, *, deterministic_evidence):
        observed["source_text"] = source_text
        observed["deterministic_evidence"] = deterministic_evidence
        return payload

    monkeypatch.setattr(pipeline_stages, "enrich_payload", fake_enrich)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job_id = client.post(
        "/jobs",
        data={
            "title": "Synthetic QA role",
            "skills": "Python, SQL",
            "tools": "Postman",
            "confirm_jd": "on",
        },
        follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    response = client.post(
        f"/submit/{job_id}",
        data={
            "consent": "on", "gemini_consent": "on",
            "contact_name": "Synthetic Candidate",
            "contact_email": "candidate@example.test",
            "contact_phone": "0900000000",
        },
        files={
            "files": (
                "synthetic.pdf",
                _pdf_bytes("Full name: Synthetic Candidate\nEmail: cv@example.test\nSkills: Python, SQL"),
                "application/pdf",
            )
        },
    )
    assert response.status_code == 200
    row = ui.db().execute(
        "select status,last_error,anonymized_path,extracted_path,score,gemini_consent,extraction_reader,outbound_processing from submissions where job_id=?",
        (job_id,),
    ).fetchone()
    assert row["status"] == "DONE", row["last_error"]
    assert row["last_error"] is None
    assert row["score"] is not None
    assert row["gemini_consent"] == 1
    assert row["extraction_reader"] == "layout-gemini"
    assert row["outbound_processing"] == 1
    assert observed["source_text"]
    assert isinstance(observed["deterministic_evidence"], dict)
    assert Path(row["anonymized_path"]).is_file()
    assert Path(row["extracted_path"]).is_file()
    with pymupdf.open(row["anonymized_path"]) as document:
        anonymized_text = "".join(page.get_text() for page in document)
    assert "Synthetic Candidate" not in anonymized_text
    assert "cv@example.test" not in anonymized_text
