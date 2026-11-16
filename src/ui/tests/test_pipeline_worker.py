from __future__ import annotations

import json
import sqlite3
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


def test_synthetic_pdf_submission_runs_the_complete_pipeline(tmp_path: Path, monkeypatch):
    """The public upload route reaches anonymized PDF, extraction and scoring."""
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(ui, "DB_PATH", runtime / "ui.sqlite3")
    monkeypatch.setattr(ui, "RUNTIME", runtime)
    monkeypatch.setattr(ui, "UPLOAD_ROOT", runtime / "uploads")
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
            "consent": "on",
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
        "select status,last_error,anonymized_path,extracted_path,score from submissions where job_id=?",
        (job_id,),
    ).fetchone()
    assert row["status"] == "DONE", row["last_error"]
    assert row["last_error"] is None
    assert row["score"] is not None
    assert Path(row["anonymized_path"]).is_file()
    assert Path(row["extracted_path"]).is_file()
    with pymupdf.open(row["anonymized_path"]) as document:
        anonymized_text = "".join(page.get_text() for page in document)
    assert "Synthetic Candidate" not in anonymized_text
    assert "cv@example.test" not in anonymized_text
