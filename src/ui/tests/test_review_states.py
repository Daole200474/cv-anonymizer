"""Exclusive recruiter review states, using synthetic local records only."""
import pytest
import re
import shutil
import subprocess
from pathlib import Path

from src.ui import app as ui
from test_shared_comparison import comparison_client  # noqa: F401


def test_processing_option_counts_follow_review_group(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select job_id from submissions limit 1").fetchone()[0]
    for sid, status, review in [('synthetic-error', 'EXTRACT_FAILED', 'unreviewed'), ('synthetic-contact', 'DONE', 'contact')]:
        conn.execute("insert into submissions(id,job_id,filename,path,status,review_state,score) values (?,?,?,'unused',?,?,50)",
                     (sid, job_id, 'synthetic.pdf', status, review))
    conn.commit()
    for review, expected in [('unreviewed', {'all': 2, 'scored': 1, 'errors': 1}), ('contact', {'all': 1, 'scored': 1, 'errors': 0})]:
        html = client.get(f"/jobs/{job_id}?review={review}").text
        actual = dict(re.findall(r'data-processing-count="(\w+)">(\d+)</span>', html))
        assert actual == {key: str(value) for key, value in expected.items()}


@pytest.mark.skipif(not shutil.which('node'), reason='Node required for processing count JavaScript')
def test_processing_counts_update_before_pagination_and_processing_filter():
    script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync(process.argv[1], 'utf8');
const start = source.indexOf('function renderCandidatePagination() {');
const end = source.indexOf('const totalItems = filtered.length;', start);
const scoreStart = source.indexOf('function candidateScore(row) {');
const scoreEnd = source.indexOf('function syncCandidateFilterCounts()', scoreStart);
const badge = Object.fromEntries(['all','scored','errors'].map(key => [key, {dataset:{processingCount:key}}]));
const row = (status, score, review, date) => ({dataset:{status,score,reviewState:review,date}});
const rows = [row('DONE','75','unreviewed',10),row('EXTRACT_FAILED','','unreviewed',10),
 row('EXTRACTING','','unreviewed',10),row('DONE','','unreviewed',10),
 row('DONE','60','contact',10),row('SCORING_FAILED','','unreviewed',1)];
const context = {
 document:{querySelectorAll:selector => selector === '.candidate-item' ? rows : Object.values(badge),
  getElementById:id => id === 'candidate-processing-filter' ? {value:'scored'} : null},
 CANDIDATE_ERROR_STATES:new Set(['ANONYMIZATION_FAILED','EXTRACT_FAILED','SCORING_FAILED','REVIEW_REQUIRED']),
 currentCandFilter:'unreviewed',currentCandPeriod:'all',
 candidatePeriodStart:period => period === 'all' ? null : {getTime:() => 5},
 candidateTimestamp:item => item.dataset.date, compareCandidateRows:() => 0
};
vm.createContext(context);
vm.runInContext(source.slice(scoreStart, scoreEnd) + source.slice(start, end) + 'return filtered.length;}', context);
const check = expected => assert.deepEqual(Object.fromEntries(Object.entries(badge).map(([key,b]) => [key,b.textContent])), expected);
assert.equal(vm.runInContext('renderCandidatePagination()', context), 1);
check({all:5,scored:1,errors:2});
context.currentCandPeriod = 'recent';
vm.runInContext('renderCandidatePagination()', context);
check({all:4,scored:1,errors:1});
context.currentCandFilter = 'contact';
vm.runInContext('renderCandidatePagination()', context);
check({all:1,scored:1,errors:0});
rows[4].dataset.status = 'EXTRACT_FAILED'; rows[4].dataset.score = '';
vm.runInContext('renderCandidatePagination()', context);
check({all:1,scored:0,errors:1});
"""
    result = subprocess.run([shutil.which('node'), '-e', script, str(Path(__file__).parents[1] / 'templates' / 'job.html')],
                            text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


def test_review_states_move_between_groups_without_changing_processing_or_score(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    original = dict(conn.execute("select * from submissions where id='shared-view'").fetchone())
    job_id = original["job_id"]
    assert original["review_state"] == "unreviewed"
    for state in ("accepted", "contact", "not_suitable", "unreviewed"):
        response = client.post("/candidates/shared-view/review-state", data={"review_state": state}, follow_redirects=False)
        assert response.status_code == 303
        row = conn.execute("select * from submissions where id='shared-view'").fetchone()
        assert row["review_state"] == state
        for field in ("status", "score", "score_json", "jd_version_id", "contact_revealed", "contact_json"):
            assert row[field] == original[field]
        page = client.get(f"/jobs/{job_id}")
        assert f'data-review-state="{state}"' in page.text
        assert page.context["review_counts"][state] == 1
        assert sum(page.context["review_counts"].values()) == 1
        assert client.get(f"/recruiter/jobs/{job_id}/applications").json()["applications"][0]["review_state"] == state
    assert conn.execute("select count(*) from audit_events where action='candidate_review_state' and object_id='shared-view'").fetchone()[0] == 4


def test_review_form_replaces_mark_and_preserves_selected_tab(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select job_id from submissions limit 1").fetchone()[0]
    page = client.get(f"/jobs/{job_id}")
    assert 'data-filter="unreviewed"' in page.text
    assert 'data-filter="marked"' not in page.text and '/shared-view/mark' not in page.text
    assert "candidate-processing-filter" in page.text
    response = client.post("/candidates/shared-view/review-state", data={"review_state": "contact", "return_filter": "accepted"}, follow_redirects=False)
    assert f"/jobs/{job_id}?review=accepted#candidate-list" == response.headers["location"]
    detail = client.get("/candidates/shared-view")
    assert '<option value="contact"' in detail.text and ' selected>Liên hệ</option>' in detail.text


@pytest.mark.parametrize("state", ["marked", "DONE", "", "invalid"])
def test_invalid_review_state_is_rejected(comparison_client, state):  # noqa: F811
    client, conn, _ = comparison_client
    assert client.post("/candidates/shared-view/review-state", data={"review_state": state}).status_code in {400, 422}
    assert conn.execute("select review_state from submissions limit 1").fetchone()[0] == "unreviewed"


def test_review_state_requires_owner_and_authentication(comparison_client):  # noqa: F811
    client, conn, _ = comparison_client
    job_id = conn.execute("select job_id from submissions limit 1").fetchone()[0]
    conn.execute("update jobs set recruiter_id='another-owner' where id=?", (job_id,))
    conn.commit()
    assert client.post("/candidates/shared-view/review-state", data={"review_state": "accepted"}).status_code == 404
    client.get("/logout")
    response = client.post("/candidates/shared-view/review-state", data={"review_state": "accepted"}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/recruiter/login"
    assert conn.execute("select review_state from submissions limit 1").fetchone()[0] == "unreviewed"


def test_legacy_marked_rows_default_to_unreviewed_on_schema_upgrade(comparison_client):  # noqa: F811
    _, conn, _ = comparison_client
    # Simulate an older synthetic schema; no private runtime database is opened.
    conn.execute("update submissions set shortlisted=1")
    conn.execute("alter table submissions drop column review_state")
    conn.commit()
    migrated = ui.db()
    row = migrated.execute("select review_state,shortlisted from submissions limit 1").fetchone()
    assert row["review_state"] == "unreviewed" and row["shortlisted"] == 1
    migrated.close()
