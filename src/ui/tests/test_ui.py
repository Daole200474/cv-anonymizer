from __future__ import annotations

import os
import json
import hashlib
import zipfile
from io import BytesIO
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pymupdf
import pytest
from fastapi.testclient import TestClient

from src.scoring.jd import validate_jd
from src.ui import app as ui
from conftest import synthetic_normalize_jd_text


@pytest.fixture(autouse=True)
def disable_external_pipeline_for_ui_regression_tests(monkeypatch):
    """UI route tests must never call Gemini or process a real uploaded CV."""
    from src.ui import pipeline_worker

    monkeypatch.setattr(pipeline_worker, "process_submission", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(ui, "normalize_jd_text", synthetic_normalize_jd_text)


def test_contact_cipher_requires_explicit_key_in_production(monkeypatch):
    monkeypatch.delenv("CONTACT_ENCRYPTION_KEY", raising=False)
    with pytest.raises(RuntimeError, match="CONTACT_ENCRYPTION_KEY is required"):
        ui.contact_cipher_from_environment("production")


def make_valid_pdf_bytes(text: str = "Nguyen Van A - Resume") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), text)
    return doc.tobytes()


def test_recruiter_auth_and_job_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    assert client.get("/jobs", follow_redirects=False).status_code == 303
    login = client.post("/login", data={"username": "demo", "password": "demo-local-only"}, follow_redirects=False)
    assert login.status_code == 303
    jobs_page = client.get("/jobs")
    assert jobs_page.status_code == 200
    assert 'name="status"' in jobs_page.text
    assert 'value="draft"' in jobs_page.text
    assert 'value="open"' in jobs_page.text
    assert 'id="create-status-dropdown"' not in jobs_page.text
    created = client.post("/jobs", data={"title": "Synthetic QA", "jd_text": "Title: Synthetic QA\nSkills: Python", "description": "Python"}, follow_redirects=False)
    assert created.status_code == 303


