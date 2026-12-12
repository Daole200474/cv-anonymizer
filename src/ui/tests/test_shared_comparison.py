"""Shared comparison rendering and candidate authorization, synthetic records only."""
from datetime import datetime, timedelta, timezone
import json

import pytest
from fastapi.testclient import TestClient

from src.ui import app as ui
from conftest import synthetic_normalize_jd_text
from test_comparison_evidence import profile


@pytest.fixture
def comparison_client(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "ui.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    monkeypatch.setattr(ui, "RUNTIME", tmp_path)
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.delenv("PGHOST", raising=False)
    monkeypatch.setattr(ui, "normalize_jd_text", synthetic_normalize_jd_text)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={
        "title": "Synthetic Tester",
        "jd_text": "Title: Synthetic Tester\nRole: Manual Tester\nSkills: SQL Querying\nCertifications: ISTQB Foundation",
    }, follow_redirects=False)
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


@pytest.mark.parametrize(
    ("group", "safe_labels"),
    [
        ("awards", ["Có giải thưởng", "Có giải thưởng trong cuộc thi lập trình", "Có học bổng"]),
        ("publications", ["Có công bố khoa học", "Có công bố khoa học về mô hình học máy", "Có bản thảo đang xét duyệt", "Có nghiên cứu khoa học"]),
    ],
)
def test_supplementary_cv_content_is_visible_to_both_audiences(comparison_client, group, safe_labels):
    client, conn, _ = comparison_client
    payload = {
        group: [
            {"name": safe_labels[0], "year": 2024, "score": 99, "evidence_ids": ["ev-safe"]},
            {"name": safe_labels[0], "year": 2023, "score": 88, "evidence_ids": ["ev-safe"]},
            *({"name": lbl, "year": 2025, "score": 0} for lbl in safe_labels[1:]),
            {"name": "Synthetic <script>Leaked Title</script>", "year": 2022, "score": 10, "evidence_ids": ["ev-raw"]},
        ],
        "evidence": [
            {"id": "ev-safe", "page": 1, "text": safe_labels[0], "bbox": None},
            {"id": "ev-raw", "page": 1, "text": "Synthetic <script>Leaked Title</script>", "bbox": None},
        ],
    }
    conn.execute("update submissions set extracted_json=?,score_json='{}' where id='shared-view'",
                 (json.dumps(payload, ensure_ascii=False),))
    conn.commit()
    recruiter = client.get("/candidates/shared-view")
    downloaded_json = client.get("/candidates/shared-view/extracted-json")
    api_detail = client.get("/recruiter/applications/shared-view")
    client.get("/logout")
    candidate = client.get("/applications/shared-view/comparison?token=own-token")
    other = "publications" if group == "awards" else "awards"
    for page in (recruiter, candidate):
        assert page.status_code == 200
        section = page.text.split(f'data-cv-section="{group}"', 1)[1].split('</div>\n            \n          </div>', 1)[0]
        section = section.split('id="extracted-json-details"', 1)[0]
        assert 'data-evidence-path="' + group + '[0]"' in section
        for lbl in safe_labels:
            assert lbl in section
        assert "Leaked Title" not in page.text
        assert "2024" not in section and "2023" not in section and "2025" not in section
        assert "99" not in section and "88" not in section
        assert 'data-i18n="jd_not_scored"' in section
        assert 'is-jd-matched' not in section
        assert f'data-cv-section="{other}"' not in page.text
    assert downloaded_json.status_code == 200
    assert "Leaked Title" not in downloaded_json.text
    dl_data = downloaded_json.json()
    assert [item["name"] for item in dl_data[group]] == safe_labels
    assert all(item["year"] is None and item["score"] is None for item in dl_data[group])
    assert api_detail.status_code == 200
    assert "Leaked Title" not in api_detail.text
    assert [item["name"] for item in api_detail.json()["extracted_evidence"][group]] == safe_labels


def test_empty_supplementary_cv_sections_are_hidden(comparison_client):
    client, conn, _ = comparison_client
    payload = profile() | {"awards": [], "publications": None}
    conn.execute("update submissions set extracted_json=? where id='shared-view'", (json.dumps(payload),))
    conn.commit()
    page = client.get("/candidates/shared-view")
    assert page.status_code == 200
    assert 'data-cv-section="awards"' not in page.text
    assert 'data-cv-section="publications"' not in page.text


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


def test_experience_summary_omits_detailed_jd_comparison(comparison_client):
    client, conn, _ = comparison_client
    row = conn.execute("select * from jd_versions limit 1").fetchone()
    jd = json.loads(row["normalized_json"])
    jd["requirements"].append({"id": "scoped-years", "criterion": "experience", "priority": "required",
        "name": "API Testing Experience", "minimum_years": 6, "experience_scope": "evidence_scoped", "domain": "API, UI and Mobile"})
    conn.execute("update jd_versions set normalized_json=? where id=?", (json.dumps(jd), row["id"]))
    conn.execute("update submissions set jd_version_id=?", (row["id"],))
    score = json.loads(conn.execute("select score_json from submissions where id='shared-view'").fetchone()[0])
    score["criteria"]["experience"] = {"score": 0}
    score["requirement_results"].append({"id": "scoped-years", "criterion": "experience", "status": "not_matched",
        "experience_comparison": {"scope": "evidence_scoped", "domain": "API, UI and Mobile", "minimum_years": 6,
            "observed_years": 2.5, "source_paths": ["work_experience[0]"]}})
    conn.execute("update submissions set score_json=? where id='shared-view'", (json.dumps(score),))
    conn.commit()
    for url in ("/candidates/shared-view", "/applications/shared-view/comparison?token=own-token"):
        page = client.get(url)
        assert page.status_code == 200
        assert "Tổng kinh nghiệm ước tính" in page.text
        assert "API, UI and Mobile" in page.text
        assert 'data-i18n="experience_total_scope"' not in page.text
        assert 'class="experience-comparison-details"' not in page.text
        assert 'data-experience-requirement="scoped-years"' not in page.text
        assert 'data-evidence-path="work_experience[0]"' in page.text


