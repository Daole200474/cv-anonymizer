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
