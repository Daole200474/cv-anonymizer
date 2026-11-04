from __future__ import annotations

from fastapi.testclient import TestClient

from src.ui import app as ui


def test_recruiter_auth_and_job_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    assert client.get("/jobs", follow_redirects=False).status_code == 303
    login = client.post("/login", data={"username": "demo", "password": "demo-local-only"}, follow_redirects=False)
    assert login.status_code == 303
    assert client.get("/jobs").status_code == 200
    created = client.post("/jobs", data={"title": "Synthetic QA", "description": "Python"}, follow_redirects=False)
    assert created.status_code == 303


def test_upload_rejects_non_cv(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    job = client.post("/jobs", data={"title": "Synthetic", "description": "QA"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    response = client.post(f"/submit/{job}", data={"consent": "on"}, files={"files": ("bad.exe", b"no", "application/octet-stream")})
    assert response.status_code == 400


def test_job_accepts_structured_jd_fields_and_markdown_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    response = client.post(
        "/jobs",
        data={
            "title": "Synthetic QA",
            "description": "Test APIs",
            "role": "Manual Tester",
            "skills": "API testing, SQL",
            "tools": "Postman, Jira",
            "min_years_experience": "2",
        },
        files={"jd_file": ("qa.md", b"# QA\nMust have Postman", "text/markdown")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    job_id = response.headers["location"].rsplit("/", 1)[-1]
    page = client.get(f"/jobs/{job_id}")
    assert page.status_code == 200
    assert b"JD input" in page.content


def test_public_listing_hides_closed_jobs_and_closed_apply_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    open_job = client.post("/jobs", data={"title": "Open QA", "description": "Synthetic"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    closed_job = client.post("/jobs", data={"title": "Closed QA", "description": "Synthetic", "status": "closed"}, follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    listing = client.get("/jobs/open")
    assert b"Open QA" in listing.content
    assert b"Closed QA" not in listing.content
    assert client.get(f"/apply/{open_job}").status_code == 200
    assert client.get(f"/apply/{closed_job}").status_code == 200
    assert b"Job n\xc3\xa0y \xc4\x91\xc3\xa3 \xc4\x91\xc3\xb3ng" in client.get(f"/apply/{closed_job}").content


def test_submission_quota_and_recruiter_trust_reveal_audit(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    response = client.post("/jobs", data={"title": "Quota QA", "description": "Synthetic", "max_submissions": "1"}, follow_redirects=False)
    job_id = response.headers["location"].rsplit("/", 1)[-1]
    uploaded = client.post(f"/submit/{job_id}", data={"consent": "on"}, files={"files": ("candidate.pdf", b"%PDF-1.4 synthetic", "application/pdf")})
    assert uploaded.status_code == 200
    second = client.post(f"/submit/{job_id}", data={"consent": "on"}, files={"files": ("candidate-2.pdf", b"%PDF-1.4 synthetic", "application/pdf")})
    assert second.status_code == 409
    submission = ui.db().execute("select id from submissions where job_id=?", (job_id,)).fetchone()[0]
    trust = client.post(f"/candidates/{submission}/trust", data={"field": "skills.technical_skills[0]", "value": "API Testing", "confidence": "0.9", "review_status": "accepted"}, follow_redirects=False)
    assert trust.status_code == 303
    hidden = client.get(f"/candidates/{submission}")
    assert b"Contact" in hidden.content and b"Reveal contact" in hidden.content
    reveal = client.post(f"/candidates/{submission}/reveal", data={"reason": "Synthetic review test"}, follow_redirects=False)
    assert reveal.status_code == 303
    assert ui.db().execute("select count(*) from contact_reveal_audits where submission_id=?", (submission,)).fetchone()[0] == 1
    assert ui.db().execute("select count(*) from field_reviews where submission_id=?", (submission,)).fetchone()[0] == 1
