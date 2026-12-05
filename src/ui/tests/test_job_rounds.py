"""Recruitment rounds use synthetic records; no extraction or outbound calls."""
import json

import pytest

from test_shared_comparison import comparison_client  # noqa: F401


def round_form(client, job_id, **overrides):
    page = client.get(f"/jobs/{job_id}/new-round")
    assert page.status_code == 200
    payload = {"source_version": str(page.context["source"]["version"]),
               "round_number": str(page.context["round_number"]), "status": "draft",
               "weight_skills": "70", "weight_certifications": "30"}
    return {**payload, **overrides}


def test_round_form_does_not_change_source_until_creation(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    source = dict(conn.execute("select * from jobs limit 1").fetchone())
    page = client.get(f"/jobs/{source['id']}/new-round")
    assert page.status_code == 200 and page.context["round_number"] == 2
    assert "Tỷ trọng áp dụng cho JD" in page.text and "Cài đặt nhận CV" in page.text
    assert dict(conn.execute("select * from jobs where id=?", (source["id"],)).fetchone()) == source
    assert conn.execute("select count(*) from recruitment_round_groups").fetchone()[0] == 0


def test_round_copy_preserves_source_snapshots_and_has_own_weights_and_intake(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    source = dict(conn.execute("select * from jobs limit 1").fetchone())
    old_snapshot = dict(conn.execute("select * from jd_versions limit 1").fetchone())
    old_score = conn.execute("select score_json from submissions limit 1").fetchone()[0]
    response = client.post(f"/jobs/{source['id']}/new-round", data=round_form(client, source["id"],
        open_at="2099-01-01T09:00", close_at="2099-02-01T17:00", max_submissions="20"), follow_redirects=False)
    assert response.status_code == 303
    new = conn.execute("select * from jobs where id=?", (response.headers["location"].rsplit("/", 1)[-1],)).fetchone()
    original = conn.execute("select * from jobs where id=?", (source["id"],)).fetchone()
    assert original["title"] == source["title"] + " - Đợt 1"
    assert original["jd_input"] == source["jd_input"] and original["scoring_weights"] == source["scoring_weights"]
    assert new["title"] == source["title"] + " - Đợt 2" and new["round_number"] == 2
    assert new["description"] == source["description"] and new["max_submissions"] == 20
    assert new["open_at"].startswith("2099-01-01") and new["close_at"].startswith("2099-02-01")
    copied, previous = json.loads(new["jd_input"]), json.loads(source["jd_input"])
    assert copied["normalized"]["requirements"] == previous["normalized"]["requirements"]
    assert copied["raw_text"] == previous["raw_text"]
    assert copied["normalized"]["weights"]["skills"] == 0.7
    assert copied["normalized"]["weights"]["certifications"] == 0.3
    assert conn.execute("select count(*) from submissions where job_id=?", (new["id"],)).fetchone()[0] == 0
    assert conn.execute("select score_json from submissions limit 1").fetchone()[0] == old_score
    assert dict(conn.execute("select * from jd_versions where id=?", (old_snapshot["id"],)).fetchone()) == old_snapshot
    assert conn.execute("select count(*) from jd_versions where job_id=? and version=1", (new["id"],)).fetchone()[0] == 1


def test_round_numbers_continue_from_any_round_even_after_a_round_is_deleted(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select id from jobs limit 1").fetchone()[0]
    second = client.post(f"/jobs/{job_id}/new-round", data=round_form(client, job_id), follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    third = client.post(f"/jobs/{second}/new-round", data=round_form(client, second), follow_redirects=False).headers["location"].rsplit("/", 1)[-1]
    conn.execute("delete from jobs where id=?", (third,))
    conn.commit()
    fourth = client.post(f"/jobs/{second}/new-round", data=round_form(client, second), follow_redirects=False)
    assert fourth.status_code == 303
    created = conn.execute("select title,round_number from jobs where id=?", (fourth.headers["location"].rsplit("/", 1)[-1],)).fetchone()
    assert created["round_number"] == 4 and created["title"] == "Synthetic Tester - Đợt 4"


@pytest.mark.parametrize("changes", [{"weight_skills": "20"}, {"max_submissions": "0"},
    {"open_at": "2099-03-01T00:00", "close_at": "2099-02-01T00:00"}, {"status": "open"}])
def test_invalid_round_config_does_not_create_or_rename_jobs(comparison_client, changes):  # noqa: F811
    client, conn, _ = comparison_client
    source = dict(conn.execute("select * from jobs limit 1").fetchone())
    result = client.post(f"/jobs/{source['id']}/new-round", data=round_form(client, source["id"], **changes))
    assert result.status_code == 400
    assert conn.execute("select count(*) from jobs").fetchone()[0] == 1
    assert conn.execute("select title from jobs limit 1").fetchone()[0] == source["title"]


def test_stale_round_form_and_non_owner_are_rejected(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select id from jobs limit 1").fetchone()[0]
    payload = round_form(client, job_id)
    assert client.post(f"/jobs/{job_id}/new-round", data=payload, follow_redirects=False).status_code == 303
    assert client.post(f"/jobs/{job_id}/new-round", data=payload).status_code == 409
    assert conn.execute("select count(*) from jobs").fetchone()[0] == 2
    conn.execute("update jobs set recruiter_id='another-owner' where id=?", (job_id,))
    conn.commit()
    assert client.get(f"/jobs/{job_id}/new-round").status_code == 404
    assert client.post(f"/jobs/{job_id}/new-round", data=payload).status_code == 404


def test_confirmed_round_can_open_on_its_own_schedule(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    source = conn.execute("select * from jobs limit 1").fetchone()
    jd = json.loads(source["jd_input"])
    jd["confirmed"] = True
    conn.execute("update jobs set jd_confirmed=1,jd_input=? where id=?", (json.dumps(jd), source["id"]))
    conn.commit()
    response = client.post(f"/jobs/{source['id']}/new-round", data=round_form(client, source["id"],
        status="open", open_at="2099-01-01T09:00", close_at="2099-02-01T17:00", max_submissions="3"), follow_redirects=False)
    assert response.status_code == 303
    created = conn.execute("select * from jobs where id=?", (response.headers["location"].rsplit("/", 1)[-1],)).fetchone()
    assert created["status"] == "open" and created["jd_confirmed"] == 1
    assert created["last_opened_at"] == created["open_at"]
    assert client.get(f"/apply/{created['id']}").status_code == 200