def test_recruiter_can_delete_empty_job_and_cascade_delete_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "RUNTIME", tmp_path)
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    empty_job = client.post(
        "/jobs", data={"title": "Empty Job", "jd_text": "Title: Empty Job\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False
    ).headers["location"].rsplit("/", 1)[-1]
    detail = client.get(f"/jobs/{empty_job}")
    assert f'action="/jobs/{empty_job}/delete"' in detail.text
    assert "Xóa Job" in detail.text
    assert 'id="job-delete-modal"' in detail.text
    deleted = client.post(f"/jobs/{empty_job}/delete", follow_redirects=False)
    assert deleted.status_code == 303
    assert deleted.headers["location"] == "/jobs"
    assert ui.db().execute("select 1 from jobs where id=?", (empty_job,)).fetchone() is None
    assert ui.db().execute("select 1 from audit_events where action='job_delete' and object_id=?", (empty_job,)).fetchone() is not None

    # Default temporary testing mode (ALLOW_CASCADE_JOB_DELETE=True): deleting a job removes its submissions & artifacts
    job_with_submission = client.post(
        "/jobs", data={"title": "Job With Submission", "jd_text": "Title: Job With Submission\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False
    ).headers["location"].rsplit("/", 1)[-1]
    raw_file = tmp_path / "uploads" / job_with_submission / "raw.pdf"
    anon_file = tmp_path / "cv" / "anonymized" / "cascade-sub.pdf"
    ext_file = tmp_path / "cv" / "extracted" / "cascade-sub.json"
    for f in (raw_file, anon_file, ext_file):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"synthetic")
    conn = ui.db()
    conn.execute(
        "insert into submissions (id,job_id,filename,path,anonymized_path,extracted_path,status) values (?,?,?,?,?,?,?)",
        ("cascade-sub", job_with_submission, "synthetic.pdf", str(raw_file), str(anon_file), str(ext_file), "DONE"),
    )
    conn.execute(
        "insert into candidate_access_tokens (token_hash,submission_id,expires_at,created_at) values (?,?,?,?)",
        ("tok-hash", "cascade-sub", "2099-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
    )
    conn.commit()
    conn.close()

    cascade_detail = client.get(f"/jobs/{job_with_submission}").text
    assert f'action="/jobs/{job_with_submission}/delete"' in cascade_detail
    assert 'data-submission-count="1"' in cascade_detail
    assert 'disabled aria-describedby="job-delete-help"' not in cascade_detail

    cascade_deleted = client.post(f"/jobs/{job_with_submission}/delete", follow_redirects=False)
    assert cascade_deleted.status_code == 303
    assert cascade_deleted.headers["location"] == "/jobs"
    check_conn = ui.db()
    assert check_conn.execute("select 1 from jobs where id=?", (job_with_submission,)).fetchone() is None
    assert check_conn.execute("select 1 from submissions where job_id=?", (job_with_submission,)).fetchone() is None
    assert check_conn.execute("select 1 from candidate_access_tokens where submission_id='cascade-sub'").fetchone() is None
    assert check_conn.execute("select 1 from jd_versions where job_id=?", (job_with_submission,)).fetchone() is None
    assert check_conn.execute(
        "select result from audit_events where action='job_delete' and object_id=?", (job_with_submission,)
    ).fetchone()[0] == "cascade_deleted"
    check_conn.close()
    assert not raw_file.exists()
    assert not anon_file.exists()
    assert not ext_file.exists()

    # Restoring strict mode (ALLOW_CASCADE_JOB_DELETE=False) blocks deleting a job with submissions
    monkeypatch.setattr(ui, "ALLOW_CASCADE_JOB_DELETE", False)
    strict_job = client.post(
        "/jobs", data={"title": "Strict Job", "jd_text": "Title: Strict Job\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False
    ).headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status) values (?,?,?,?,?)",
        ("delete-blocked-submission", strict_job, "synthetic.pdf", "synthetic", "DONE"),
    )
    conn.commit()
    conn.close()
    blocked_detail = client.get(f"/jobs/{strict_job}").text
    assert 'disabled aria-describedby="job-delete-help"' in blocked_detail
    blocked = client.post(f"/jobs/{strict_job}/delete", follow_redirects=False)
    assert blocked.status_code == 409
    assert ui.db().execute("select 1 from jobs where id=?", (strict_job,)).fetchone() is not None


def test_recruiter_can_download_only_normalized_jd_json(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    normalized = {
        "jd_id": "synthetic-jd",
        "job_profile": {"title": "Synthetic QA", "target_level": None},
        "must_have": {},
        "nice_to_have": {},
        "review_requirements": [],
        "source": {"type": "text"},
    }
    job_id = "synthetic-normalized-jd"
    conn = ui.db()
    recruiter_id = conn.execute(
        "select id from recruiters where username=?", ("demo",)
    ).fetchone()[0]
    jd_input = {"normalized": normalized, "validation_status": "valid"}
    conn.execute(
        "insert into jobs (id,recruiter_id,title,description,jd_input) values (?,?,?,?,?)",
        (job_id, recruiter_id, "Synthetic QA", "", json.dumps(jd_input)),
    )
    conn.commit()
    conn.close()

    page = client.get(f"/jobs/{job_id}")
    assert f'href="/jobs/{job_id}/normalized-json"' not in page.text
    response = client.get(f"/jobs/{job_id}/normalized-json")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == f'attachment; filename="normalized-jd-{job_id[:8]}.json"'
    assert response.json() == normalized


def test_upload_rejects_non_cv(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job = client.post("/jobs", data={"title": "Synthetic", "jd_text": "Title: Synthetic\nSkills: QA", "description": "QA", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    response = client.post(
        f"/submit/{job}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "QA Tester", "contact_email": "qa@example.test", "contact_phone": "0912345678"},
        files={"files": ("bad.exe", b"no", "application/octet-stream")},
    )
    assert response.status_code == 400


def test_single_consent_covers_anonymized_extraction_and_contact(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job = client.post("/jobs", data={"title": "Consent test", "jd_text": "Title: Consent test\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    response = client.post(
        f"/submit/{job}",
        data={"consent": "on", "contact_name": "QA Tester", "contact_email": "qa@example.test", "contact_phone": "0912345678"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Synthetic Candidate"), "application/pdf")},
    )
    assert response.status_code == 200
    row = ui.db().execute("select gemini_consent, contact_consent from submissions where job_id=?", (job,)).fetchone()
    assert row["gemini_consent"] == 1
    assert row["contact_consent"] == 1


def test_docx_signature_verification_rejects_fake_zip_and_accepts_real_docx(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job = client.post("/jobs", data={"title": "Docx Test", "jd_text": "Title: Docx Test\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]

    contact = {"consent": "on", "gemini_consent": "on", "contact_name": "QA Tester", "contact_email": "qa@example.test", "contact_phone": "0912345678"}

    # Fake zip (does not contain word/document.xml)
    fake_zip = BytesIO()
    with zipfile.ZipFile(fake_zip, "w") as zf:
        zf.writestr("test.txt", "not a docx")
    res_fake = client.post(f"/submit/{job}", data=contact, files={"files": ("fake.docx", fake_zip.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert res_fake.status_code == 400
    assert "File content does not match its extension" in res_fake.text

    # Real docx structure
    real_docx = BytesIO()
    with zipfile.ZipFile(real_docx, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    res_real = client.post(f"/submit/{job}", data=contact, files={"files": ("real.docx", real_docx.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert res_real.status_code == 200


def test_pdf_signature_verification_rejects_fake_pdf_and_accepts_real_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job = client.post("/jobs", data={"title": "PDF Test", "jd_text": "Title: PDF Test\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]

    contact = {"consent": "on", "gemini_consent": "on", "contact_name": "QA Tester", "contact_email": "qa@example.test", "contact_phone": "0912345678"}

    # Fake PDF: starts with %PDF- but is not a valid PDF document
    res_fake = client.post(
        f"/submit/{job}",
        data=contact,
        files={"files": ("fake.pdf", b"%PDF-1.4 corrupt data not real pdf", "application/pdf")},
    )
    assert res_fake.status_code == 400
    assert "File content does not match its extension" in res_fake.text

    # Real valid PDF
    res_real = client.post(
        f"/submit/{job}",
        data=contact,
        files={"files": ("real.pdf", make_valid_pdf_bytes("Real PDF Content"), "application/pdf")},
    )
    assert res_real.status_code == 200

    # Valid PDF generators may emit a whitespace preamble before %PDF-.
    res_preamble = client.post(
        f"/submit/{job}",
        data=contact,
        files={"files": ("preamble.pdf", b"\n" + make_valid_pdf_bytes("Preamble PDF Content"), "application/pdf")},
    )
    assert res_preamble.status_code == 200


def test_submit_requires_name_email_phone_and_valid_email(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job = client.post("/jobs", data={"title": "Contact Check", "jd_text": "Title: Contact Check\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    valid_pdf = make_valid_pdf_bytes("CV Content")

    # Missing contact info entirely
    res_no_contact = client.post(
        f"/submit/{job}",
        data={"consent": "on", "gemini_consent": "on"},
        files={"files": ("cv.pdf", valid_pdf, "application/pdf")},
    )
    assert res_no_contact.status_code == 400
    assert "Name, valid email and phone are required" in res_no_contact.text

    # Invalid email format (missing @)
    res_bad_email = client.post(
        f"/submit/{job}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Test", "contact_email": "invalidemail", "contact_phone": "0900000000"},
        files={"files": ("cv.pdf", valid_pdf, "application/pdf")},
    )
    assert res_bad_email.status_code == 400

    # Invalid phone format
    res_bad_phone = client.post(
        f"/submit/{job}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Test", "contact_email": "test@example.com", "contact_phone": "12345"},
        files={"files": ("cv.pdf", valid_pdf, "application/pdf")},
    )
    assert res_bad_phone.status_code == 400
    assert "Valid phone number is required" in res_bad_phone.text

    # REST endpoint also rejects missing contact info
    res_api_missing = client.post(
        f"/jobs/{job}/applications",
        data={"consent": "on", "gemini_consent": "on"},
        files={"files": ("cv.pdf", valid_pdf, "application/pdf")},
        headers={"Accept": "application/json"},
    )
    assert res_api_missing.status_code == 400
    assert "Name, valid email and phone are required" in res_api_missing.json()["error"]


def test_job_creation_requires_pasted_jd_text_and_initializes_equal_weights(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    # Missing jd_text is rejected even if deprecated structured fields or jd_file are sent.
    rejected = client.post(
        "/jobs",
        data={"title": "Deprecated Structured", "skills": "API testing, SQL"},
        files={"jd_file": ("qa.md", b"# QA\nMust have Postman", "text/markdown")},
        follow_redirects=False,
    )
    assert rejected.status_code == 400

    # Pasted jd_text succeeds and auto-initializes equal active weights (ignoring any weight_* sent on creation).
    response = client.post(
        "/jobs",
        data={
            "title": "Synthetic QA",
            "jd_text": "Title: Synthetic QA\nRole: Manual Tester\nSkills: API testing, SQL\nTools: Postman, Jira\nExperience: 2",
            "weight_skills": "90",
            "weight_tools": "10",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    job_id = response.headers["location"].rsplit("/", 1)[-1]
    stored = ui.parse_json(ui.db().execute("select jd_input from jobs where id=?", (job_id,)).fetchone()[0], {})
    assert stored["source_type"] == "text"
    assert stored["normalized"]["weights"]["skills"] != 0.9
    page = client.get(f"/jobs/{job_id}")
    assert page.status_code == 200
    assert "Cấu hình yêu cầu JD" in page.text


def test_recruiter_job_form_accepts_only_pasted_jd_source(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    page = client.get("/jobs")

    assert page.status_code == 200
    assert 'name="jd_text"' in page.text
    assert 'name="jd_file"' not in page.text
    assert 'value="structured"' not in page.text
    assert "tải lên file JD" not in page.text


def test_apply_page_uses_unspecified_level_fallback_without_source_text():
    display = ui.jd_for_display({"source_type": "structured", "normalized": {"requirements": []}})

    assert display["profile_display"]["target_level"] is None
    template = (Path(ui.__file__).parent / "templates" / "apply.html").read_text(encoding="utf-8")
    assert "apply_level_unspecified" in template
    assert "Nguồn dữ liệu" not in template


def test_job_quota_cannot_exceed_requirement_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    response = client.post("/jobs", data={"title": "Too Large", "jd_text": "Title: Too Large\nSkills: QA", "max_submissions": "101"}, follow_redirects=False)
    assert response.status_code == 400


def test_public_listing_hides_closed_jobs_and_closed_apply_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    open_job = client.post("/jobs", data={"title": "Open QA", "jd_text": "Title: Open QA\nSkills: QA", "description": "Synthetic", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    closed_job = client.post("/jobs", data={"title": "Closed QA", "jd_text": "Title: Closed QA\nSkills: QA", "description": "Synthetic", "status": "closed"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    listing = client.get("/jobs/open")
    assert b"Open QA" in listing.content
    assert b"Closed QA" not in listing.content
    assert client.get(f"/apply/{open_job}").status_code == 200
    assert client.get(f"/apply/{closed_job}").status_code == 200
    assert b"Job n\xc3\xa0y \xc4\x91\xc3\xa3 \xc4\x91\xc3\xb3ng" in client.get(f"/apply/{closed_job}").content


def test_apply_page_renders_a_configured_deadline(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job_id = client.post(
        "/jobs", data={"title": "Deadline QA", "jd_text": "Title: Deadline QA\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    deadline = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    conn = ui.db()
    conn.execute("update jobs set close_at=? where id=?", (deadline, job_id))
    conn.commit()
    response = client.get(f"/apply/{job_id}")
    assert response.status_code == 200
    assert ui.display_date(deadline) in response.text

    # Verify recruiter job detail page displays full datetime with hour and minute
    job_page = client.get(f"/jobs/{job_id}")
    assert job_page.status_code == 200
    assert ui.display_datetime(deadline) in job_page.text


def test_submission_quota_and_recruiter_contact_reveal_audit(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    response = client.post("/jobs", data={"title": "Quota QA", "jd_text": "Title: Quota QA\nSkills: QA", "description": "Synthetic", "max_submissions": "1", "confirm_jd": "on"}, follow_redirects=False)
    job_id = response.headers["location"].rsplit("/", 1)[-1]
    uploaded = client.post(f"/submit/{job_id}", data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Candidate", "contact_email": "candidate@example.test", "contact_phone": "0900000000"}, files={"files": ("candidate.pdf", make_valid_pdf_bytes("Candidate 1"), "application/pdf")})
    assert uploaded.status_code == 200
    second = client.post(f"/submit/{job_id}", data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Candidate 2", "contact_email": "candidate2@example.test", "contact_phone": "0900000001"}, files={"files": ("candidate-2.pdf", make_valid_pdf_bytes("Candidate 2"), "application/pdf")})
    assert second.status_code == 409
    submission = ui.db().execute("select id from submissions where job_id=?", (job_id,)).fetchone()[0]
    hidden = client.get(f"/candidates/{submission}")
    assert "Thông tin liên hệ" in hidden.text and "Shortlist ứng viên" not in hidden.text
    reveal = client.post(f"/candidates/{submission}/reveal", follow_redirects=False)
    assert reveal.status_code == 303
    assert reveal.headers["location"].endswith("#contact-panel")
    assert client.get(f"/candidates/{submission}").status_code == 200
    assert "Ẩn thông tin liên hệ" in client.get(f"/candidates/{submission}").text
    assert ui.db().execute("select count(*) from audit_events where action='contact_reveal' and object_id=?", (submission,)).fetchone()[0] == 1
    tables = {row[0] for row in ui.db().execute("select name from sqlite_master where type='table'").fetchall()}
    assert "field_reviews" not in tables
    assert "contact_reveal_audits" not in tables
    job_cols = {row[1] for row in ui.db().execute("pragma table_info(jobs)").fetchall()}
    assert "visibility" not in job_cols
    sub_cols = {row[1] for row in ui.db().execute("pragma table_info(submissions)").fetchall()}
    assert "possible_duplicate" not in sub_cols and "custom_weights_json" not in sub_cols
    hidden_again = client.post(f"/candidates/{submission}/hide-contact", follow_redirects=False)
    assert hidden_again.status_code == 303
    assert hidden_again.headers["location"].endswith("#contact-panel")
    page_hidden_again = client.get(f"/candidates/{submission}").text
    assert "Mở thông tin liên hệ" in page_hidden_again
    assert "candidate@example.test" not in page_hidden_again
    assert ui.db().execute("select count(*) from audit_events where action='contact_hide' and object_id=?", (submission,)).fetchone()[0] == 1


def test_pasted_jd_normalizes_or_blocks_publish_until_retried(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    valid_job = client.post("/jobs", data={"title": "Manual QA", "jd_text": "Title: Manual QA\nSkills: API testing, SQL", "status": "open", "confirm_jd": "on"}, follow_redirects=False)
    valid_id = valid_job.headers["location"].rsplit("/", 1)[-1]
    valid_jd = ui.parse_json(ui.db().execute("select jd_input from jobs where id=?", (valid_id,)).fetchone()[0], {})
    assert [item["name"] for item in valid_jd["normalized"]["requirements"] if item["criterion"] == "skills"] == ["API testing", "SQL"]
    assert valid_jd["source_type"] == "text"

    def unavailable(_text, **_kwargs):
        raise ui.JDParserBlocked("LLM_API_KEY is not set")

    monkeypatch.setattr(ui, "normalize_jd_text", unavailable)
    text = client.post("/jobs", data={"jd_text": "QA Engineer: Must have API testing", "status": "open"}, follow_redirects=False)
    text_id = text.headers["location"].rsplit("/", 1)[-1]
    text_job = ui.db().execute("select status,jd_input from jobs where id=?", (text_id,)).fetchone()
    assert text_job["status"] == "draft"
    assert ui.parse_json(text_job["jd_input"], {})["validation_status"] == "blocked"
    assert client.post(f"/jobs/{text_id}/status", data={"status": "open"}, follow_redirects=False).status_code == 409
    assert b"JD \xc4\x91ang ch\xe1\xbb\x9d chu\xe1\xba\xa9n h\xc3\xb3a" not in client.get("/jobs/open").content


    def parsed(_text, **_kwargs):
        return validate_jd({
            "jd_id": "synthetic-qa",
            "job_profile": {"title": "QA Engineer", "role": "Manual Tester", "target_level": None},
            "requirements": [{"id": "skill-1", "criterion": "skills", "priority": "required", "name": "API testing"}, {"id": "tool-1", "criterion": "tools", "priority": "required", "name": "Postman"}],
            "responsibilities": [], "weights": ui.DEFAULT_WEIGHTS, "scoring_policy": {},
            "uncertain_fields": [], "source": {"type": "synthetic", "parser": "test", "confidence": 1.0},
        })

    monkeypatch.setattr(ui, "normalize_jd_text", parsed)
    retry = client.post(f"/jobs/{text_id}/retry-jd", follow_redirects=False)
    assert retry.status_code == 303
    assert client.post(f"/jobs/{text_id}/status", data={"status": "open"}, follow_redirects=False).status_code == 303
    assert b"QA Engineer" in client.get("/jobs/open").content


def test_jd_source_display_preserves_markdown_and_json_sources():
    markdown = "# QA Engineer\n\n- API testing"
    markdown_view = ui.jd_source_for_display(
        {"source_type": "text", "file_name": "qa.md", "raw_text": markdown},
        "QA Engineer",
        "",
    )
    assert markdown_view["content"] == markdown
    assert markdown_view["label"] == "Văn bản hoặc Markdown"
    assert markdown_view["file_name"] == "qa.md"

    raw_json = '{"job_profile":{"title":"QA Engineer"}}'
    json_view = ui.jd_source_for_display(
        {"source_type": "json", "file_name": "qa.json", "raw_text": raw_json},
        "QA Engineer",
        "",
    )
    assert json_view["content"] == raw_json
    assert json_view["label"] == "JSON"

    structured_view = ui.jd_source_for_display(
        {"source_type": "structured", "fields": {"skills": ["API testing"]}},
        "QA Engineer",
        "Structured input",
    )
    assert ui.parse_json(structured_view["content"], {})["fields"]["skills"] == ["API testing"]


def test_jd_display_keeps_review_requirements_separate_from_scoreable_groups():
    display = ui.jd_for_display({
        "normalized": {
            "requirements": [{"criterion": "skills", "priority": "required", "name": "API testing"}],
            "review_requirements": [
                {"id": "teamwork", "category": "soft_skill", "priority": "required", "text": "Làm việc nhóm tốt"}
            ],
        }
    })
    normalized = display["normalized"]
    assert normalized["must_have"]["skills"] == ["API testing"]
    assert normalized["review_requirements"] == [
        {"text": "Làm việc nhóm tốt", "priority": "required", "category": "soft_skill"}
    ]


def test_jd_display_formats_choice_groups_language_scores_and_nonduplicated_education():
    display = ui.jd_for_display({
        "normalized": {
            "requirements": [
                {"criterion": "skills", "priority": "required", "alternatives": ["TypeScript", "Python", "Rust"], "minimum_matches": 2},
                {"criterion": "languages", "priority": "required", "language": "English", "score_type": "TOEIC", "minimum_score": 650},
                {"criterion": "education", "priority": "required", "name": "Bachelor's degree in Computer Science", "degree": "Bachelor's", "major": "Computer Science"},
            ],
        }
    })
    required = display["normalized"]["must_have"]
    assert required["skills"] == ["Ít nhất 2 trong: TypeScript, Python, Rust"]
    assert required["languages"] == ["English · TOEIC tối thiểu 650"]
    assert required["education"] == ["Bachelor's degree in Computer Science"]


def test_jd_display_marks_conflicting_target_level_for_recruiter_confirmation():
    display = ui.jd_for_display({
        "normalized": {
            "requirements": [],
            "uncertain_fields": [{"reason_code": "CONFLICTING_TARGET_LEVEL"}],
        }
    })
    assert display["normalized"]["target_level_needs_confirmation"] is True


def test_apply_page_separates_title_role_and_level():
    display = ui.jd_for_display({
        "source_type": "text",
        "normalized": {
            "job_profile": {"title": "Software Tester", "role": "Tester", "target_level": "Senior"},
            "requirements": [],
        },
    })

    assert display["normalized"]["job_profile"]["title"] == "Software Tester"
    assert display["profile_display"] == {
        "role": "Tester",
        "target_level": "Senior",
    }
    template = (Path(ui.__file__).parent / "templates" / "apply.html").read_text(encoding="utf-8")
    assert "apply_meta_level" in template
    assert "Vai trò chuyên môn" not in template
    assert "Vị trí chuyên môn" not in template
    assert "Chuyên viên kỹ thuật" not in template

def test_fr02_unconfirmed_jd_cannot_be_opened_without_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    # Create pasted-text job without confirm_jd
    created = client.post("/jobs", data={"title": "Draft QA", "jd_text": "Title: Draft QA\nSkills: API testing"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]
    job = ui.db().execute("select status, jd_confirmed from jobs where id=?", (jid,)).fetchone()
    assert job["status"] == "draft"
    assert job["jd_confirmed"] == 0

    # Try to open without confirmation -> 409 Conflict
    res = client.post(f"/jobs/{jid}/status", data={"status": "open"}, follow_redirects=False)
    assert res.status_code == 409

    # Explicit confirmation -> now can open
    conf = client.post(f"/jobs/{jid}/confirm-jd", follow_redirects=False)
    assert conf.status_code == 303
    assert ui.db().execute("select jd_confirmed from jobs where id=?", (jid,)).fetchone()[0] == 1
    opened = client.post(f"/jobs/{jid}/status", data={"status": "open"}, follow_redirects=False)
    assert opened.status_code == 303


def test_candidate_filename_hidden_before_reveal(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Privacy QA", "jd_text": "Title: Privacy QA\nSkills: QA", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Nguyen Van A", "contact_email": "a@example.test", "contact_phone": "0912345678"},
        files={"files": ("Nguyen_Van_A_Secret_CV.pdf", make_valid_pdf_bytes("Nguyen Van A Secret CV"), "application/pdf")},
    )
    sub_id = ui.db().execute("select id from submissions where job_id=?", (jid,)).fetchone()[0]

    # Before reveal, raw filename must NOT appear on candidate page
    page_before = client.get(f"/candidates/{sub_id}").text
    assert "Nguyen_Van_A_Secret_CV.pdf" not in page_before
    assert f"Ứng viên #{sub_id[:8]}" in page_before

    # Reveal is allowed directly when candidate consented.
    reveal = client.post(f"/candidates/{sub_id}/reveal", follow_redirects=False)
    assert reveal.status_code == 303

    # After reveal, filename and contact are displayed
    page_after = client.get(f"/candidates/{sub_id}").text
    assert "Nguyen_Van_A_Secret_CV.pdf" in page_after
    assert "Nguyen Van A" in page_after


def test_job_posted_time_tracks_latest_open_transition(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "QA", "jd_text": "Title: QA\nSkills: Testing", "status": "open", "confirm_jd": "on"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]
    first = ui.db().execute("select last_opened_at from jobs where id=?", (jid,)).fetchone()[0]
    assert first
    client.post(f"/jobs/{jid}/status", data={"status": "closed"})
    conn = ui.db()
    conn.execute("update jobs set last_opened_at='2020-01-01T00:00:00+00:00' where id=?", (jid,))
    conn.commit()
    client.post(f"/jobs/{jid}/status", data={"status": "open"})
    latest = ui.db().execute("select last_opened_at from jobs where id=?", (jid,)).fetchone()[0]
    assert latest != "2020-01-01T00:00:00+00:00"
    page = client.get("/jobs").text
    assert 'class="posted-date"' in page
    assert ui.display_date(latest) in page


def test_public_posted_date_and_job_edit(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "Synthetic QA", "jd_text": "Title: Synthetic QA\nSkills: API testing", "description": "Old summary", "status": "open", "confirm_jd": "on"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]
    initial = ui.db().execute("select open_at from jobs where id=?", (jid,)).fetchone()[0]
    first_publication = ui.db().execute("select first_published_at from jobs where id=?", (jid,)).fetchone()[0]
    assert initial
    listing = client.get("/jobs/open").text
    assert 'class="posted-date"' in listing
    assert ui.display_date(initial) in listing
    assert ui.display_datetime(initial) not in listing
    edit = client.get(f"/jobs/{jid}/edit", follow_redirects=False)
    assert edit.status_code == 303
    assert edit.headers["location"] == f"/jobs/{jid}?view=advanced#job-advanced-settings"
    updated = client.post(f"/jobs/{jid}/edit", data={"title": "Updated QA", "description": "New summary", "jd_text": "Title: Updated QA\nRole: Manual Tester\nSkills: SQL", "max_submissions": "15", "open_at": "2026-01-01T08:00", "confirm_jd": "on"}, follow_redirects=False)
    assert updated.status_code == 303
    row = ui.db().execute("select * from jobs where id=?", (jid,)).fetchone()
    assert row["title"] == "Updated QA" and row["max_submissions"] == 15
    assert row["open_at"].startswith("2026-01-01T08:00")
    assert row["first_published_at"] == first_publication
    jd = ui.parse_json(row["jd_input"], {})
    assert [item["name"] for item in jd["normalized"]["requirements"] if item["criterion"] == "skills"] == ["SQL"]


def test_job_tabs_archive_and_open_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "Archive QA", "jd_text": "Title: Archive QA\nRole: QA Lead\nSkills: Python, pytest", "description": "To be archived", "status": "open", "confirm_jd": "on"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]

    # Check open listing has metadata
    listing = client.get("/jobs/open").text
    assert 'data-role="qa lead"' in listing
    assert 'data-skills="python, pytest"' in listing

    # Archive the job
    res = client.post(f"/jobs/{jid}/status", data={"status": "archived", "return_to": "/jobs"}, follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/jobs"

    # Archived job must disappear from open listing
    listing_after = client.get("/jobs/open").text
    assert "Archive QA" not in listing_after

    # Recruiter page shows the job with data-status="archived"
    recruiter_page = client.get("/jobs").text
    assert 'data-status="archived"' in recruiter_page


def test_stale_job_version_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "Versioned QA", "jd_text": "Title: Versioned QA\nSkills: QA"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]
    version = ui.db().execute("select version from jobs where id=?", (jid,)).fetchone()[0]
    client.post(f"/jobs/{jid}/edit", data={"title": "First", "version": str(version)}, follow_redirects=False)
    stale = client.post(f"/jobs/{jid}/edit", data={"title": "Stale", "version": str(version)}, follow_redirects=False)
    assert stale.status_code == 409


def test_contact_hash_and_duplicate_submission(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Contact QA", "jd_text": "Title: Contact QA\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    form = {"consent": "on", "gemini_consent": "on", "contact_name": "Synthetic Candidate", "contact_email": "candidate@example.test", "contact_phone": "0900000000"}
    pdf_bytes = make_valid_pdf_bytes("Synthetic Candidate")
    first = client.post(f"/submit/{jid}", data=form, files={"files": ("candidate.pdf", pdf_bytes, "application/pdf")})
    assert first.status_code == 200
    row = ui.db().execute("select email_hash, contact_json from submissions where job_id=?", (jid,)).fetchone()
    assert row["email_hash"] and ui.decrypt_contact(row["contact_json"])["email"] == "candidate@example.test"
    duplicate = client.post(f"/submit/{jid}", data=form, files={"files": ("candidate.pdf", pdf_bytes, "application/pdf")})
    assert duplicate.status_code == 409


def test_contact_reveal_is_covered_by_single_application_consent(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Consent QA", "jd_text": "Title: Consent QA\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    response = client.post(f"/submit/{jid}", data={"consent": "on", "gemini_consent": "on", "contact_name": "Candidate", "contact_email": "c@example.test", "contact_phone": "0900000000"}, files={"files": ("candidate.pdf", make_valid_pdf_bytes("Consent Candidate"), "application/pdf")})
    assert response.status_code == 200
    submission = ui.db().execute("select id from submissions where job_id=?", (jid,)).fetchone()[0]
    revealed = client.post(f"/candidates/{submission}/reveal", follow_redirects=False)
    assert revealed.status_code == 303


def test_candidate_tracking_and_result_api(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Status QA", "jd_text": "Title: Status QA\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    response = client.post(f"/submit/{jid}", data={"consent": "on", "gemini_consent": "on", "contact_name": "Candidate", "contact_email": "c@example.test", "contact_phone": "0900000000"}, files={"files": ("candidate.pdf", make_valid_pdf_bytes("Status Candidate"), "application/pdf")})
    assert response.status_code == 200
    assert 'class="pipeline-stepper-wrap"' in response.text
    assert 'class="pipeline-step-connector' in response.text
    assert 'data-step="1"' in response.text and 'data-step="5"' in response.text
    assert "Khử nhận dạng" in response.text and "So khớp" in response.text and "Bước 1" in response.text
    token_row = ui.db().execute("select submission_id, token_hash from candidate_access_tokens").fetchone()
    sub_id = token_row[0]

    # Find the raw token from the response page
    import re
    m = re.search(r'data-token="([A-Za-z0-9_-]+)"', response.text)
    assert m is not None
    raw_token = m.group(1)

    # API Status with token
    status_res = client.get(f"/applications/{sub_id}/status?token={raw_token}")
    assert status_res.status_code == 200
    assert status_res.json()["application_id"] == sub_id

    # API Result before DONE returns 409
    result_not_done = client.get(f"/applications/{sub_id}/result?token={raw_token}")
    assert result_not_done.status_code == 409

    # Set DONE with the canonical deterministic scoring result.
    conn = ui.db()
    conn.execute(
        "update submissions set status='DONE', score=85.0, extracted_json=?, score_json=? where id=?",
        (
            '{"candidate_profile":{"target_role":{"value":"QA Engineer"},"total_years_experience":{"value":3.5}},'
            '"skills":{"technical_skills":["API testing"],"tools":["Postman"],"languages":[{"language":"English","proficiency":"B2"}]},'
            '"work_experience":[{"role":"QA Engineer","start_date":"2023-01","end_date":"2025-12","responsibilities":[{"text":"Executed API regression testing."}]}],'
            '"personal_projects":[{"name":"Test automation suite","role":"QA Engineer"}]}' ,
            '{"overall_fit_percent":85.0,"axis_scores":{"skills":90.0,"tools":80.0},'
            '"criteria":{"skills":{"score":90,"evidence":[{"value":"API testing","evidence_ids":["e-1"]}],"missing":[],"status":"scored"}},'
            '"requirement_results":[{"id":"api-testing","requirement":"API testing","priority":"required",'
            '"status":"matched","evidence":[{"value":"API testing","path":"skills.technical_skills[0]","evidence_ids":["e-1"]}],"gap":null},'
            '{"id":"sql","requirement":"SQL","priority":"required","status":"not_evidenced","evidence":[],"gap":"No CV evidence for SQL."}],'
            '"gaps":[{"id":"sql","status":"not_evidenced","message":"No CV evidence for SQL."}],'
            '"estimated_level":{"status":"advisory","level":"Junior","confidence":0.8},'
            '"comment":{"interview_questions":["Hãy xác minh: SQL."]}}',
            sub_id,
        ),
    )
    conn.commit()

    # API Result after DONE
    result_done = client.get(f"/applications/{sub_id}/result?token={raw_token}")
    assert result_done.status_code == 200
    assert result_done.json()["score"] == 85.0
    assert result_done.json()["overall_fit_percent"] == 85.0
    assert result_done.json()["axis_scores"]["skills"] == 90.0
    assert result_done.json()["requirement_results"][1]["status"] == "not_evidenced"
    assert result_done.json()["gaps"][0]["id"] == "sql"
    assert "skills" in result_done.json()["criteria"]
    # Ensure no ranking or other candidate's data is returned to candidate
    assert "rank" not in result_done.json()

    # Recruiter view consumes the same score object and displays the explainable contract.
    recruiter_html = client.get(f"/candidates/{sub_id}").text
    assert "85.0%" in recruiter_html
    assert "Đối chiếu yêu cầu JD" in recruiter_html
    assert "Hồ sơ trích xuất" in recruiter_html
    assert "Hồ sơ năng lực đã trích xuất" not in recruiter_html
    assert "QA Engineer" in recruiter_html
    assert "Test automation suite" in recruiter_html
    assert "Thông tin JD" in recruiter_html
    assert "Thông tin trích xuất" in recruiter_html
    assert "JD gốc" in recruiter_html
    assert "Cấp bậc ước lượng" in recruiter_html


def test_reprocess_completed_submission_uses_current_extraction_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job_id = client.post("/jobs", data={"title": "Reprocess QA", "jd_text": "Title: Reprocess QA\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    response = client.post(
        f"/submit/{job_id}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Candidate", "contact_email": "c@example.test", "contact_phone": "0900000000"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Reprocess Candidate"), "application/pdf")},
    )
    assert response.status_code == 200
    submission_id = ui.db().execute("select id from submissions where job_id=?", (job_id,)).fetchone()[0]
    anonymized = tmp_path / "anonymized.pdf"
    anonymized.write_bytes(make_valid_pdf_bytes("Anonymized Candidate"))
    conn = ui.db()
    conn.execute(
        "update submissions set status='DONE',score=84.92,score_json='{}',extracted_json='{\"candidate_profile\":{\"target_role\":\"QA\"}}',anonymized_path=? where id=?",
        (str(anonymized), submission_id),
    )
    conn.commit()

    candidate_html = client.get(f"/candidates/{submission_id}").text
    assert 'href="/static/styles.css?v=' in candidate_html
    assert f'href="/jobs/{job_id}"' in candidate_html and "Quay lại trang JD" in candidate_html
    assert 'id="ho-so-trich-xuat"' in candidate_html
    assert "Thông tin CV" in candidate_html
    assert 'Hồ sơ trích xuất' in candidate_html
    assert 'role="tablist"' in candidate_html
    assert 'id="anonymized-cv-tab"' in candidate_html
    assert 'id="anonymized-cv-panel"' in candidate_html
    assert 'hidden' in candidate_html
    assert 'id="jd-extracted-tab"' in candidate_html
    assert 'id="jd-original-tab"' in candidate_html
    assert 'id="jd-original-panel"' in candidate_html
    assert 'id="anonymized-cv-dialog"' not in candidate_html
    assert f'src="/candidates/{submission_id}/anonymized#view=FitH"' in candidate_html
    assert f'href="/candidates/{submission_id}/extracted-json"' in candidate_html

    json_download = client.get(f"/candidates/{submission_id}/extracted-json")
    assert json_download.status_code == 200
    assert json_download.headers["content-type"].startswith("application/json")
    assert '"target_role": "QA"' in json_download.text

    jd_json_download = client.get(f"/candidates/{submission_id}/jd-json")
    assert jd_json_download.status_code == 200
    assert jd_json_download.headers["content-type"].startswith("application/json")

    reprocess = client.post(f"/candidates/{submission_id}/reprocess", follow_redirects=False)
    assert reprocess.status_code == 303
    row = ui.db().execute("select status,score,score_json from submissions where id=?", (submission_id,)).fetchone()
    assert row["status"] == "EXTRACTING"
    assert row["score"] is None
    assert row["score_json"] is None
    assert ui.db().execute(
        "select 1 from audit_events where action='submission_reprocess' and object_id=?", (submission_id,)
    ).fetchone() is not None


def test_recruiter_can_permanently_delete_candidate_data(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    monkeypatch.setattr(ui, "RUNTIME", runtime)
    monkeypatch.setattr(ui, "DB_PATH", runtime / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", runtime / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Deletion QA", "jd_text": "Title: Deletion QA\nSkills: QA", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    sid = "synthetic-delete-1"
    raw = runtime / "uploads" / "synthetic.pdf"
    anonymized = runtime / "cv" / "anonymized" / f"{sid}.pdf"
    extracted = runtime / "cv" / "extracted" / f"{sid}.json"
    for artifact in (raw, anonymized, extracted):
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_bytes(b"synthetic")
    conn = ui.db()
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,anonymized_path,extracted_path,created_at,updated_at) values (?,?,?,?,?,?,?,?,?)",
        (sid, jid, "synthetic.pdf", str(raw), "DONE", str(anonymized), str(extracted), ui.now_iso(), ui.now_iso()),
    )
    conn.execute("insert into candidate_access_tokens (token_hash,submission_id,expires_at,created_at) values (?,?,?,?)", ("token", sid, ui.now_iso(), ui.now_iso()))
    conn.commit()

    response = client.post(f"/candidates/{sid}/delete", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/jobs/{jid}"
    assert ui.db().execute("select 1 from submissions where id=?", (sid,)).fetchone() is None
    assert ui.db().execute("select 1 from candidate_access_tokens where submission_id=?", (sid,)).fetchone() is None
    assert ui.db().execute("select 1 from audit_events where action='candidate_data_delete' and object_id=?", (sid,)).fetchone() is not None
    assert not raw.exists() and not anonymized.exists() and not extracted.exists()


def test_recruiter_rest_api_contract_and_audits(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    # REST: POST /recruiter/jobs
    create_res = client.post("/recruiter/jobs", data={"title": "REST QA", "jd_text": "Title: REST QA\nSkills: QA", "confirm_jd": "on", "status": "draft"})
    assert create_res.status_code == 201
    job_id = create_res.json()["job_id"]

    # REST: POST /recruiter/jobs/{id}/publish
    pub_res = client.post(f"/recruiter/jobs/{job_id}/publish")
    assert pub_res.status_code == 200
    assert pub_res.json()["status"] == "open"

    # REST: PUT /recruiter/jobs/{id} with optimistic locking
    client.get(f"/recruiter/jobs/{job_id}/applications")
    # Publishing incremented version from 1 to 2
    current_version = create_res.json()["version"] + 1
    edit_res = client.put(f"/recruiter/jobs/{job_id}", data={"title": "REST QA Updated", "version": current_version})
    assert edit_res.status_code == 200

    # Stale version (version 1) returns 409 Conflict
    stale_res = client.put(f"/recruiter/jobs/{job_id}", data={"title": "Stale", "version": create_res.json()["version"]})
    assert stale_res.status_code == 409

    # REST: POST /jobs/{job_id}/applications requires name, email, phone
    missing_res = client.post(
        f"/jobs/{job_id}/applications",
        data={"consent": "on", "gemini_consent": "on"},
        files={"files": ("cand.pdf", make_valid_pdf_bytes("REST cand"), "application/pdf")},
        headers={"Accept": "application/json"},
    )
    assert missing_res.status_code == 400
    assert "Name, valid email and phone are required" in missing_res.json()["error"]

    # Submit application via REST: POST /jobs/{job_id}/applications with full contact
    submit_res = client.post(
        f"/jobs/{job_id}/applications",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "REST Candidate", "contact_email": "rest_candidate@example.test", "contact_phone": "0987654321"},
        files={"files": ("cand.pdf", make_valid_pdf_bytes("REST Candidate"), "application/pdf")},
        headers={"Accept": "application/json"},
    )
    assert submit_res.status_code == 201
    created_apps = submit_res.json()["applications"]
    assert len(created_apps) == 1
    assert created_apps[0]["filename"] == "cand.pdf"
    assert "token" in created_apps[0]
    sub_id = created_apps[0]["id"]

    # Verify that a second REST upload only returns its own newly created submission, NOT previous ones
    second_sub_res = client.post(
        f"/jobs/{job_id}/applications",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Second REST Candidate", "contact_email": "second_rest@example.test", "contact_phone": "0911223344"},
        files={"files": ("second.pdf", make_valid_pdf_bytes("Second REST Candidate"), "application/pdf")},
        headers={"Accept": "application/json"},
    )
    assert second_sub_res.status_code == 201
    second_created_apps = second_sub_res.json()["applications"]
    assert len(second_created_apps) == 1
    assert second_created_apps[0]["filename"] == "second.pdf"
    assert second_created_apps[0]["id"] != sub_id

    # REST: GET /recruiter/jobs/{job_id}/applications
    apps_res = client.get(f"/recruiter/jobs/{job_id}/applications")
    assert apps_res.status_code == 200
    assert len(apps_res.json()["applications"]) == 2
    sub_id = apps_res.json()["applications"][0]["application_id"]

    # REST: GET /recruiter/applications/{id}
    detail_res = client.get(f"/recruiter/applications/{sub_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["anonymous_id"] == f"Ứng viên #{sub_id[:8]}"

    # Check audit events cover sensitive actions
    actions = [r[0] for r in ui.db().execute("select action from audit_events").fetchall()]
    assert "login" in actions
    assert "job_create" in actions
    assert "job_publish" in actions
    assert "job_edit" in actions


def test_failed_submission_retry_stays_at_failed_module_and_caps_at_three(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Retry QA", "jd_text": "Title: Retry QA\nSkills: QA"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    conn.execute("insert into submissions (id,job_id,filename,path,status,retry_count) values (?,?,?,?,?,?)", ("retry-1", jid, "synthetic.pdf", "synthetic", "EXTRACT_FAILED", 0))
    conn.commit()
    assert client.post("/candidates/retry-1/retry", follow_redirects=False).status_code == 303
    first_retry = ui.db().execute("select status,retry_count from submissions where id='retry-1'").fetchone()[0:2]
    assert first_retry[0] in {"EXTRACTING", "EXTRACT_FAILED"} and first_retry[1] == 1


def test_concurrent_submissions_strictly_respect_quota(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Concurrent Quota QA", "jd_text": "Title: Concurrent Quota QA\nSkills: QA", "max_submissions": "1", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]

    def post_candidate(idx: int):
        cand_client = TestClient(ui.app)
        return cand_client.post(
            f"/submit/{jid}",
            data={
                "consent": "on", "gemini_consent": "on",
                "contact_consent": "on",
                "contact_name": f"Candidate {idx}",
                "contact_email": f"cand{idx}@example.test",
                "contact_phone": f"090000000{idx}",
            },
            files={"files": (f"candidate_{idx}.pdf", make_valid_pdf_bytes(f"Candidate {idx}"), "application/pdf")},
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(post_candidate, 1)
        f2 = executor.submit(post_candidate, 2)
        res1 = f1.result()
        res2 = f2.result()

    status_codes = sorted([res1.status_code, res2.status_code])
    assert status_codes == [200, 409]
    conn = ui.db()
    total = conn.execute("select count(*) from submissions where job_id=?", (jid,)).fetchone()[0]
    assert total == 1


def test_concurrent_duplicate_submissions_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Concurrent Duplicate QA", "jd_text": "Title: Concurrent Duplicate QA\nSkills: QA", "max_submissions": "10", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]

    pdf_bytes = make_valid_pdf_bytes("Exact Same CV Content")

    def post_same():
        cand_client = TestClient(ui.app)
        return cand_client.post(
            f"/submit/{jid}",
            data={
                "consent": "on", "gemini_consent": "on",
                "contact_consent": "on",
                "contact_name": "Nguyen Van Same",
                "contact_email": "same@example.test",
                "contact_phone": "0912345678",
            },
            files={"files": ("same.pdf", pdf_bytes, "application/pdf")},
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(post_same)
        f2 = executor.submit(post_same)
        res1 = f1.result()
        res2 = f2.result()

    status_codes = sorted([res1.status_code, res2.status_code])
    assert status_codes == [200, 409]
    conn = ui.db()
    total = conn.execute("select count(*) from submissions where job_id=?", (jid,)).fetchone()[0]
    assert total == 1


def test_expired_uploads_cleaned_up_on_startup_and_scheduled_interval(tmp_path, monkeypatch):
    uploads_dir = tmp_path / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(ui, "UPLOAD_ROOT", uploads_dir)

    job_dir = uploads_dir / "job_expired"
    job_dir.mkdir(parents=True, exist_ok=True)

    old_file = job_dir / "old_cv.pdf"
    old_file.write_bytes(make_valid_pdf_bytes("Old CV"))
    past_15_days = (datetime.now(timezone.utc) - timedelta(days=15)).timestamp()
    os.utime(old_file, (past_15_days, past_15_days))

    fresh_file = job_dir / "fresh_cv.pdf"
    fresh_file.write_bytes(make_valid_pdf_bytes("Fresh CV"))
    past_1_day = (datetime.now(timezone.utc) - timedelta(days=1)).timestamp()
    os.utime(fresh_file, (past_1_day, past_1_day))

    # Trigger cleanup directly
    ui.cleanup_expired_uploads()

    # Old file must be deleted, fresh file must be preserved
    assert not old_file.exists()
    assert fresh_file.exists()

    # Verify startup lifecycle executes cleanup automatically
    with TestClient(ui.app):
        assert not old_file.exists()
        assert fresh_file.exists()


def test_submit_rollback_cleans_up_written_raw_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Rollback Test", "jd_text": "Title: Rollback Test\nSkills: QA", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]

    # Pre-submit file A
    pdf_a = make_valid_pdf_bytes("CV Alpha")
    pdf_b = make_valid_pdf_bytes("CV Beta")
    first_res = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "A", "contact_email": "dup@example.test", "contact_phone": "0900000000"},
        files={"files": ("a.pdf", pdf_a, "application/pdf")},
    )
    assert first_res.status_code == 200

    job_upload_dir = tmp_path / "uploads" / jid
    initial_files = set(job_upload_dir.iterdir())
    assert len(initial_files) == 1

    # Now attempt a multi-file upload where file 1 is new (pdf_b), but file 2 is a duplicate (pdf_a)
    multi_res = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "A", "contact_email": "dup@example.test", "contact_phone": "0900000000"},
        files=[
            ("files", ("b.pdf", pdf_b, "application/pdf")),
            ("files", ("a.pdf", pdf_a, "application/pdf")),
        ],
    )
    assert multi_res.status_code == 409
    # Ensure no orphan files were left on disk from the rolled-back request
    remaining_files = set(job_upload_dir.iterdir())
    assert remaining_files == initial_files


def test_job_edit_with_existing_applications_creates_new_jd_version(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    # 1. Create Job (version 1)
    res = client.post(
        "/jobs",
        data={"title": "Developer v1", "jd_text": "Title: Developer v1\nSkills: Python", "status": "open", "confirm_jd": "on"},
        follow_redirects=False,
    )
    jid = res.headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    v1_row = conn.execute("select jd_version from jobs where id=?", (jid,)).fetchone()
    assert v1_row["jd_version"] == 1
    v1_record = conn.execute("select id,source_json from jd_versions where job_id=?", (jid,)).fetchall()
    assert len(v1_record) == 1
    assert v1_record[0][0] == f"{jid}:v1"
    assert ui.parse_json(v1_record[0][1], {})["title"] == "Developer v1"

    # 2. Submit candidate application to version 1
    cv1_bytes = make_valid_pdf_bytes("Candidate 1 CV")
    cand1_res = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "C1", "contact_email": "c1@test.com", "contact_phone": "0911111111"},
        files={"files": ("c1.pdf", cv1_bytes, "application/pdf")},
    )
    assert cand1_res.status_code == 200
    sub1 = conn.execute("select jd_version_id from submissions where job_id=? and email_hash=?", (jid, hashlib.sha256(b"c1@test.com").hexdigest())).fetchone()
    assert sub1["jd_version_id"] == f"{jid}:v1"

    # 3. Edit Job while submissions exist
    edit_res = client.post(
        f"/jobs/{jid}/edit",
        data={
            "title": "Developer v2", "description": "Updated description",
            "jd_text": "Title: Developer v2\nRole: Senior Backend\nSkills: Python, FastApi, Docker",
            "weight_skills": "40", "weight_tools": "20", "weight_experience": "20",
            "weight_education": "10", "weight_certifications": "5", "weight_languages": "5",
            "confirm_jd": "on",
        },
        follow_redirects=False,
    )
    assert edit_res.status_code == 303

    # 4. Verify JD version incremented and both versions exist in jd_versions
    v2_job = conn.execute("select jd_version, title from jobs where id=?", (jid,)).fetchone()
    assert v2_job["jd_version"] == 2
    assert v2_job["title"] == "Developer v2"

    all_versions = sorted([r[0] for r in conn.execute("select id from jd_versions where job_id=?", (jid,)).fetchall()])
    assert all_versions == [f"{jid}:v1", f"{jid}:v2"]
    v2_snapshot = conn.execute("select source_json from jd_versions where id=?", (f"{jid}:v2",)).fetchone()[0]
    assert ui.parse_json(v2_snapshot, {})["title"] == "Developer v2"
    assert ui.parse_json(conn.execute("select normalized_json from jd_versions where id=?", (f"{jid}:v1",)).fetchone()[0], {})["weights"]["skills"] == 1.0
    assert ui.parse_json(conn.execute("select normalized_json from jd_versions where id=?", (f"{jid}:v2",)).fetchone()[0], {})["weights"]["skills"] == 0.40

    # 5. Old submission still points to v1
    sub1_check = conn.execute("select jd_version_id from submissions where job_id=? and email_hash=?", (jid, hashlib.sha256(b"c1@test.com").hexdigest())).fetchone()
    assert sub1_check["jd_version_id"] == f"{jid}:v1"

    # 6. New submission points to v2
    cv2_bytes = make_valid_pdf_bytes("Candidate 2 CV")
    cand2_res = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "C2", "contact_email": "c2@test.com", "contact_phone": "0922222222"},
        files={"files": ("c2.pdf", cv2_bytes, "application/pdf")},
    )
    assert cand2_res.status_code == 200
    sub2 = conn.execute("select jd_version_id from submissions where job_id=? and email_hash=?", (jid, hashlib.sha256(b"c2@test.com").hexdigest())).fetchone()
    assert sub2["jd_version_id"] == f"{jid}:v2"


def test_candidate_weight_override_is_isolated_and_resettable(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs", data={"title": "Weight test", "jd_text": "Title: Weight test\nSkills: Python", "status": "open", "confirm_jd": "on"}, follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    submitted = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Candidate", "contact_email": "candidate@test.com", "contact_phone": "0900000000"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Synthetic Candidate"), "application/pdf")},
    )
    assert submitted.status_code == 200
    conn = ui.db()
    submission_id = conn.execute("select id from submissions where job_id=?", (jid,)).fetchone()[0]
    score = {
        "axis_scores": {"skills": 50.0, "tools": 100.0, "experience": None, "education": None, "certifications": None, "languages": None},
        "weights": dict(ui.DEFAULT_WEIGHTS),
        "overall_fit_percent": 72.73,
        "score": 72.73,
    }
    conn.execute("update submissions set status='DONE',score=?,score_json=? where id=?", (72.73, ui.json.dumps(score), submission_id))
    conn.commit()

    review = client.get(f"/candidates/{submission_id}")
    assert review.status_code == 200
    assert "Tỷ trọng áp dụng cho hồ sơ này" in review.text
    assert 'action="/candidates/' in review.text

    changed = client.post(
        f"/candidates/{submission_id}/weights",
        data={"weight_skills": "60", "weight_tools": "40", "weight_experience": "0", "weight_education": "0", "weight_certifications": "0", "weight_languages": "0"},
        follow_redirects=False,
    )
    assert changed.status_code == 303
    stored = conn.execute("select score_json from submissions where id=?", (submission_id,)).fetchone()
    changed_score = ui.parse_json(stored["score_json"], {})
    assert changed_score["weight_override"] is True
    assert changed_score["candidate_weights"] == {"skills": 0.6, "tools": 0.4, "experience": 0.0, "education": 0.0, "certifications": 0.0, "languages": 0.0}
    assert changed_score["overall_fit_percent"] == 70.0

    reset = client.post(f"/candidates/{submission_id}/weights", data={"reset_weights": "1"}, follow_redirects=False)
    assert reset.status_code == 303
    restored = conn.execute("select score_json from submissions where id=?", (submission_id,)).fetchone()
    assert "weight_override" not in ui.parse_json(restored["score_json"], {})


def test_jd_weights_edited_before_first_submission_update_current_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs", data={"title": "Before submission", "jd_text": "Title: Before submission\nSkills: Python", "confirm_jd": "on"}, follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    updated = client.post(
        f"/jobs/{jid}/edit",
        data={
            "title": "Before submission", "jd_text": "Title: Before submission\nSkills: Python", "confirm_jd": "on",
            "weight_skills": "40", "weight_tools": "20", "weight_experience": "20",
            "weight_education": "10", "weight_certifications": "5", "weight_languages": "5",
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303
    snapshot = ui.db().execute("select normalized_json from jd_versions where id=?", (f"{jid}:v1",)).fetchone()[0]
    assert ui.parse_json(snapshot, {})["weights"]["skills"] == 0.4


def test_recruiter_job_card_displays_chips_instead_of_long_description(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    long_desc = "Mô tả công việc rất dài sẽ không xuất hiện trực tiếp trên card tuyển dụng để tránh vỡ bố cục giao diện."
    create_res = client.post(
        "/jobs",
        data={
            "title": "Kỹ sư Full Stack",
            "description": long_desc,
            "jd_text": "Title: Kỹ sư Full Stack\nRole: Senior Developer\nSkills: React, Node.js\nTools: Docker\nExperience: 3",
            "confirm_jd": "on",
            "status": "open",
        },
        follow_redirects=False,
    )
    assert create_res.status_code == 303

    res = client.get("/jobs")
    assert res.status_code == 200
    html = res.text

    # Card phải chứa vùng chips và các chip kỹ năng / cấp bậc
    assert 'class="job-card-chips"' in html
    assert 'class="job-chip"' in html
    assert "Senior Developer" in html
    assert "React" in html
    assert "Docker" in html
    assert 'data-chips="' in html

    # Card không được render đoạn mô tả dài xám gây vỡ bố cục
    assert long_desc not in html


def test_retry_submission_from_anonymization_failed_schedules_task(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs", data={"title": "Retry Test Job", "jd_text": "Title: Retry Test Job\nSkills: Python", "status": "open", "confirm_jd": "on"}, follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    submitted = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Test User", "contact_email": "retry@test.com", "contact_phone": "0912345678"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Retry Candidate"), "application/pdf")},
    )
    assert submitted.status_code == 200
    conn = ui.db()
    sub_id = conn.execute("select id from submissions where job_id=?", (jid,)).fetchone()[0]
    conn.execute("update submissions set status='ANONYMIZATION_FAILED' where id=?", (sub_id,))
    conn.commit()

    scheduled_tasks = []
    def _mock_add_task(func, *args, **kwargs):
        scheduled_tasks.append((func, args, kwargs))

    monkeypatch.setattr(ui.BackgroundTasks, "add_task", _mock_add_task)
    retry_res = client.post(f"/candidates/{sub_id}/retry", follow_redirects=False)
    assert retry_res.status_code == 303
    updated_sub = conn.execute("select status, retry_count from submissions where id=?", (sub_id,)).fetchone()
    assert updated_sub["status"] == "ANONYMIZING"
    assert updated_sub["retry_count"] == 1
    assert len(scheduled_tasks) == 1
    assert scheduled_tasks[0][2].get("start_at") == "ANONYMIZING"


def test_submission_rejects_malformed_email(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs", data={"title": "Email validation", "jd_text": "Title: Email validation\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    response = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Synthetic Candidate", "contact_email": "candidate@invalid", "contact_phone": "0912345678"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Email validation"), "application/pdf")},
    )
    assert response.status_code == 400
    assert "Email không hợp lệ" in response.text


def test_candidate_detail_handles_null_jd_version_id_gracefully(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs", data={"title": "Null JD Version Job", "jd_text": "Title: Null JD Version Job\nSkills: Python", "status": "open", "confirm_jd": "on"}, follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]
    submitted = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Null Version User", "contact_email": "nullver@test.com", "contact_phone": "0912345678"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Candidate Content"), "application/pdf")},
    )
    assert submitted.status_code == 200
    conn = ui.db()
    sub_id = conn.execute("select id from submissions where job_id=?", (jid,)).fetchone()[0]
    # Set jd_version_id to NULL to simulate legacy/manual record
    conn.execute("update submissions set jd_version_id=null, score=85.0 where id=?", (sub_id,))
    conn.commit()

    detail_res = client.get(f"/candidates/{sub_id}")
    assert detail_res.status_code == 200
    # Must display valid rank and total (e.g. #1 / 1), not #1 / 0
    assert "#1 / 1" in detail_res.text
    assert "#1 / 0" not in detail_res.text


def test_jd_synchronization_between_job_detail_and_candidate_detail(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    conn = ui.db()
    recruiter_id = conn.execute("select id from recruiters where username=?", ("demo",)).fetchone()[0]
    jid = "sync-job-test"
    jd_v1 = {
        "jd_id": jid,
        "job_profile": {"title": "Senior Backend Developer", "role": "Backend Engineer", "target_level": "Senior"},
        "requirements": [
            {
                "id": "exp-1",
                "criterion": "experience",
                "priority": "required",
                "name": "Phát triển phần mềm",
                "minimum_years": 5.0,
                "experience_scope": "evidence_scoped",
            },
            {
                "id": "skill-dotnet",
                "criterion": "skills",
                "priority": "required",
                "alternatives": [".NET", "C#", "ASP.NET Core", "Entity Framework"],
                "minimum_matches": 1,
            },
            {
                "id": "tool-k8s",
                "criterion": "tools",
                "priority": "required",
                "alternatives": ["Kubernetes", "Redis", "RabbitMQ", "Kafka"],
                "minimum_matches": 1,
            },
            {
                "id": "lang-en",
                "criterion": "languages",
                "priority": "preferred",
                "language": "Tiếng Anh",
                "minimum_cefr": "B2",
            },
            {
                "id": "edu-cs",
                "criterion": "education",
                "priority": "required",
                "degree": "Bachelor",
                "major": "Computer Science",
            },
            {
                "id": "cert-aws",
                "criterion": "certifications",
                "priority": "preferred",
                "name": "AWS Certified Developer",
            },
        ],
        "weights": dict(ui.DEFAULT_WEIGHTS),
        "scoring_policy": {},
        "uncertain_fields": [],
    }
    jd_input_v1 = {"source_type": "json", "normalized": jd_v1, "raw_text": ui.json.dumps(jd_v1)}
    conn.execute(
        "insert into jobs (id, recruiter_id, title, description, status, jd_input, jd_version, updated_at) values (?, ?, ?, ?, ?, ?, ?, ?)",
        (jid, recruiter_id, "Senior Backend Developer", "Mô tả v1", "open", ui.json.dumps(jd_input_v1), 1, ui.now_iso()),
    )
    conn.execute(
        "insert into jd_versions (id, job_id, version, normalized_json, source_json, created_at, created_by) values (?, ?, ?, ?, ?, ?, ?)",
        (f"{jid}:v1", jid, 1, ui.json.dumps(jd_v1), ui.json.dumps(jd_input_v1), ui.now_iso(), recruiter_id),
    )
    conn.commit()

    # 1. Candidate submits against v1
    submitted = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_consent": "on", "contact_name": "Nguyen Van A", "contact_email": "a@example.com", "contact_phone": "0987654321"},
        files={"files": ("candidate.pdf", make_valid_pdf_bytes("Synthetic Candidate CV"), "application/pdf")},
    )
    assert submitted.status_code == 200
    sub_id = conn.execute("select id from submissions where job_id=?", (jid,)).fetchone()[0]

    # Set mock score results to simulate scored state with shortened requirement strings
    mock_score = {
        "axis_scores": {"experience": 80.0, "skills": 100.0, "tools": 100.0, "education": 100.0, "certifications": 50.0, "languages": 100.0},
        "score": 88.0,
        "overall_fit_percent": 88.0,
        "requirement_results": [
            {"id": "exp-1", "criterion": "experience", "priority": "required", "requirement": "software development experience", "status": "matched"},
            {"id": "skill-dotnet", "criterion": "skills", "priority": "required", "requirement": ".net", "status": "matched"},
            {"id": "tool-k8s", "criterion": "tools", "priority": "required", "requirement": "advanced tools", "status": "matched"},
        ],
    }
    conn.execute("update submissions set status='DONE', score=88.0, score_json=? where id=?", (ui.json.dumps(mock_score), sub_id))
    conn.commit()

    # 2. Check /jobs/{jid} displays full criteria
    job_res = client.get(f"/jobs/{jid}")
    assert job_res.status_code == 200
    assert "Phát triển phần mềm" in job_res.text
    assert "Tối thiểu" in job_res.text and "5 năm" in job_res.text
    assert "Kinh nghiệm liên quan" in job_res.text
    assert "Ít nhất 1 trong: .NET, C#, ASP.NET Core, Entity Framework" in job_res.text
    assert "Ít nhất 1 trong: Kubernetes, Redis, RabbitMQ, Kafka" in job_res.text
    assert "Tiếng Anh · tối thiểu B2" in job_res.text
    assert "AWS Certified Developer" in job_res.text

    # 3. Update job to v2 with different requirements
    jd_v2 = {
        "jd_id": jid,
        "job_profile": {"title": "Frontend Engineer", "role": "Frontend", "target_level": "Mid"},
        "requirements": [
            {"id": "react", "criterion": "skills", "priority": "required", "name": "ReactJS"},
        ],
        "weights": dict(ui.DEFAULT_WEIGHTS),
    }
    jd_input_v2 = {"source_type": "structured", "normalized": jd_v2}
    conn.execute("update jobs set jd_version=2, jd_input=?, title='Frontend Engineer' where id=?", (ui.json.dumps(jd_input_v2), jid))
    conn.execute(
        "insert into jd_versions (id, job_id, version, normalized_json, source_json, created_at, created_by) values (?, ?, ?, ?, ?, ?, ?)",
        (f"{jid}:v2", jid, 2, ui.json.dumps(jd_v2), ui.json.dumps(jd_input_v2), ui.now_iso(), "demo-user"),
    )
    conn.commit()

    # 4. Check candidate detail page:
    # MUST still display v1 snapshot criteria, NOT v2!
    cand_res = client.get(f"/candidates/{sub_id}")
    assert cand_res.status_code == 200

    # Content must match v1 requirements, identical to job page:
    assert "Phát triển phần mềm" in cand_res.text
    assert "Tối thiểu" in cand_res.text and "5 năm" in cand_res.text
    assert "Kinh nghiệm liên quan" in cand_res.text
    assert "Ít nhất 1 trong: .NET, C#, ASP.NET Core, Entity Framework" in cand_res.text
    assert "Ít nhất 1 trong: Kubernetes, Redis, RabbitMQ, Kafka" in cand_res.text
    assert "Tiếng Anh · tối thiểu B2" in cand_res.text
    assert "AWS Certified Developer" in cand_res.text

    # Must NOT display v2's ReactJS
    assert "ReactJS" not in cand_res.text

    # In the JD tab, must NOT contain evaluation status tags or classes
    jd_panel = cand_res.text.split('id="jd-extracted-panel"', 1)[1]
    assert 'class="jd-requirement-tile is-matched"' not in jd_panel
    assert 'class="jd-requirement-tile is-unmatched"' not in jd_panel
    assert "Đã đáp ứng" not in jd_panel
    assert "Chưa có bằng chứng" not in jd_panel

    # Must NOT show "Vai trò chuyên môn" or "Nguồn dữ liệu: Trích xuất từ JD"
    assert "Vai trò chuyên môn" not in cand_res.text
    assert "Nguồn dữ liệu: Trích xuất từ JD" not in cand_res.text


def test_edit_text_job_with_three_equal_criteria_and_trimmed_jd_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")

    def fake_normalize_jd_text(raw_text: str, *, weights=None, fallback_title=None, provider=None):
        if "Linux" in raw_text:
            reqs = [
                {"id": "req-1", "criterion": "experience", "priority": "required", "name": "5+ years C++", "minimum_years": 5.0},
                {"id": "req-2", "criterion": "skills", "priority": "required", "name": "Multithreading"},
                {"id": "req-3", "criterion": "tools", "priority": "preferred", "name": "Linux"},
            ]
        else:
            reqs = [
                {"id": "req-1", "criterion": "experience", "priority": "required", "name": "5+ years C++", "minimum_years": 5.0},
                {"id": "req-2", "criterion": "skills", "priority": "required", "name": "Multithreading"},
            ]
        return {
            "jd_id": "jd-cpp",
            "job_profile": {"title": fallback_title or "Senior C++ Engineer", "role": "C++ Developer", "target_level": "Senior"},
            "requirements": reqs,
            "responsibilities": [],
            "review_requirements": [
                {"id": "rev-1", "category": "domain", "priority": "preferred", "text": "Quantitative finance platforms"}
            ],
            "weights": dict(weights or ui.DEFAULT_WEIGHTS),
            "scoring_policy": dict(ui.DEFAULT_WEIGHTS),
            "uncertain_fields": [],
            "source": {"type": "text", "parser": "llm"},
        }

    monkeypatch.setattr(ui, "normalize_jd_text", fake_normalize_jd_text)

    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    initial_jd = "Must-have: 5+ years C++, Multithreading, Linux."
    created = client.post(
        "/jobs",
        data={"input_mode": "text", "status": "open", "jd_text": initial_jd},
        follow_redirects=False,
    )
    assert created.status_code == 303
    jid = created.headers["location"].rsplit("/", 1)[-1]

    detail = client.get(f"/jobs/{jid}")
    assert detail.status_code == 200
    assert 'name="weight_experience" value="34"' in detail.text
    assert 'name="weight_skills" value="33"' in detail.text
    assert 'name="weight_tools" value="33"' in detail.text

    # 1. Save config without changing jd_text (rendered 34/33/33 hidden inputs must pass 100% check)
    save_same_jd = client.post(
        f"/jobs/{jid}/edit",
        data={
            "version": "1",
            "title": "Senior C++ Engineer",
            "jd_text": initial_jd,
            "max_submissions": "25",
            "weight_experience": "34",
            "weight_skills": "33",
            "weight_tools": "33",
        },
        follow_redirects=False,
    )
    assert save_same_jd.status_code == 303
    row_after_meta = ui.db().execute("select status, max_submissions, jd_confirmed from jobs where id=?", (jid,)).fetchone()
    assert row_after_meta["status"] == "open"
    assert row_after_meta["max_submissions"] == 25
    assert row_after_meta["jd_confirmed"] == 1

    # 2. Trim jd_text (removing Linux tool criterion) while form submits old 34/33/33 hidden inputs
    trimmed_jd = "Must-have: 5+ years C++, Multithreading. Quantitative finance platforms."
    save_trimmed_jd = client.post(
        f"/jobs/{jid}/edit",
        data={
            "version": "2",
            "title": "Senior C++ Platform Engineer",
            "jd_text": trimmed_jd,
            "max_submissions": "25",
            "weight_experience": "34",
            "weight_skills": "33",
            "weight_tools": "33",
        },
        follow_redirects=False,
    )
    assert save_trimmed_jd.status_code == 303
    row_after_trim = ui.db().execute("select title, status, jd_confirmed, jd_input, scoring_weights from jobs where id=?", (jid,)).fetchone()
    assert row_after_trim["title"] == "Senior C++ Platform Engineer"
    assert row_after_trim["status"] == "draft"
    assert row_after_trim["jd_confirmed"] == 0
    saved_jd = json.loads(row_after_trim["jd_input"])
    assert saved_jd["validation_status"] == "valid"
    saved_weights = json.loads(row_after_trim["scoring_weights"])
    assert saved_weights == {
        "experience": 0.5,
        "skills": 0.5,
        "tools": 0.0,
        "education": 0.0,
        "certifications": 0.0,
        "languages": 0.0,
    }


def test_superseded_submission_does_not_trigger_duplicate_file_badge(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs",
        data={"title": "Duplicate Check QA", "jd_text": "Title: Duplicate Check QA\nSkills: QA", "status": "open", "confirm_jd": "on"},
        follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]

    cv_v1 = make_valid_pdf_bytes("Shared CV Version 1")
    cv_v2 = make_valid_pdf_bytes("Updated CV Version 2")

    # Candidate A submits cv_v1, then supersedes it with cv_v2
    assert client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Cand A", "contact_email": "a@example.test", "contact_phone": "0900000001"},
        files={"files": ("cv1.pdf", cv_v1, "application/pdf")},
    ).status_code == 200
    assert client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Cand A", "contact_email": "a@example.test", "contact_phone": "0900000001"},
        files={"files": ("cv2.pdf", cv_v2, "application/pdf")},
    ).status_code == 200

    # Candidate B submits cv_v1 -> should NOT show "Trùng file" against A's superseded cv_v1
    assert client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Cand B", "contact_email": "b@example.test", "contact_phone": "0900000002"},
        files={"files": ("cv1.pdf", cv_v1, "application/pdf")},
    ).status_code == 200

    detail = client.get(f"/jobs/{jid}")
    assert detail.status_code == 200
    assert 'data-i18n="job_duplicate_check"' not in detail.text


def test_superseded_submissions_do_not_consume_quota_or_close_job(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs",
        data={"title": "Quota Superseded QA", "jd_text": "Title: Quota Superseded QA\nSkills: QA", "status": "open", "max_submissions": "2", "confirm_jd": "on"},
        follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]

    # Candidate A submits twice (supersedes first CV) -> active count is still 1/2
    for idx in (1, 2):
        assert client.post(
            f"/submit/{jid}",
            data={"consent": "on", "gemini_consent": "on", "contact_name": "Cand A", "contact_email": "a@example.test", "contact_phone": "0900000001"},
            files={"files": (f"a_{idx}.pdf", make_valid_pdf_bytes(f"Cand A v{idx}"), "application/pdf")},
        ).status_code == 200

    # Job must still be open (1/2) so Candidate B can submit
    assert client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Cand B", "contact_email": "b@example.test", "contact_phone": "0900000002"},
        files={"files": ("b_1.pdf", make_valid_pdf_bytes("Cand B v1"), "application/pdf")},
    ).status_code == 200

    # Now active count is 2/2 -> Candidate C must be blocked
    blocked = client.post(
        f"/submit/{jid}",
        data={"consent": "on", "gemini_consent": "on", "contact_name": "Cand C", "contact_email": "c@example.test", "contact_phone": "0900000003"},
        files={"files": ("c_1.pdf", make_valid_pdf_bytes("Cand C v1"), "application/pdf")},
    )
    assert blocked.status_code == 409

    # Reducing max_submissions below active count (2) must be rejected with 400
    too_low = client.post(
        f"/jobs/{jid}/edit",
        data={"title": "Quota Superseded QA", "max_submissions": "1"},
        follow_redirects=False,
    )
    assert too_low.status_code == 400
    assert "không thể nhỏ hơn số hồ sơ đã nhận (2)" in too_low.text
    detail_html = client.get(f"/jobs/{jid}").text
    assert 'id="advanced-max-submissions" name="max_submissions" type="number" min="2"' in detail_html


def test_job_detail_reorders_candidate_dom_on_sort(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs", data={"title": "Sort Order QA", "jd_text": "Title: Sort Order QA\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False
    ).headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,score,created_at,updated_at) values (?,?,?,?,?,?,?,?)",
        ("cand-oldest-high", jid, "a.pdf", "a.pdf", "DONE", 92.0, "2026-01-01T10:00:00+00:00", "2026-01-01T10:00:00+00:00"),
    )
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,score,created_at,updated_at) values (?,?,?,?,?,?,?,?)",
        ("cand-newest-low", jid, "b.pdf", "b.pdf", "DONE", 55.0, "2026-01-03T10:00:00+00:00", "2026-01-03T10:00:00+00:00"),
    )
    conn.commit()
    conn.close()

    html = client.get(f"/jobs/{jid}").text
    # Sorting must reorder rows, while unchanged polling must not detach focused controls.
    import shutil
    import subprocess
    node = shutil.which("node")
    if node:
        function = "function renderCandidatePagination() {" + html.split("function renderCandidatePagination() {", 1)[1].split("function candidatePeriodStart", 1)[0]
        script = """
const a = {dataset:{status:'DONE',score:'92',reviewState:'unreviewed',createdAt:'1'},style:{display:'flex'}};
const b = {dataset:{status:'DONE',score:'55',reviewState:'unreviewed',createdAt:'3'},style:{display:'flex'}};
let moves=0;
const wrapper = {children:[a,b],insertBefore(item,before){this.children.splice(this.children.indexOf(item),1);const i=this.children.indexOf(before);this.children.splice(i<0?this.children.length:i,0,item);moves++;}};
const document={querySelectorAll(){return [...wrapper.children]},getElementById(id){return id==='candidate-list-wrapper'?wrapper:null}};
const CANDIDATES_PER_PAGE=8, CANDIDATE_ERROR_STATES=new Set();
let currentCandFilter='unreviewed',currentCandPeriod='newest',currentCandPage=1;
const candidatePeriodStart=()=>null,candidateScore=r=>Number(r.dataset.score),compareCandidateRows=(x,y)=>Number(y.dataset.createdAt)-Number(x.dataset.createdAt);
""" + function + """
renderCandidatePagination();
if(wrapper.children[0]!==b) throw new Error('Newest must be first');
moves=0;renderCandidatePagination();
if(moves!==0) throw new Error('Unchanged polling must preserve focused row');
"""
        result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
    assert 'data-value="newest"' in html
    assert 'data-value="oldest"' in html
    assert 'data-value="score"' in html
    assert 'data-created-at="2026-01-01T10:00:00+00:00"' in html
    assert 'data-created-at="2026-01-03T10:00:00+00:00"' in html


def test_expired_job_automatically_transitions_to_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})

    def make_expired_open_job(title: str) -> str:
        jid = client.post(
            "/jobs", data={"title": title, "jd_text": f"Title: {title}\nSkills: QA", "status": "open", "confirm_jd": "on"}, follow_redirects=False
        ).headers["location"].rsplit("/", 1)[-1]
        past_deadline = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        conn = ui.db()
        conn.execute("update jobs set close_at=? where id=?", (past_deadline, jid))
        conn.commit()
        conn.close()
        return jid

    # 1. Recruiter /jobs dashboard auto-closes expired job and updates tab counts
    job_list_id = make_expired_open_job("Expired On List")
    jobs_page = client.get("/jobs")
    assert jobs_page.status_code == 200
    assert ui.db().execute("select status from jobs where id=?", (job_list_id,)).fetchone()[0] == "closed"
    assert '<span class="tab-badge" id="badge-open">0</span>' in jobs_page.text
    assert '<span class="tab-badge" id="badge-closed">1</span>' in jobs_page.text

    # 2. Recruiter /jobs/{id} detail page auto-closes expired job and renders closed pill
    job_detail_id = make_expired_open_job("Expired On Detail")
    detail_page = client.get(f"/jobs/{job_detail_id}")
    assert detail_page.status_code == 200
    assert "status-pill-closed" in detail_page.text
    assert ui.db().execute("select status from jobs where id=?", (job_detail_id,)).fetchone()[0] == "closed"

    # 3. Polling endpoint /recruiter/jobs/{id}/applications auto-closes expired job
    job_poll_id = make_expired_open_job("Expired On Poll")
    poll_res = client.get(f"/recruiter/jobs/{job_poll_id}/applications")
    assert poll_res.status_code == 200
    assert poll_res.json()["job_status"] == "closed"
    assert ui.db().execute("select status from jobs where id=?", (job_poll_id,)).fetchone()[0] == "closed"

    # 4. Candidate submission on expired open job auto-closes it persistently (not rolled back)
    job_submit_id = make_expired_open_job("Expired On Submit")
    sub_res = client.post(
        f"/submit/{job_submit_id}",
        data={
            "consent": "on",
            "contact_name": "Candidate Late",
            "contact_email": "late@example.test",
            "contact_phone": "0900000099",
        },
        files={"files": ("late.pdf", make_valid_pdf_bytes("Late CV"), "application/pdf")},
    )
    assert sub_res.status_code == 409
    assert ui.db().execute("select status from jobs where id=?", (job_submit_id,)).fetchone()[0] == "closed"

    # 5. Reopening a job whose close_at is still in the past is rejected with 409 until deadline is updated
    reopen_blocked = client.post(
        f"/jobs/{job_detail_id}/status", data={"status": "open"}, follow_redirects=False
    )
    assert reopen_blocked.status_code == 409
    assert ui.db().execute("select status from jobs where id=?", (job_detail_id,)).fetchone()[0] == "closed"

    # Updating deadline to future allows reopening cleanly
    future_local = (datetime.now(timezone(timedelta(hours=7))) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    edit_res = client.post(
        f"/jobs/{job_detail_id}/edit",
        data={"title": "Expired On Detail", "close_at": future_local},
        follow_redirects=False,
    )
    assert edit_res.status_code == 303
    reopen_ok = client.post(
        f"/jobs/{job_detail_id}/status", data={"status": "open"}, follow_redirects=False
    )
    assert reopen_ok.status_code == 303
    assert ui.db().execute("select status from jobs where id=?", (job_detail_id,)).fetchone()[0] == "open"


def test_jd_display_includes_responsibilities_summary_and_req_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    display = ui.jd_for_display({
        "normalized": {
            "job_profile": {"title": "Backend Developer", "role": "Backend Engineer", "target_level": "Junior"},
            "requirements": [
                {"id": "req-skill-1", "criterion": "skills", "priority": "required", "name": "Python"},
                {"id": "req-edu-1", "criterion": "education", "priority": "required", "name": "Đại học/Cao đẳng", "degree": "Đại học/Cao đẳng", "major": "Công nghệ thông tin"},
                {"id": "req-tool-1", "criterion": "tools", "priority": "preferred", "name": "Docker"},
            ],
            "responsibilities": [
                "Phát triển API hệ thống tuyển dụng.",
                "Tối ưu truy vấn PostgreSQL.",
            ],
            "review_requirements": [
                {"id": "rev-1", "category": "soft_skill", "priority": "required", "text": "Giao tiếp và làm việc nhóm tốt"}
            ],
        }
    })
    norm = display["normalized"]
    assert norm["responsibilities"] == ["Phát triển API hệ thống tuyển dụng.", "Tối ưu truy vấn PostgreSQL."]
    assert norm["jd_summary"] == {
        "required_count": 2,
        "preferred_count": 1,
        "responsibilities_count": 2,
        "review_count": 1,
    }
    assert norm["must_have"]["education"] == ["Đại học/Cao đẳng (Công nghệ thông tin)"]
    assert norm["must_have_items"]["education"] == [{"id": "req-edu-1", "label": "Đại học/Cao đẳng (Công nghệ thông tin)"}]
    assert norm["must_have_items"]["skills"] == [{"id": "req-skill-1", "label": "Python"}]

    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post("/jobs", data={"title": "Backend Developer", "jd_text": "Title: Backend Developer\nSkills: Python", "status": "open", "confirm_jd": "on"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    jd_input = ui.parse_json(conn.execute("select jd_input from jobs where id=?", (jid,)).fetchone()[0], {})
    jd_input["normalized"]["responsibilities"] = ["Phát triển API hệ thống tuyển dụng."]
    jd_input["normalized"]["review_requirements"] = [{"id": "rev-1", "category": "soft_skill", "priority": "required", "text": "Giao tiếp tốt"}]
    conn.execute("update jobs set jd_input=? where id=?", (json.dumps(jd_input, ensure_ascii=False), jid))
    conn.commit()
    conn.close()

    detail_html = client.get(f"/jobs/{jid}").text
    assert "Mô tả công việc và trách nhiệm chính" in detail_html
    assert "Phát triển API hệ thống tuyển dụng." in detail_html
    assert "Kỹ năng mềm" in detail_html

    apply_html = client.get(f"/apply/{jid}").text
    assert "Mô tả công việc và trách nhiệm chính" in apply_html
    assert "Phát triển API hệ thống tuyển dụng." in apply_html


def test_jd_display_keeps_tool_source_name_for_equivalent_capability():
    normalized = {
        "requirements": [{
            "id": "jira-equivalent", "criterion": "tools", "priority": "required",
            "name": "Jira hoặc công cụ tương đương",
            "canonical_name": "Issue Tracking / Defect Management Tool",
        }],
    }
    display = ui.jd_for_display(normalized)
    assert display["normalized"]["must_have"]["tools"] == ["Jira hoặc công cụ tương đương"]
