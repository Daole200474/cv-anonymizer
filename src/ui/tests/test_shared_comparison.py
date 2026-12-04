"""Shared comparison rendering and candidate authorization, synthetic records only."""
from datetime import datetime, timedelta, timezone
import json

import pytest
from fastapi.testclient import TestClient

from src.ui import app as ui
from test_comparison_evidence import profile


@pytest.fixture
def comparison_client(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "ui.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    monkeypatch.setattr(ui, "RUNTIME", tmp_path)
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.delenv("PGHOST", raising=False)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "Synthetic Tester", "role": "Manual Tester",
        "skills": "SQL Querying", "certifications": "ISTQB Foundation"}, follow_redirects=False)
    job_id = created.headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    jd = json.loads(conn.execute("select jd_input from jobs where id=?", (job_id,)).fetchone()[0])["normalized"]
    req = next(item for item in jd["requirements"] if item["criterion"] == "skills")
    score = {"overall_fit_percent": 61.78, "criteria": {
        "skills": {"score": 88.89}, "tools": {"score": 50}, "education": {"score": 100},
        "certifications": {"score": 0}, "experience": {"score": None}, "languages": {"score": 70}},
        "comment": {"interview_questions": ["INTERNAL_INTERVIEW_MARKER"]},
        "requirement_results": [{"id": req["id"], "criterion": "skills", "priority": "required",
            "requirement": "SQL Querying", "status": "matched",
            "evidence": [{"path": "work_experience[0].responsibilities[4]", "value": "Wrote SQL queries to validate data."}]}]}
    artifact = tmp_path / "cv" / "anonymized" / "synthetic.pdf"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"%PDF-1.4 synthetic fixture")
    conn.execute("insert into submissions(id,job_id,filename,path,status,score,extracted_json,score_json,anonymized_path,contact_json) values (?,?,?,?,?,?,?,?,?,?)",
        ("shared-view", job_id, "PRIVATE_FILENAME.pdf", "unused", "DONE", 61.78, json.dumps(profile()),
         json.dumps(score), str(artifact), '{"email":"PRIVATE_CONTACT_MARKER"}'))
    for token, sid, days in [("own-token", "shared-view", 1), ("expired-token", "shared-view", -1)]:
        conn.execute("insert into candidate_access_tokens(token_hash,submission_id,expires_at,created_at) values (?,?,?,?)",
            (ui.token_hash(token), sid, (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(), ui.now_iso()))
    conn.commit()
    return client, conn, artifact


def test_both_audiences_share_scores_evidence_and_jd_snapshot(comparison_client):
    client, conn, _ = comparison_client
    recruiter = client.get("/candidates/shared-view")
    client.get("/logout")
    candidate = client.get("/applications/shared-view/comparison?token=own-token")
    assert recruiter.status_code == candidate.status_code == 200
    for page in (recruiter, candidate):
        assert 'data-score-group="skills"' in page.text
        assert "88.89%" in page.text and "50%" in page.text and "100%" in page.text
        assert "is-complete" in page.text and "is-partial" in page.text and "is-zero" in page.text
        assert 'comparison-score-grid' not in page.text
        assert 'comparison-category-heading' in page.text
        assert 'comparison-inline-percent' in page.text
        assert 'Chưa có thông tin trong CV' in page.text
        assert "Không áp dụng" in page.text
        assert 'data-evidence-path="work_experience[0].responsibilities[4]" class="is-jd-matched-text"' in page.text
        assert 'data-matched-req-ids=' in page.text
        assert "Synthetic Tester" in page.text and "SQL Querying" in page.text
        assert '/static/comparison.js' in page.text
    assert 'id="extracted-json-details"' in recruiter.text
    for private in ("PRIVATE_CONTACT_MARKER", "PRIVATE_FILENAME", "INTERNAL_INTERVIEW_MARKER",
                    'id="extracted-json-details"', 'id="jd-json-details"', '/candidates/shared-view/'):
        assert private not in candidate.text
    assert candidate.headers["cache-control"] == "no-store"
    assert candidate.headers["referrer-policy"] == "no-referrer"
    # Later edits to the job must not silently substitute a different JD.
    conn.execute("update jobs set title='CHANGED_TITLE',jd_input='{}'")
    conn.commit()
    assert "Synthetic Tester" in client.get("/applications/shared-view/comparison?token=own-token").text


@pytest.mark.parametrize("token", ["", "wrong-token", "expired-token"])
@pytest.mark.parametrize("resource", ["comparison", "anonymized"])
def test_candidate_comparison_rejects_invalid_tokens(comparison_client, token, resource):
    client, _, _ = comparison_client
    assert client.get(f"/applications/shared-view/{resource}?token={token}").status_code == 401
    assert client.get(f"/applications/another-candidate/{resource}?token=own-token").status_code == 401


def test_comparison_waits_for_completion_and_serves_only_authorized_artifact(comparison_client, tmp_path):
    client, conn, artifact = comparison_client
    response = client.get("/applications/shared-view/anonymized?token=own-token")
    assert response.status_code == 200 and response.content == artifact.read_bytes()
    assert response.headers["cache-control"] == "no-store"
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"must not be served")
    conn.execute("update submissions set anonymized_path=?", (str(outside),))
    conn.commit()
    assert client.get("/applications/shared-view/anonymized?token=own-token").status_code == 404
    conn.execute("update submissions set status='SCORING'")
    conn.commit()
    assert client.get("/applications/shared-view/comparison?token=own-token").status_code == 409
