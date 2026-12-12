"""Stage restart routing and prerequisites; synthetic artifacts only."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from src.ui import pipeline_worker
from test_shared_comparison import comparison_client  # noqa: F401


@pytest.fixture
def restart_client(comparison_client, monkeypatch, tmp_path):  # noqa: F811
    client, conn, artifact = comparison_client
    raw = tmp_path / "synthetic-raw.pdf"
    raw.write_bytes(b"synthetic test artifact")
    conn.execute("update submissions set gemini_consent=1,path=?,retry_count=2", (str(raw),))
    conn.commit()
    calls = []
    monkeypatch.setattr(pipeline_worker, "enqueue_submission", lambda sid, **kwargs: calls.append((sid, kwargs)))
    return client, conn, artifact, raw, calls


@pytest.mark.parametrize("stage", ["ANONYMIZING", "EXTRACTING", "SCORING"])
def test_restart_enqueues_selected_stage_and_prevents_duplicate(restart_client, stage):
    client, conn, _, _, calls = restart_client
    original = conn.execute("select extracted_json,jd_version_id from submissions").fetchone()
    response = client.post("/candidates/shared-view/reprocess", data={"start_at": stage}, follow_redirects=False)
    assert response.status_code == 303
    row = conn.execute("select * from submissions").fetchone()
    assert row["status"] == stage and row["retry_count"] == 0
    assert row["score"] is None and row["score_json"] is None
    assert row["extracted_json"] == original["extracted_json"]
    assert row["jd_version_id"] == original["jd_version_id"]
    assert calls[0][1]["start_at"] == stage
    assert calls[0][1]["force_extract"] == (stage != "SCORING")
    assert conn.execute("select 1 from audit_events where action='submission_reprocess' and result=?", (stage,)).fetchone()
    assert client.post("/candidates/shared-view/reprocess", data={"start_at": stage}).status_code == 409
    assert len(calls) == 1


def test_step_buttons_replace_header_action_and_disable_missing_inputs(restart_client):
    client, _, artifact, raw, _ = restart_client
    raw.unlink()
    artifact.unlink()
    html = client.get("/candidates/shared-view").text
    assert 'data-i18n="cand_btn_reprocess"' not in html
    forms = re.findall(r'<form class="pipeline-step-restart".*?</form>', html, re.S)
    assert [re.search(r'name="start_at" value="(\w+)"', form)[1] for form in forms] == ["ANONYMIZING", "EXTRACTING", "SCORING"]
    assert [" disabled" in form for form in forms] == [True, True, False]
    assert all('aria-label="' in form and 'title="' in form for form in forms)
    assert '<span class="pipeline-step-badge">1</span>' in html
    assert '<span class="pipeline-step-badge">5</span>' in html
    assert 'data-i18n="cand_pipeline_restart_hint"' in html
    assert html.count('class="pipeline-step-tooltip"') == 5
    assert html.count('class="pipeline-step-action-tag"') == 1
    assert '<dialog id="submission-restart-dialog"' in html
    assert 'aria-describedby="restart-confirm-message"' in html
    assert '/static/submission_restart.js?v=' in html


@pytest.mark.parametrize("stage,missing", [("ANONYMIZING", "raw"), ("EXTRACTING", "anonymous"), ("SCORING", "extracted")])
def test_missing_input_rejected_without_mutating_score(restart_client, stage, missing):
    client, conn, artifact, raw, calls = restart_client
    if missing == "raw":
        raw.unlink()
    elif missing == "anonymous":
        artifact.unlink()
    else:
        conn.execute("update submissions set extracted_json='{}'")
        conn.commit()
    before = dict(conn.execute("select * from submissions").fetchone())
    assert client.post("/candidates/shared-view/reprocess", data={"start_at": stage}).status_code == 409
    assert dict(conn.execute("select * from submissions").fetchone()) == before
    assert not calls


def test_scoring_needs_no_raw_cv_anonymized_file_or_gemini_consent(restart_client):
    client, conn, artifact, raw, calls = restart_client
    artifact.unlink()
    raw.unlink()
    conn.execute("update submissions set gemini_consent=0")
    conn.commit()
    for stage in ("ANONYMIZING", "EXTRACTING"):
        assert client.post("/candidates/shared-view/reprocess", data={"start_at": stage}).status_code == 409
    assert client.post("/candidates/shared-view/reprocess", data={"start_at": "SCORING"}, follow_redirects=False).status_code == 303
    assert len(calls) == 1


def test_restart_validates_stage_and_owner(restart_client):
    client, conn, _, _, calls = restart_client
    assert client.post("/candidates/shared-view/reprocess", data={"start_at": "DONE"}).status_code == 400
    conn.execute("update jobs set recruiter_id='another-recruiter'")
    conn.commit()
    assert client.post("/candidates/shared-view/reprocess", data={"start_at": "ANONYMIZING"}).status_code == 404
    assert not calls


def test_busy_page_disables_all_restart_buttons(restart_client):
    client, conn, _, _, _ = restart_client
    conn.execute("update submissions set status='EXTRACTING'")
    conn.commit()
    html = client.get("/candidates/shared-view").text
    forms = re.findall(r'<form class="pipeline-step-restart".*?</form>', html, re.S)
    assert len(forms) == 3 and all(" disabled" in form for form in forms)


def test_job_list_step_pills_restart_directly_and_replace_separate_error_buttons(restart_client):
    client, conn, _, _, calls = restart_client
    job_id = conn.execute("select job_id from submissions where id='shared-view'").fetchone()[0]
    conn.execute("update submissions set status='EXTRACT_FAILED' where id='shared-view'")
    conn.commit()

    html = client.get(f"/jobs/{job_id}").text
    assert 'data-i18n="job_retry_step"' not in html
    assert 'data-i18n="job_reprocess"' not in html
    assert 'review-candidate-button' not in html
    assert 'data-href="/candidates/shared-view"' in html
    assert 'class="candidate-name-link" href="/candidates/shared-view"' in html
    assert 'class="candidate-open-hint" data-i18n="job_candidate_card_hover_hint"' in html
    assert 'Bấm vào đây để xem chi tiết ứng viên' in html
    forms = re.findall(r'<form class="pipeline-step-restart candidate-stage-form".*?</form>', html, re.S)
    assert [re.search(r'name="start_at" value="(\w+)"', form)[1] for form in forms] == ["ANONYMIZING", "EXTRACTING", "SCORING"]
    assert all('name="return_to" value="job"' in form for form in forms)
    assert '<dialog id="submission-restart-dialog"' in html
    assert '/static/submission_restart.js?v=' in html

    res = client.post(
        "/candidates/shared-view/reprocess",
        data={"start_at": "EXTRACTING", "return_to": "job"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert res.headers["location"] == f"/jobs/{job_id}#candidate-list"
    assert len(calls) == 1 and calls[0][1]["start_at"] == "EXTRACTING"


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for restart confirmation JavaScript")
def test_confirmation_cancel_cost_notice_and_single_submit():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
function element() {
  const handlers = {};
  return { disabled:false, hidden:true, textContent:'',
    addEventListener(name, handler) { handlers[name] = handler; },
    emit(name, event = {}) { handlers[name]?.(event); }
  };
}
const dialog = element();
const message = element(), confirm = element(), cancel = element(), title = element();
const fields = {'[data-restart-message]':message,'[data-restart-confirm]':confirm,
  '[data-restart-cancel]':cancel,'[data-restart-title]':title};
dialog.querySelector = selector => fields[selector];
let opened = 0, sent = 0, sentStage = '', reloaded = 0;
dialog.showModal = () => { opened++; };
dialog.close = () => dialog.emit('close');
const status = element();
const forms = ['ANONYMIZING','EXTRACTING','SCORING'].map(stage => {
  const form = element(), button = element();
  form.stage = stage;
  form.querySelector = selector => selector === '[name="start_at"]' ? {value:stage} : button;
  return form;
});
const window = element();
window.location = {reload() { reloaded++; }};
const context = {document:{
  querySelectorAll: () => forms,
  getElementById: () => dialog,
  querySelector: () => status
}, window, getCurrentLang: () => 'vi', HTMLFormElement:{prototype:{submit() {
  assert(forms.every(form => form.querySelector('button').disabled));
  sent++; sentStage = this.stage;
}}}};
vm.runInNewContext(fs.readFileSync(process.argv[1], 'utf8'), context);
function submit(index) {
  let prevented = false;
  forms[index].emit('submit', {preventDefault() { prevented = true; }});
  assert(prevented);
}
submit(0);
assert(message.textContent.includes('khử nhận dạng') && message.textContent.includes('chi phí API'));
submit(1); // Repeated clicks cannot open a second confirmation.
assert.equal(opened, 1);
assert.equal(sent, 0);
cancel.emit('click');
assert(forms.every(form => !form.querySelector('button').disabled));
submit(1);
assert(message.textContent.includes('trích xuất') && message.textContent.includes('chi phí API'));
dialog.emit('cancel'); // Escape never starts a job.
assert.equal(sent, 0);
submit(2);
assert(message.textContent.includes('không gọi Gemini'));
assert(message.textContent.includes('thay thế điểm hiện tại'));
confirm.emit('click');
confirm.emit('click');
submit(0);
assert.equal(sent, 1);
assert.equal(sentStage, 'SCORING');
assert.equal(status.hidden, false);
assert.equal(confirm.disabled, true);
window.emit('pageshow', {persisted:true});
assert.equal(reloaded, 1);
console.log('PASS: cancel/Escape, cost notices, one dialog, one POST and immediate locking');
"""
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(Path(__file__).parents[1] / "static" / "submission_restart.js")],
        text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
