from __future__ import annotations

from pathlib import Path
import json

import bcrypt
from fastapi.testclient import TestClient

from src.anonymize.ui.viewer.app import app


def _pdf_bytes() -> bytes:
    return b"%PDF-1.4\nsynthetic anonymized PDF\n%%EOF\n"


def _client(monkeypatch, tmp_path: Path) -> TestClient:
    data_dir = tmp_path / "anonymized"
    data_dir.mkdir()
    (data_dir / "candidate-001.pdf").write_bytes(_pdf_bytes())
    (data_dir / "mapping.csv").write_text("not served", encoding="utf-8")
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(_pdf_bytes())
    try:
        (data_dir / "outside-link.pdf").symlink_to(outside)
    except OSError:
        # Windows may require Developer Mode/admin rights for symlink creation.
        pass
    monkeypatch.setenv("VIEWER_DATA_DIR", str(data_dir))
    monkeypatch.setenv("VIEWER_USERNAME", "dao")
    monkeypatch.setenv("VIEWER_PASSWORD_HASH", bcrypt.hashpw(b"secret", bcrypt.gensalt()).decode())
    monkeypatch.setenv("VIEWER_SESSION_SECRET", "local-test-secret-that-is-long-enough")
    return TestClient(app)


def test_health_is_public_and_root_requires_login(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    assert client.get("/health").json() == {"status": "ok"}
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_login_hides_legacy_anonymized_pdfs_from_job_listing(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    bad = client.post("/login", data={"username": "dao", "password": "wrong"}, follow_redirects=False)
    assert bad.status_code == 303
    assert bad.headers["location"] == "/login?error=invalid"

    good = client.post("/login", data={"username": "dao", "password": "secret"}, follow_redirects=False)
    assert good.status_code == 303
    page = client.get("/")
    assert page.status_code == 200
    assert "candidate-001.pdf" not in page.text
    assert "PDF cũ" not in page.text
    assert "mapping.csv" not in page.text


def test_pdf_view_and_download_are_protected_and_path_safe(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    assert client.get("/cv/candidate-001.pdf", follow_redirects=False).status_code == 303
    client.post("/login", data={"username": "dao", "password": "secret"})

    detail = client.get("/cv/candidate-001.pdf")
    assert detail.status_code == 200
    assert "/cv/candidate-001.pdf/content" in detail.text
    inline = client.get("/cv/candidate-001.pdf/content")
    assert inline.status_code == 200
    assert inline.headers["content-type"].startswith("application/pdf")
    assert inline.content.startswith(b"%PDF-")
    download = client.get("/cv/candidate-001.pdf/download")
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF-")

    assert client.get("/cv/mapping.csv/content").status_code == 404
    assert client.get("/cv/../outside.pdf/content", follow_redirects=False).status_code in {404, 307}
    if (Path(tmp_path) / "anonymized" / "outside-link.pdf").exists():
        assert client.get("/cv/outside-link.pdf/content").status_code == 404


def test_delete_pdf_requires_login_and_removes_only_selected_file(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    denied = client.post("/cv/candidate-001.pdf/delete", follow_redirects=False)
    assert denied.status_code == 303
    assert Path(tmp_path, "anonymized", "candidate-001.pdf").exists()

    client.post("/login", data={"username": "dao", "password": "secret"})
    response = client.post("/cv/candidate-001.pdf/delete", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert not Path(tmp_path, "anonymized", "candidate-001.pdf").exists()


def test_job_manifest_groups_optional_jd_and_scores(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    root = Path(tmp_path, "anonymized", "jobs", "11111111-1111-1111-1111-111111111111")
    (root / "candidates").mkdir(parents=True)
    (root / "jd").mkdir()
    (root / "score-reports" / "job").mkdir(parents=True)
    (root / "candidates" / "candidate.pdf").write_bytes(_pdf_bytes())
    (root / "jd" / "jd.txt").write_text("synthetic jd", encoding="utf-8")
    (root / "score-reports" / "job" / "summary.csv").write_text("score", encoding="utf-8")
    (root / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "job_id": root.name,
        "job_title": "Synthetic job",
        "jd": {"attachment_id": "jd", "path": "jd/jd.txt"},
        "job_score_files": [{"attachment_id": "score", "path": "score-reports/job/summary.csv"}],
        "candidates": [{"file_id": "candidate", "cv": "candidates/candidate.pdf", "score_files": []}],
    }), encoding="utf-8")
    client.post("/login", data={"username": "dao", "password": "secret"})
    listing = client.get("/")
    assert "Synthetic job" in listing.text
    assert "Tổng số 1 CV đã che" in listing.text
    detail = client.get(f"/job/{root.name}")
    assert detail.status_code == 200
    asset = client.get(f"/job/{root.name}/asset/candidates/candidate.pdf")
    assert asset.status_code == 200
    assert client.get(f"/job/{root.name}/asset/../manifest.json").status_code in {404, 307}


def test_delete_job_candidate_removes_only_candidate_assets_and_updates_manifest(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    root = Path(tmp_path, "anonymized", "jobs", "11111111-1111-1111-1111-111111111111")
    (root / "candidates").mkdir(parents=True)
    (root / "score-reports" / "candidate-a").mkdir(parents=True)
    (root / "score-reports" / "candidate-b").mkdir(parents=True)
    (root / "candidates" / "candidate-a.pdf").write_bytes(_pdf_bytes())
    (root / "candidates" / "candidate-b.pdf").write_bytes(_pdf_bytes())
    (root / "score-reports" / "candidate-a" / "score.json").write_text("{}", encoding="utf-8")
    (root / "score-reports" / "candidate-b" / "score.json").write_text("{}", encoding="utf-8")
    (root / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "job_id": root.name,
        "job_title": "Synthetic job",
        "candidates": [
            {"file_id": "candidate-a", "cv": "candidates/candidate-a.pdf", "score_files": [{"path": "score-reports/candidate-a/score.json"}]},
            {"file_id": "candidate-b", "cv": "candidates/candidate-b.pdf", "score_files": [{"path": "score-reports/candidate-b/score.json"}]},
        ],
    }), encoding="utf-8")
    client.post("/login", data={"username": "dao", "password": "secret"})

    response = client.post(f"/job/{root.name}/candidate/candidate-a/delete", follow_redirects=False)
    assert response.status_code == 303
    assert not (root / "candidates" / "candidate-a.pdf").exists()
    assert not (root / "score-reports" / "candidate-a" / "score.json").exists()
    assert (root / "candidates" / "candidate-b.pdf").exists()
    assert (root / "score-reports" / "candidate-b" / "score.json").exists()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert [item["file_id"] for item in manifest["candidates"]] == ["candidate-b"]
    audit = (Path(tmp_path) / "anonymized" / "deletion_audit.jsonl").read_text(encoding="utf-8")
    assert "candidate-a" in audit and "candidate-b" not in audit


def test_delete_job_package_removes_all_job_assets_but_preserves_other_jobs(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    data_dir = Path(tmp_path, "anonymized")
    first = data_dir / "jobs" / "11111111-1111-1111-1111-111111111111"
    second = data_dir / "jobs" / "22222222-2222-2222-2222-222222222222"
    for root in (first, second):
        (root / "candidates").mkdir(parents=True)
        (root / "candidates" / "candidate.pdf").write_bytes(_pdf_bytes())
        (root / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "job_id": root.name, "job_title": "Synthetic job",
            "candidates": [{"file_id": "candidate", "cv": "candidates/candidate.pdf", "score_files": []}],
        }), encoding="utf-8")
    client.post("/login", data={"username": "dao", "password": "secret"})

    response = client.post(f"/job/{first.name}/delete", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert not first.exists()
    assert second.exists()
    listing = client.get("/")
    assert first.name not in listing.text and second.name in listing.text
    audit = (data_dir / "deletion_audit.jsonl").read_text(encoding="utf-8")
    assert first.name in audit and "job_deleted" in audit


def test_job_transferring_progress_and_auto_refresh(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    job_dir = Path(tmp_path, "anonymized", "jobs", "33333333-3333-3333-3333-333333333333")
    (job_dir / "candidates").mkdir(parents=True)
    # Write only 1 of 2 candidates
    (job_dir / "candidates" / "c1.pdf").write_bytes(_pdf_bytes())
    (job_dir / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "job_id": job_dir.name,
        "job_title": "Transferring Job",
        "status": "transferring",
        "candidates": [
            {"file_id": "c1", "cv": "candidates/c1.pdf", "score_files": []},
            {"file_id": "c2", "cv": "candidates/c2.pdf", "score_files": []},
        ],
    }), encoding="utf-8")

    client.post("/login", data={"username": "dao", "password": "secret"})
    listing = client.get("/")
    assert listing.status_code == 200
    assert "Transferring Job" in listing.text
    assert "Đang chuyển: 1/2 CV" in listing.text
    assert 'http-equiv="refresh"' in listing.text
    assert "1/2 CV" in listing.text

    detail = client.get(f"/job/{job_dir.name}")
    assert detail.status_code == 200
    assert 'http-equiv="refresh"' in detail.text
    assert "1/2 CV đã sẵn sàng" in detail.text
    assert "Đang chuyển..." in detail.text
    assert "Sẵn sàng" in detail.text


def test_cross_job_duplicate_detection_and_resolution_on_viewer(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    job1_dir = Path(tmp_path, "anonymized", "jobs", "44444444-4444-4444-4444-444444444444")
    (job1_dir / "candidates").mkdir(parents=True)
    shared_pdf_content = b"%PDF-1.4\nShared Duplicate CV Content\n%%EOF\n"
    (job1_dir / "candidates" / "cand1.pdf").write_bytes(shared_pdf_content)
    (job1_dir / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "job_id": job1_dir.name,
        "job_title": "Frontend Engineer Đợt 1",
        "status": "ready",
        "candidates": [
            {"file_id": "cand1", "cv": "candidates/cand1.pdf", "score_files": []},
        ],
    }), encoding="utf-8")

    job2_dir = Path(tmp_path, "anonymized", "jobs", "55555555-5555-5555-5555-555555555555")
    (job2_dir / "candidates").mkdir(parents=True)
    (job2_dir / "candidates" / "cand2.pdf").write_bytes(shared_pdf_content)
    (job2_dir / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "job_id": job2_dir.name,
        "job_title": "Frontend Engineer Đợt 2",
        "status": "ready",
        "candidates": [
            {"file_id": "cand2", "cv": "candidates/cand2.pdf", "score_files": []},
        ],
    }), encoding="utf-8")

    client.post("/login", data={"username": "dao", "password": "secret"})

    # Check listing has clean jobs list with duplicate badge and button to /duplicates
    listing = client.get("/")
    assert listing.status_code == 200
    assert "Có 1 CV trùng" in listing.text
    assert "Xem CV trùng lặp (1 nhóm)" in listing.text

    # Check dedicated /duplicates page groups duplicate CVs together
    dup_page = client.get("/duplicates")
    assert dup_page.status_code == 200
    assert "Trung tâm xử lý CV trùng lặp" in dup_page.text
    assert "1 nhóm trùng" in dup_page.text
    assert "Frontend Engineer Đợt 1" in dup_page.text
    assert "Frontend Engineer Đợt 2" in dup_page.text
    assert "So sánh và xử lý" in dup_page.text

    # Check candidate detail has badge marking duplicate
    job1_detail = client.get(f"/job/{job1_dir.name}")
    assert job1_detail.status_code == 200
    assert "Trùng với Job khác" in job1_detail.text

    # Check API returns duplicate group
    api_res = client.get("/api/duplicates")
    assert api_res.status_code == 200
    groups = api_res.json()["duplicate_groups"]
    assert len(groups) == 1
    assert groups[0]["count"] == 2 and len(groups[0]["files"]) == 2
    assert groups[0]["distinct_jobs"] == 2

    # Delete candidate 2 from Job 2 (resolve duplicate)
    del_res = client.post(
        "/duplicates/delete-candidate",
        data={"job_id": job2_dir.name, "file_id": "cand2"},
        follow_redirects=False,
    )
    assert del_res.status_code == 303
    assert del_res.headers["location"] == "/duplicates"

    # Candidate 2 file deleted
    assert not (job2_dir / "candidates" / "cand2.pdf").exists()
    # Candidate 1 still exists
    assert (job1_dir / "candidates" / "cand1.pdf").exists()

    # Listing should now report 0 duplicates
    dup_page_after = client.get("/duplicates")
    assert dup_page_after.status_code == 200
    assert "0 trùng lặp" in dup_page_after.text
    listing_after = client.get("/")
    assert listing_after.status_code == 200
    assert "Có 1 CV trùng" not in listing_after.text


