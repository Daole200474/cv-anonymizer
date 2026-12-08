from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from src.ui import app as ui

UI_ROOT = Path(__file__).resolve().parents[2]


def test_auth01_candidate_ranking_updates_after_custom_weight_override(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    from conftest import synthetic_normalize_jd_text
    monkeypatch.setattr(ui, "normalize_jd_text", synthetic_normalize_jd_text)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs",
        data={"title": "Ranking QA", "jd_text": "Title: Ranking QA\nSkills: Python\nTools: Postman", "status": "open", "confirm_jd": "on"},
        follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]

    conn = ui.db()
    score_a = {
        "axis_scores": {"skills": 80.0, "tools": 20.0},
        "weights": {"skills": 0.5, "tools": 0.5},
        "overall_fit_percent": 50.0,
        "score": 50.0,
    }
    score_b = {
        "axis_scores": {"skills": 40.0, "tools": 40.0},
        "weights": {"skills": 0.5, "tools": 0.5},
        "overall_fit_percent": 40.0,
        "score": 40.0,
    }
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,score,score_json,jd_version_id,is_superseded) values (?,?,?,?,?,?,?,?,0)",
        ("sub-a", jid, "a.pdf", "a.pdf", "DONE", 50.0, json.dumps(score_a), f"{jid}:v1"),
    )
    conn.execute(
        "insert into submissions (id,job_id,filename,path,status,score,score_json,jd_version_id,is_superseded) values (?,?,?,?,?,?,?,?,0)",
        ("sub-b", jid, "b.pdf", "b.pdf", "DONE", 40.0, json.dumps(score_b), f"{jid}:v2"),
    )
    conn.commit()

    # Initially A (50.0) is #1 / 2 and B (40.0) is #2 / 2
    assert "#1 / 2" in client.get("/candidates/sub-a").text
    assert "#2 / 2" in client.get("/candidates/sub-b").text

    # Lower A's score via custom weight override (10% skills, 90% tools -> 26.0)
    res = client.post(
        "/candidates/sub-a/weights",
        data={"weight_skills": "10", "weight_tools": "90", "weight_experience": "0", "weight_education": "0", "weight_certifications": "0", "weight_languages": "0"},
        follow_redirects=False,
    )
    assert res.status_code == 303

    # Ranking must update immediately: B (40.0) -> #1 / 2, A (26.0) -> #2 / 2
    assert "#2 / 2" in client.get("/candidates/sub-a").text
    assert "#1 / 2" in client.get("/candidates/sub-b").text


def test_auth02_and_auth05_weight_colors_and_progress_bar_css():
    css = (UI_ROOT / "static" / "styles.css").read_text(encoding="utf-8")
    # AUTH-02: :nth-child must not override semantic .segment-* colors
    assert ".weight-allocation-segment:nth-child(1)" not in css
    assert ".dot-experience,.segment-experience{background:#16a34a}" in css
    # AUTH-05: progress bar uses explicit appearance:none + track/value colors
    assert ".score-axis-row progress::-webkit-progress-bar{background:#e2e8f0" in css
    assert ".progress-experience::-webkit-progress-value" in css


def test_auth03_and_auth04_account_uses_post_logout_and_has_i18n_switcher(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    html = client.get("/account").text
    assert '<form method="post" action="/logout"' in html
    assert 'href="/logout"' not in html
    assert 'class="floating-lang"' in html
    assert '/static/i18n.js' in html
