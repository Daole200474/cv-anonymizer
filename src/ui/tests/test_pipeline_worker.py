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
        "source": {"type": "synthetic", "parser": "test", "confidence": 1.0,
                   "scoring_readiness": {"status": "review_required", "reasons": ["CONDITIONAL_EXPERIENCE_REQUIREMENT"]}},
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

    from conftest import synthetic_normalize_jd_text
    monkeypatch.setattr(ui, "normalize_jd_text", synthetic_normalize_jd_text)
    monkeypatch.setattr(pipeline_stages, "enrich_payload", fake_enrich)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job_id = client.post(
        "/jobs",
        data={
            "title": "Synthetic QA role",
            "jd_text": "Title: Synthetic QA role\nSkills: Python, SQL\nTools: Postman",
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

    # A duplicate can supply both caches during normal intake. An explicit
    # restart must recompute the requested stages instead of reusing it.
    conn = ui.db()
    original = conn.execute("select * from submissions where job_id=?", (job_id,)).fetchone()
    conn.execute(
        "insert into submissions(id,job_id,filename,path,status,file_sha256,anonymized_path,extracted_path,extraction_reader,outbound_processing) "
        "values ('synthetic-cache',?,?,?,'DONE',?,?,?,'layout-gemini',1)",
        (job_id, "synthetic.pdf", original["path"], original["file_sha256"], original["anonymized_path"], original["extracted_path"]),
    )
    conn.commit()
    import anonymize.pipeline as anonymize_pipeline

    real_anonymize = anonymize_pipeline.create_anonymized_pdf
    calls = []

    def track_anonymize(*args, **kwargs):
        calls.append("anonymize")
        return real_anonymize(*args, **kwargs)

    def track_enrich(payload, source_text, *, deterministic_evidence):
        calls.append("extract")
        return payload

    monkeypatch.setattr(anonymize_pipeline, "create_anonymized_pdf", track_anonymize)
    monkeypatch.setattr(pipeline_stages, "enrich_payload", track_enrich)
    for stage, expected in [("ANONYMIZING", ["anonymize", "extract"]), ("EXTRACTING", ["extract"]), ("SCORING", [])]:
        calls.clear()
        process_submission(original["id"], db_path=ui.DB_PATH, runtime=runtime, start_at=stage, force_extract=stage != "SCORING")
        finished = conn.execute("select status,score,last_error from submissions where id=?", (original["id"],)).fetchone()
        assert finished["status"] == "DONE", finished["last_error"]
        assert finished["score"] is not None
        assert calls == expected


def test_sequential_submission_queue_processes_one_at_a_time_fifo(tmp_path: Path, monkeypatch):
    """Concurrent enqueues run strictly one CV at a time in FIFO order without dropping items on error."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from src.ui import pipeline_worker

    events: list[tuple[str, str]] = []
    state_lock = threading.Lock()
    in_flight = 0
    max_in_flight = 0

    def fake_process(submission_id: str, **_kwargs):
        nonlocal in_flight, max_in_flight
        with state_lock:
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            events.append(("start", submission_id))
        try:
            time.sleep(0.03)
            if submission_id == "sub-2":
                raise RuntimeError("simulated unexpected failure")
        finally:
            with state_lock:
                events.append(("end", submission_id))
                in_flight -= 1

    monkeypatch.setattr(pipeline_worker, "process_submission", fake_process)
    q = pipeline_worker.SequentialSubmissionQueue()
    q.start()
    try:
        ids = ["sub-1", "sub-2", "sub-3", "sub-4", "sub-5"]
        for sid in ids:
            assert q.enqueue(sid, db_path=tmp_path / "db.sqlite3", runtime=tmp_path) is True
        # Duplicate enqueue while pending/active must be ignored
        assert q.enqueue("sub-5", db_path=tmp_path / "db.sqlite3", runtime=tmp_path) is False
        assert q.wait_until_idle(timeout=10.0) is True
        assert max_in_flight == 1
        assert [sid for kind, sid in events if kind == "start"] == ids
        # Strictly non-overlapping: start/end pairs alternate
        for idx in range(0, len(events), 2):
            assert events[idx][0] == "start"
            assert events[idx + 1] == ("end", events[idx][1])

        # Also verify concurrent multi-thread enqueue calls stay serialized
        events.clear()
        max_in_flight = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(q.enqueue, f"concurrent-{i}", db_path=tmp_path / "db.sqlite3", runtime=tmp_path)
                for i in range(6)
            ]
            for fut in futures:
                fut.result()
        assert q.wait_until_idle(timeout=10.0) is True
        assert max_in_flight == 1
        assert len([sid for kind, sid in events if kind == "start"]) == 6
    finally:
        q.stop()


def test_lifespan_closes_expired_jobs_and_recovers_pending_submissions_sequentially(tmp_path: Path, monkeypatch):
    """App startup auto-closes expired jobs and drains pending RECEIVED CVs sequentially."""
    from datetime import datetime, timedelta, timezone
    from src.ui import pipeline_worker

    runtime = tmp_path / "runtime"
    db_path = runtime / "ui.sqlite3"
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", db_path)
    monkeypatch.setattr(ui, "RUNTIME", runtime)
    monkeypatch.setattr(ui, "UPLOAD_ROOT", runtime / "uploads")

    conn = ui.db()
    past_deadline = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    conn.execute(
        "insert into jobs (id,recruiter_id,title,description,status,close_at) values (?,?,?,?,?,?)",
        ("expired-startup-job", "rec-1", "Expired Startup Job", "", "open", past_deadline),
    )
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,created_at,updated_at) values (?,?,?,?,?,?,?)",
        ("pending-first", "expired-startup-job", "first.pdf", "first.pdf", "RECEIVED", "2026-01-01T00:00:01+00:00", "2026-01-01T00:00:01+00:00"),
    )
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,created_at,updated_at) values (?,?,?,?,?,?,?)",
        ("pending-second", "expired-startup-job", "second.pdf", "second.pdf", "RECEIVED", "2026-01-01T00:00:02+00:00", "2026-01-01T00:00:02+00:00"),
    )
    conn.commit()
    conn.close()

    processed_order: list[str] = []

    def fake_process(submission_id: str, **_kwargs):
        processed_order.append(submission_id)

    monkeypatch.setattr(pipeline_worker, "process_submission", fake_process)

    with TestClient(ui.app):
        assert pipeline_worker.submission_queue.is_running() is True
        assert pipeline_worker.submission_queue.wait_until_idle(timeout=5.0) is True
        status = ui.db().execute("select status from jobs where id=?", ("expired-startup-job",)).fetchone()[0]
        assert status == "closed"
        assert processed_order == ["pending-first", "pending-second"]

    assert pipeline_worker.submission_queue.is_running() is False


def test_recover_pending_submissions_connects_via_pghost_without_sqlite_file(tmp_path: Path, monkeypatch):
    """Startup recovery must work on AWS Docker Compose where PGHOST is set and no SQLite file exists."""
    from src.ui import pipeline_worker

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("PGHOST", "postgres")

    class FakeCursor:
        def fetchall(self):
            return [
                {"id": "pg-sub-1", "status": "EXTRACTING", "anonymized_path": "s3://bucket/a.pdf", "extracted_json": None},
                {"id": "pg-sub-2", "status": "RECEIVED", "anonymized_path": None, "extracted_json": None},
            ]

    class FakeConn:
        def execute(self, _sql, _params=()):
            return FakeCursor()

        def close(self):
            pass

    enqueued: list[tuple[str, str]] = []
    monkeypatch.setattr(pipeline_worker, "connect_database", lambda url, path: FakeConn())
    monkeypatch.setattr(
        pipeline_worker,
        "enqueue_submission",
        lambda sid, *, start_at="ANONYMIZING", **_kwargs: enqueued.append((sid, start_at)) or True,
    )

    missing_sqlite = tmp_path / "does-not-exist.sqlite3"
    recovered = pipeline_worker.recover_pending_submissions(db_path=missing_sqlite, runtime=tmp_path)
    assert recovered == 2
    assert enqueued == [("pg-sub-1", "EXTRACTING"), ("pg-sub-2", "ANONYMIZING")]