def test_download_single_job_zip_and_all_jobs_zip(monkeypatch, tmp_path):
    import io
    import zipfile

    client = _client(monkeypatch, tmp_path)
    job_dir = Path(tmp_path, "anonymized", "jobs", "66666666-6666-6666-6666-666666666666")
    (job_dir / "candidates").mkdir(parents=True)
    (job_dir / "candidates" / "test_cv.pdf").write_bytes(_pdf_bytes())
    (job_dir / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "job_id": job_dir.name,
        "job_title": "Backend Golang Engineer",
        "status": "ready",
        "candidates": [
            {"file_id": "test_cv", "cv": "candidates/test_cv.pdf", "score_files": []},
        ],
    }), encoding="utf-8")

    client.post("/login", data={"username": "dao", "password": "secret"})

    # 1. Download single job zip
    res = client.get(f"/job/{job_dir.name}/download-zip")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/zip"
    assert "attachment;" in res.headers.get("content-disposition", "")
    assert ".zip" in res.headers.get("content-disposition", "")

    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        names = zf.namelist()
        assert "candidates/test_cv.pdf" in names
        assert "manifest.json" in names

    # 2. Download all jobs zip
    all_res = client.get("/jobs/download-all-zip")
    assert all_res.status_code == 200
    assert all_res.headers["content-type"] == "application/zip"
    assert ".zip" in all_res.headers.get("content-disposition", "")

    with zipfile.ZipFile(io.BytesIO(all_res.content)) as zf:
        all_names = zf.namelist()
        assert any("test_cv.pdf" in n for n in all_names)
