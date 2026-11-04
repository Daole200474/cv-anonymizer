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


def test_two_jd_input_modes_normalize_or_block_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    form = client.post("/jobs", data={"input_mode": "structured", "title": "Manual QA", "skills": "API testing, SQL", "status": "open"}, follow_redirects=False)
    form_id = form.headers["location"].rsplit("/", 1)[-1]
    form_jd = ui.parse_json(ui.db().execute("select jd_input from jobs where id=?", (form_id,)).fetchone()[0], {})
    assert form_jd["normalized"]["must_have"]["skills"] == ["API testing", "SQL"]
    assert form_jd["normalized"]["source"]["parser"] == "structured-form"

    def unavailable(_text, **_kwargs):
        raise ui.JDParserBlocked("LLM_API_KEY is not set")

    monkeypatch.setattr(ui, "normalize_jd_text", unavailable)
    text = client.post("/jobs", data={"input_mode": "text", "jd_text": "QA Engineer: Must have API testing", "status": "open"}, follow_redirects=False)
    text_id = text.headers["location"].rsplit("/", 1)[-1]
    text_job = ui.db().execute("select status,jd_input from jobs where id=?", (text_id,)).fetchone()
    assert text_job["status"] == "draft"
    assert ui.parse_json(text_job["jd_input"], {})["validation_status"] == "blocked"
    assert client.post(f"/jobs/{text_id}/status", data={"status": "open"}, follow_redirects=False).status_code == 409
    assert b"JD \xc4\x91ang ch\xe1\xbb\x9d chu\xe1\xba\xa9n h\xc3\xb3a" not in client.get("/jobs/open").content

    def parsed(_text, **_kwargs):
        return ui.validate_jd({
            "jd_id": "synthetic-qa", "title": "QA Engineer", "role": "Manual Tester",
            "must_have": {"skills": ["API testing"], "tools": ["Postman"]},
            "nice_to_have": {}, "weights": ui.DEFAULT_WEIGHTS,
        })

    monkeypatch.setattr(ui, "normalize_jd_text", parsed)
    retry = client.post(f"/jobs/{text_id}/retry-jd", follow_redirects=False)
    assert retry.status_code == 303
    assert client.post(f"/jobs/{text_id}/status", data={"status": "open"}, follow_redirects=False).status_code == 303
    assert b"QA Engineer" in client.get("/jobs/open").content


def test_qualified_target_closes_only_after_enough_scored_cvs(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "QA", "status": "open", "qualified_threshold": "75", "qualified_target": "2", "close_when_qualified": "on"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    for score in (80, 70):
        conn.execute("insert into submissions (id,job_id,filename,path,status,score) values (?,?,?,?,?,?)", (str(score), jid, "synthetic.pdf", "synthetic", "scored", score))
    conn.commit()
    assert b"QA" in client.get("/jobs/open").content
    conn.execute("update submissions set score=90 where id='70'")
    conn.commit()
    assert b"QA" not in client.get("/jobs/open").content


def test_job_posted_time_tracks_latest_open_transition(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "QA", "status": "open"}, follow_redirects=False)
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
    created = client.post("/jobs", data={"title": "Synthetic QA", "description": "Old summary", "status": "open"}, follow_redirects=False)
    jid = created.headers["location"].rsplit("/", 1)[-1]
    initial = ui.db().execute("select open_at from jobs where id=?", (jid,)).fetchone()[0]
    assert initial
    listing = client.get("/jobs/open").text
    assert 'class="posted-date"' in listing
    assert ui.display_date(initial) in listing
    assert ui.display_datetime(initial) not in listing
    edit = client.get(f"/jobs/{jid}/edit")
    assert edit.status_code == 200
    updated = client.post(f"/jobs/{jid}/edit", data={"title": "Updated QA", "description": "New summary", "role": "Manual Tester", "skills": "SQL", "max_submissions": "15", "open_at": "2026-01-01T08:00"}, follow_redirects=False)
    assert updated.status_code == 303
    row = ui.db().execute("select * from jobs where id=?", (jid,)).fetchone()
    assert row["title"] == "Updated QA" and row["max_submissions"] == 15
    assert row["open_at"].startswith("2026-01-01T08:00")
    jd = ui.parse_json(row["jd_input"], {})
    assert jd["normalized"]["must_have"]["skills"] == ["SQL"]


def test_job_tabs_archive_and_open_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "Archive QA", "description": "To be archived", "skills": "Python, pytest", "role": "QA Lead", "status": "open"}, follow_redirects=False)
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
