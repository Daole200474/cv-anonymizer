"""Versioned retry and publish gates, isolated synthetic SQLite records only."""
from copy import deepcopy
import json

from src.ui import app as ui
from src.scoring.jd import MockJDParser, normalize_jd_text
from test_shared_comparison import comparison_client  # noqa: F401


def contract(blocked=False):
    return normalize_jd_text("Requirements\nUse Python." if not blocked else "Responsibilities\nCollaborate with teammates.", parser=MockJDParser({
        "jd_id": "synthetic-v2", "job_profile": {"title": "V2 Engineer", "role": None, "target_level": None},
        "requirements": [] if blocked else [{"id": "python", "criterion": "tools", "priority": "required", "name": "Python", "source_quote": "Use Python."}],
        "review_requirements": [], "responsibilities": [], "uncertain_fields": [], "scoring_policy": {}, "source": {}}))


def test_retry_adds_version_without_touching_old_snapshot_or_score(comparison_client, monkeypatch):  # noqa: F811
    client, conn, _ = comparison_client
    row = conn.execute("select * from jobs limit 1").fetchone()
    job_id = row["id"]
    old = conn.execute("select * from jd_versions where job_id=?", (job_id,)).fetchone()
    original_snapshot = dict(old)
    original_score = conn.execute("select score_json from submissions where id='shared-view'").fetchone()[0]
    source = json.loads(row["jd_input"])
    source.update(source_type="text", raw_text="Requirements\nUse Python.")
    conn.execute("update jobs set jd_input=? where id=?", (json.dumps(source), job_id))
    conn.execute("update submissions set jd_version_id=?", (old["id"],))
    conn.commit()
    monkeypatch.setattr(ui, "normalize_jd_text", lambda *args, **kwargs: contract())
    assert client.post(f"/jobs/{job_id}/retry-jd", follow_redirects=False).status_code == 303
    assert dict(conn.execute("select * from jd_versions where id=?", (old["id"],)).fetchone()) == original_snapshot
    assert conn.execute("select score_json from submissions where id='shared-view'").fetchone()[0] == original_score
    assert conn.execute("select jd_version from jobs where id=?", (job_id,)).fetchone()[0] == row["jd_version"] + 1
    new = json.loads(conn.execute("select normalized_json from jd_versions where job_id=? order by version desc", (job_id,)).fetchone()[0])
    assert new["schema_version"] == 2
    page = client.get("/candidates/shared-view")
    assert page.context["normalized_jd"] == json.loads(old["normalized_json"])
    client.post(f"/jobs/{job_id}/retry-jd", follow_redirects=False)
    assert conn.execute("select count(*) from jd_versions where job_id=?", (job_id,)).fetchone()[0] == 3


def test_blocked_v2_job_cannot_be_opened_or_confirmed(comparison_client, monkeypatch):  # noqa: F811
    client, conn, _ = comparison_client
    monkeypatch.setattr(ui, "normalize_jd_text", lambda *args, **kwargs: contract(True))
    response = client.post("/jobs", data={"input_mode": "text", "title": "Blocked V2", "jd_text": "Responsibilities\nCollaborate with teammates.", "status": "open", "confirm_jd": "on"}, follow_redirects=False)
    assert response.status_code == 303
    job_id = response.headers["location"].rsplit("/", 1)[-1]
    row = conn.execute("select status,jd_confirmed,jd_input from jobs where id=?", (job_id,)).fetchone()
    assert row["status"] == "draft" and row["jd_confirmed"] == 0
    assert json.loads(row["jd_input"])["normalized"]["schema_version"] == 2
    assert client.post(f"/jobs/{job_id}/confirm-jd").status_code == 409
    assert client.post(f"/recruiter/jobs/{job_id}/publish").status_code == 409


def test_v2_display_keeps_environment_reviews_and_warning_severity():
    payload = contract()
    payload["source"]["environment"] = ["Docker, Redis"]
    payload["review_requirements"] = [{"id": "team", "priority": "preferred", "category": "soft_skill", "text": "Teamwork"}]
    payload["uncertain_fields"] = [{"path": "job_profile.target_level", "reason_code": "UNKNOWN_LEVEL", "note": "Clarify seniority.", "severity": "info"}]
    before = deepcopy(payload)
    display = ui.jd_for_display(payload)["normalized"]
    rendered = ui.templates.get_template("macros/jd_display.html").module.render_jd_requirements(display)
    assert "Môi trường công nghệ" in rendered and "Docker, Redis" in rendered
    assert "Teamwork" in rendered and "Clarify seniority." in rendered and 'data-severity="info"' in rendered
    assert payload == before


def test_v2_status_explains_scope_and_expands_blocking_diagnostics():
    payload = contract(True)
    rendered = ui.templates.get_template("macros/jd_display.html").module.render_jd_requirements(ui.jd_for_display(payload)["normalized"])
    assert 'data-jd-schema="2"' in rendered
    assert "Cần sửa dữ liệu JD" in rendered and "không tính điểm" in rendered
    assert 'class="jd-diagnostics-panel" open' in rendered
    assert 'data-severity="blocking"' in rendered and "Lỗi chặn" in rendered


def test_legacy_display_has_no_v2_status_or_incorrect_version(comparison_client):  # noqa: F811
    client, _, _ = comparison_client
    page = client.get("/candidates/shared-view")
    assert "JD Schema v1" in page.text
    assert 'data-jd-schema="2"' not in page.text


def test_ready_v2_diagnostics_are_collapsed_and_source_is_escaped():
    payload = contract()
    payload["source"]["environment"] = ["<script>alert('test')</script>"]
    payload["uncertain_fields"] = [{"path": "source", "reason_code": "SOURCE_NOTE", "note": "<b>Note</b>", "severity": "info"}]
    rendered = ui.templates.get_template("macros/jd_display.html").module.render_jd_requirements(ui.jd_for_display(payload)["normalized"])
    assert "Sẵn sàng đối chiếu" not in rendered
    assert 'class="jd-contract-status' not in rendered
    assert 'class="jd-diagnostics-panel">' in rendered
    assert "<script>" not in rendered and "&lt;script&gt;" in rendered
    assert "<b>Note</b>" not in rendered


def test_incomplete_source_warning_explains_missing_content_without_blocking():
    payload = contract()
    payload["uncertain_fields"] = [{"path": "requirements", "reason_code": "INCOMPLETE_SOURCE",
        "note": "The source contains an unresolved extraction condition.", "severity": "warning"}]
    rendered = ui.templates.get_template("macros/jd_display.html").module.render_jd_requirements(ui.jd_for_display(payload)["normalized"])
    assert 'data-i18n="jd_note_incomplete_source"' in rendered
    assert "Nguồn JD chưa đầy đủ" in rendered
    assert "The source contains an unresolved extraction condition." not in rendered
    assert 'class="jd-contract-status is-blocked"' not in rendered