def test_old_scoped_score_never_infers_a_duration_from_total_years():
    from src.ui.comparison import experience_comparisons
    rows = experience_comparisons({"requirement_results": [{"id": "scope", "criterion": "experience", "status": "matched",
        "evidence": [{"value": 7, "path": "candidate_profile.total_years_experience"}]}]},
        {"requirements": [{"id": "scope", "criterion": "experience", "experience_scope": "evidence_scoped", "domain": "Python", "minimum_years": 2}]}, [])
    assert rows[0]["observed_years"] is None
    assert rows[0]["recorded"] is False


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


def test_anonymized_pdf_toolbar_and_download_disposition_in_both_views(comparison_client):
    client, _, artifact = comparison_client

    recruiter_page = client.get("/candidates/shared-view")
    assert recruiter_page.status_code == 200
    assert 'href="/candidates/shared-view/anonymized"' in recruiter_page.text
    assert 'href="/candidates/shared-view/anonymized?download=1"' in recruiter_page.text
    assert 'target="_blank"' in recruiter_page.text
    assert 'data-i18n="cand_btn_open_anon_pdf"' in recruiter_page.text
    assert 'data-i18n="cand_btn_download_anon_pdf"' in recruiter_page.text

    rec_inline = client.get("/candidates/shared-view/anonymized")
    assert rec_inline.status_code == 200 and rec_inline.content == artifact.read_bytes()
    assert rec_inline.headers["content-disposition"].startswith("inline;")

    rec_download = client.get("/candidates/shared-view/anonymized?download=1")
    assert rec_download.status_code == 200 and rec_download.content == artifact.read_bytes()
    assert rec_download.headers["content-disposition"].startswith("attachment;")

    candidate_page = client.get("/applications/shared-view/comparison?token=own-token")
    assert candidate_page.status_code == 200
    assert 'href="/applications/shared-view/anonymized?token=own-token"' in candidate_page.text
    assert 'href="/applications/shared-view/anonymized?token=own-token&amp;download=1"' in candidate_page.text

    cand_download = client.get("/applications/shared-view/anonymized?token=own-token&download=1")
    assert cand_download.status_code == 200 and cand_download.content == artifact.read_bytes()
    assert cand_download.headers["content-disposition"].startswith("attachment;")


def test_unmatched_jd_gap_reasons_shared_in_both_views(comparison_client):
    client, conn, _ = comparison_client
    score = {
        "overall_fit_percent": 50.0,
        "requirement_results": [
            {
                "id": "exp-1",
                "criterion": "experience",
                "priority": "required",
                "requirement": "Tối thiểu 3 năm",
                "status": "not_matched",
                "evidence": [],
                "gap": "Có 1 năm bằng chứng phù hợp, thấp hơn yêu cầu 3 năm",
            },
            {
                "id": "lang-1",
                "criterion": "languages",
                "priority": "required",
                "requirement": "English",
                "status": "not_evidenced",
                "evidence": [],
                "gap": "Không thấy bằng chứng cho: English",
            },
        ],
        "gaps": [
            {"id": "exp-1", "status": "not_matched", "message": "Có 1 năm bằng chứng phù hợp, thấp hơn yêu cầu 3 năm"},
            {"id": "lang-1", "status": "not_evidenced", "message": "Không thấy bằng chứng cho: English"},
        ],
    }
    conn.execute("update submissions set score_json=? where id='shared-view'", (json.dumps(score, ensure_ascii=False),))
    conn.commit()

    recruiter = client.get("/candidates/shared-view")
    candidate = client.get("/applications/shared-view/comparison?token=own-token")
    assert recruiter.context["unmatched_req_reasons"] == {
        "exp-1": "Có 1 năm bằng chứng phù hợp, thấp hơn yêu cầu 3 năm"
    }
    assert recruiter.context["not_evidenced_req_reasons"] == {
        "lang-1": "Không thấy bằng chứng cho: English"
    }
    assert candidate.context["unmatched_req_reasons"] == recruiter.context["unmatched_req_reasons"]
    assert candidate.context["not_evidenced_req_reasons"] == recruiter.context["not_evidenced_req_reasons"]
    import html as html_lib
    import re
    for page in (recruiter, candidate):
        assert 'data-i18n="cand_legend_unmatched">Chưa đạt ngưỡng<' in page.text
        assert 'data-i18n="cand_legend_neutral">Chưa có bằng chứng<' in page.text
        match = re.search(r"data-unmatched-req-reasons='([^']*)'", page.text)
        assert match is not None
        decoded = json.loads(html_lib.unescape(match.group(1)))
        assert decoded == {"exp-1": "Có 1 năm bằng chứng phù hợp, thấp hơn yêu cầu 3 năm"}
        ne_match = re.search(r"data-not-evidenced-req-reasons='([^']*)'", page.text)
        assert ne_match is not None
        assert json.loads(html_lib.unescape(ne_match.group(1))) == {"lang-1": "Không thấy bằng chứng cho: English"}
