"""Recruitment badge boundaries and durable per-round publication dates."""
from datetime import datetime, timedelta, timezone
import json
import re

import pytest

from src.ui import app as ui
from src.ui.job_publication import first_publication_at, publication_badges
from test_shared_comparison import comparison_client  # noqa: F401
from test_job_rounds import round_form

NOW = datetime(2026, 12, 8, 2, tzinfo=timezone.utc)


def test_public_and_recruiter_cards_share_normalized_jd_chips(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job = conn.execute("select * from jobs limit 1").fetchone()
    jd = json.loads(job["jd_input"])
    jd["fields"] = {}
    jd["normalized"]["job_profile"]["target_level"] = "Senior"
    conn.execute("update jobs set status='open',jd_confirmed=1,jd_input=?,description='Synthetic long summary'", (json.dumps(jd),))
    conn.commit()
    recruiter = client.get('/jobs')
    public = client.get('/jobs/open')
    assert public.status_code == recruiter.status_code == 200
    expected = recruiter.context['jobs'][0]['chips']
    assert expected and expected[0] == 'Senior'
    assert public.context['jobs'][0]['chips'] == expected
    assert re.findall(r'<span class="job-chip">(.*?)</span>', public.text) == re.findall(r'<span class="job-chip">(.*?)</span>', recruiter.text)
    assert 'class="job-card-desc"' not in public.text
    assert f'data-chips="{" ".join(expected).lower()}"' in public.text
    assert f'href="/apply/{job["id"]}"' in public.text
    assert 'job_tag_continuous' in public.text


@pytest.mark.parametrize("age,expected", [(-1, False), (0, True), (6.999, True), (7, False), (8, False)])
def test_new_badge_uses_first_seven_days(age, expected):
    assert publication_badges((NOW - timedelta(days=age)).isoformat(), None, now=NOW)["is_new"] == expected


@pytest.mark.parametrize("remaining,expected", [(-1, False), (0, False), (0.001, True), (7, True), (7.001, False)])
def test_expiring_badge_requires_positive_time_up_to_seven_days(remaining, expected):
    assert publication_badges(None, (NOW + timedelta(days=remaining)).isoformat(), now=NOW)["is_expiring"] == expected


@pytest.mark.parametrize("value", [None, "", "invalid"])
def test_missing_or_invalid_dates_do_not_create_badges(value):
    assert publication_badges(value, value, now=NOW) == {"is_new": False, "is_expiring": False}


def test_expiring_badge_takes_priority_and_offsets_are_respected():
    assert publication_badges("2026-12-08T09:00:00+07:00", "2026-12-09T09:00:00+07:00", now=NOW) == {"is_new": False, "is_expiring": True}


def test_public_card_and_filter_flags_show_only_expiring_when_also_recent(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    now = datetime.now(timezone.utc)
    conn.execute("update jobs set status='open',jd_confirmed=1,first_published_at=?,close_at=?",
                 (now.isoformat(), (now + timedelta(days=2)).isoformat()))
    conn.commit()
    page = client.get('/jobs/open')
    assert len(page.context['jobs']) == 1
    assert page.context['jobs'][0]['is_expiring'] and not page.context['jobs'][0]['is_new']
    assert 'data-i18n="badge_expiring"' in page.text
    assert 'data-i18n="badge_new"' not in page.text
    assert 'data-new="false"' in page.text and 'data-expiring="true"' in page.text


def test_schedule_may_change_until_publication_but_not_after():
    future = (NOW + timedelta(days=2)).isoformat()
    later = (NOW + timedelta(days=3)).isoformat()
    assert first_publication_at(future, later, "open", now=NOW) == later
    assert first_publication_at(future, None, "closed", now=NOW) is None
    past = (NOW - timedelta(days=10)).isoformat()
    assert first_publication_at(past, later, "open", now=NOW) == past
    assert first_publication_at(past, None, "closed", now=NOW) == past


def test_reopen_does_not_refresh_publication_or_new_badge(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select id from jobs limit 1").fetchone()[0]
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    conn.execute("update jobs set status='closed',jd_confirmed=1,first_published_at=?,open_at=?,last_opened_at=?", (old, old, old))
    conn.commit()
    assert client.post(f"/jobs/{job_id}/status", data={"status": "open"}, follow_redirects=False).status_code == 303
    row = conn.execute("select * from jobs where id=?", (job_id,)).fetchone()
    assert row["first_published_at"] == old and row["last_opened_at"] != old
    public = client.get("/jobs/open").context["jobs"]
    assert len(public) == 1 and not public[0]["is_new"]
    assert ui.display_date(old) in client.get("/jobs/open").text


def test_new_round_gets_its_own_publication_clock(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select id from jobs limit 1").fetchone()[0]
    old = (datetime.now(timezone.utc) - timedelta(days=20)).isoformat()
    conn.execute("update jobs set status='open',jd_confirmed=1,first_published_at=?,open_at=?", (old, old))
    conn.commit()
    response = client.post(f"/jobs/{job_id}/new-round", data=round_form(client, job_id, status="open"), follow_redirects=False)
    assert response.status_code == 303
    new_id = response.headers["location"].rsplit("/", 1)[-1]
    jobs = {job["id"]: job for job in client.get("/jobs/open").context["jobs"]}
    assert not jobs[job_id]["is_new"] and jobs[new_id]["is_new"]
    assert jobs[new_id]["first_published_at"] != old


def test_migration_preserves_known_legacy_open_date(comparison_client):  # noqa: F811
    _, conn, _ = comparison_client
    old = "2020-01-01T00:00:00+00:00"
    conn.execute("update jobs set status='closed',open_at=?", (old,))
    conn.execute("alter table jobs drop column first_published_at")
    conn.commit()
    migrated = ui.db()
    assert migrated.execute("select first_published_at from jobs").fetchone()[0] == old
    assert ui.db().execute("select first_published_at from jobs").fetchone()[0] == old


def test_edit_can_reschedule_an_unpublished_round(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select id from jobs limit 1").fetchone()[0]
    planned = "2099-01-01T09:00:00+00:00"
    conn.execute("update jobs set status='open',jd_confirmed=1,open_at=?,last_opened_at=?,first_published_at=?", (planned, planned, planned))
    conn.commit()
    response = client.post(f"/jobs/{job_id}/edit", data={"title": "Scheduled synthetic role", "role": "Tester", "skills": "SQL", "open_at": "2099-02-01T09:00", "confirm_jd": "on"}, follow_redirects=False)
    assert response.status_code == 303
    row = conn.execute("select * from jobs where id=?", (job_id,)).fetchone()
    assert datetime.fromisoformat(row["first_published_at"]) == datetime.fromisoformat(row["open_at"])
    assert row["first_published_at"] != planned
    assert not client.get("/jobs/open").context["jobs"]
