from __future__ import annotations

import io
import json
import hashlib
import subprocess
import time
from pathlib import Path
from uuid import UUID, uuid4
import zipfile

import pymupdf
from fastapi.testclient import TestClient

from anonymize.api import JobStore, create_app
from anonymize.policy import Policy


def _synthetic_pdf() -> bytes:
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Email: candidate@example.test\nSkills: Python")
    payload = document.tobytes()
    document.close()
    return payload


def _wait_for_done(client: TestClient, job_id: str) -> dict:
    for _ in range(100):
        response = client.get(f"/jobs/{job_id}")
        if response.status_code == 404:
            time.sleep(0.1)
            continue
        assert response.status_code == 200
        payload = response.json()
        if payload["status"] in {"DONE", "FAILED", "REVIEW_REQUIRED"}:
            return payload
        time.sleep(0.1)
    raise AssertionError("job did not finish in time")


def test_health_and_policy_must_be_explicit(tmp_path: Path):
    client = TestClient(create_app(JobStore(tmp_path / "runtime")))
    assert client.get("/health").json() == {"status": "ok"}
    assert "Che CV" in client.get("/").text
    response = client.post(
        "/jobs",
        files={"files": ("synthetic.pdf", _synthetic_pdf(), "application/pdf")},
    )
    assert response.status_code == 422


def test_job_upload_status_and_zip_download_never_exposes_original_name(tmp_path: Path):
    client = TestClient(create_app(JobStore(tmp_path / "runtime")))
    response = client.post(
        "/jobs",
        files={"files": ("candidate-real-name.pdf", _synthetic_pdf(), "application/pdf")},
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert response.status_code == 202
    created = response.json()
    job_id = created["job_id"]
    assert UUID(job_id)
    assert "candidate-real-name.pdf" not in response.text
    assert created["policy"] == {
        "redact_school": True,
        "redact_company": True,
        "redact_dob": True,
        "redact_gender": True,
    }
    assert "redact_city" not in created["policy"]

    finished = _wait_for_done(client, job_id)
    assert finished["status"] == "DONE"
    file_id = finished["files"][0]["file_id"]
    assert finished["files"][0]["output_name"] == f"{file_id}.pdf"

    single = client.get(f"/jobs/{job_id}/download/{file_id}")
    assert single.status_code == 200
    assert single.headers["content-type"] == "application/pdf"
    assert b"candidate@example.test" not in single.content

    archive = client.get(f"/jobs/{job_id}/download")
    assert archive.status_code == 200
    with zipfile.ZipFile(io.BytesIO(archive.content)) as zipped:
        assert zipped.namelist() == [f"{file_id}.pdf", "anonymize-mapping.csv"]
        assert b"candidate@example.test" not in zipped.read(zipped.namelist()[0])
        assert b"candidate-real-name.pdf" in zipped.read("anonymize-mapping.csv")

    selected_archive = client.post(
        f"/jobs/{job_id}/download",
        json={"file_ids": [file_id]},
    )
    assert selected_archive.status_code == 200
    with zipfile.ZipFile(io.BytesIO(selected_archive.content)) as zipped:
        assert zipped.namelist() == [f"{file_id}.pdf", "anonymize-mapping.csv"]

    storage_jobs = client.get("/storage/jobs")
    assert storage_jobs.status_code == 200
    storage_file = storage_jobs.json()["jobs"][0]["files"][0]
    assert storage_file["raw_available"] is True
    assert storage_file["anonymized_available"] is True
    raw = client.get(f"/jobs/{job_id}/raw/{file_id}")
    assert raw.status_code == 200
    assert raw.content.startswith(b"%PDF-")

    assert client.delete(f"/jobs/{job_id}/raw/{file_id}").status_code == 204
    after_raw_delete = client.get("/storage/jobs").json()["jobs"][0]["files"][0]
    assert after_raw_delete["raw_available"] is False
    assert after_raw_delete["anonymized_available"] is True

    assert client.delete(f"/jobs/{job_id}/anonymized/{file_id}").status_code == 204
    after_output_delete = client.get("/storage/jobs").json()["jobs"][0]["files"][0]
    assert after_output_delete["raw_available"] is False
    assert after_output_delete["anonymized_available"] is False

    assert client.delete(f"/jobs/{job_id}").status_code == 204
    assert client.get(f"/jobs/{job_id}").status_code == 404


def test_docx_raw_preview_is_converted_to_a_temporary_inline_pdf(tmp_path: Path, monkeypatch):
    store = JobStore(tmp_path / "runtime")
    client = TestClient(create_app(store))
    job_id = uuid4()
    file_id = uuid4()
    raw_dir = store._job_dir(job_id)
    raw_dir.mkdir(parents=True)
    raw_path = raw_dir / f"{file_id}.docx"
    raw_path.write_bytes(b"synthetic docx content")
    store.create_job(
        Policy(),
        [{"file_id": str(file_id), "status": "DONE", "extension": ".docx"}],
        job_id=job_id,
    )

    def fake_conversion(source: Path, destination: Path) -> Path:
        assert source == raw_path
        destination.write_bytes(_synthetic_pdf())
        return destination

    monkeypatch.setattr("anonymize.api.convert_docx_to_pdf", fake_conversion)

    response = client.get(f"/jobs/{job_id}/raw/{file_id}/view")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    assert response.headers["cache-control"] == "no-store, private"
    assert response.content.startswith(b"%PDF-")
    assert not list(raw_dir.glob("preview-*"))


def test_job_accepts_optional_jd_and_score_attachments(tmp_path: Path):
    client = TestClient(create_app(JobStore(tmp_path / "runtime")))
    response = client.post(
        "/jobs",
        files=[
            ("files", ("candidate.pdf", _synthetic_pdf(), "application/pdf")),
            ("jd_file", ("role.txt", b"Python developer", "text/plain")),
            ("job_score_files", ("summary.csv", b"candidate,score\nA,90\n", "text/csv")),
            ("candidate_score_files", ("candidate-score.txt", b"synthetic score", "text/plain")),
        ],
        data={
            "job_title": "Synthetic role",
            "candidate_score_for": "0",
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert response.status_code == 202
    created = response.json()
    assert created["job_title"] == "Synthetic role"
    assert created["jd"]["extension"] == ".txt"
    assert len(created["job_score_files"]) == 1
    assert created["files"][0]["score_attachment_count"] == 1
    finished = _wait_for_done(client, created["job_id"])
    stored = client.get("/storage/jobs").json()["jobs"][0]
    assert stored["jd_available"] is True
    assert stored["job_score_file_count"] == 1
    assert stored["files"][0]["score_attachment_count"] == 1
    assert finished["status"] == "DONE"


def test_push_done_job_uses_scp_checksum_and_is_idempotent(tmp_path: Path, monkeypatch):
    runtime = tmp_path / "runtime"
    store = JobStore(runtime)
    client = TestClient(create_app(store))
    response = client.post(
        "/jobs",
        files={"files": ("synthetic.pdf", _synthetic_pdf(), "application/pdf")},
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    job_id = response.json()["job_id"]
    _wait_for_done(client, job_id)

    monkeypatch.setenv("PUSH_AWS_HOST", "203.0.113.10")
    monkeypatch.setenv("PUSH_AWS_USER", "ec2-user")
    monkeypatch.setenv("PUSH_AWS_DIR", "/home/ec2-user/data/anonymized")
    monkeypatch.setenv("PUSH_KEY_PATH", "/home/devops/.ssh/company-push-key")
    calls: list[list[str]] = []
    remote_hashes: dict[str, str] = {}

    def fake_run(args, **kwargs):
        calls.append(args)
        if args[0] == "scp":
            remote_path = str(args[-1]).split(":", 1)[1]
            remote_hashes[remote_path] = hashlib.sha256(Path(args[-2]).read_bytes()).hexdigest()
            return subprocess.CompletedProcess(args, 0, "", "")
        command = str(args[-1])
        if command.startswith("mkdir -p"):
            return subprocess.CompletedProcess(args, 0, "", "")
        for remote_path, remote_checksum in remote_hashes.items():
            if remote_path in command:
                return subprocess.CompletedProcess(args, 0, f"{remote_checksum}  remote\n", "")
        return subprocess.CompletedProcess(args, 1, "", "not found")

    monkeypatch.setattr("anonymize.api.subprocess.run", fake_run)
    pushed = client.post("/storage/push", json={"job_id": job_id, "actor": "dao"})
    assert pushed.status_code == 200
    assert pushed.json()["results"][0]["status"] == "pushed"
    assert "candidate-real-name" not in pushed.text
    assert (runtime / "push_log.jsonl").is_file()

    calls.clear()
    skipped = client.post("/storage/push", json={"job_id": job_id})
    assert skipped.status_code == 200
    assert skipped.json()["results"][0]["status"] == "skipped_already_pushed"
    assert all(args[0] == "ssh" for args in calls)


def test_push_allows_partial_failure_job_with_successful_files(tmp_path: Path, monkeypatch):
    runtime = tmp_path / "runtime"
    client = TestClient(create_app(JobStore(runtime)))
    response = client.post(
        "/jobs",
        files=[
            ("files", ("good.pdf", _synthetic_pdf(), "application/pdf")),
            ("files", ("bad.pdf", b"corrupted bytes", "application/pdf")),
        ],
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    job_payload = _wait_for_done(client, job_id)
    assert job_payload["status"] == "FAILED"

    monkeypatch.setenv("PUSH_AWS_HOST", "203.0.113.10")
    monkeypatch.setenv("PUSH_AWS_USER", "ec2-user")
    monkeypatch.setenv("PUSH_AWS_DIR", "/home/ec2-user/data/anonymized")
    monkeypatch.setenv("PUSH_KEY_PATH", "/home/devops/.ssh/company-push-key")
    remote_hashes: dict[str, str] = {}

    def fake_run(args, **kwargs):
        if args[0] == "scp":
            remote_path = str(args[-1]).split(":", 1)[1]
            remote_hashes[remote_path] = hashlib.sha256(Path(args[-2]).read_bytes()).hexdigest()
            return subprocess.CompletedProcess(args, 0, "", "")
        command = str(args[-1])
        if command.startswith("mkdir -p"):
            return subprocess.CompletedProcess(args, 0, "", "")
        for remote_path, remote_checksum in remote_hashes.items():
            if remote_path in command:
                return subprocess.CompletedProcess(args, 0, f"{remote_checksum}  remote\n", "")
        return subprocess.CompletedProcess(args, 1, "", "not found")

    monkeypatch.setattr("anonymize.api.subprocess.run", fake_run)
    pushed = client.post("/storage/push", json={"job_id": job_id, "actor": "dao"})
    assert pushed.status_code == 200
    results = pushed.json()["results"]
    assert any(r["filename"].startswith("candidates/") and r["status"] == "pushed" for r in results)
    assert any(r["filename"] == "manifest.json" and r["status"] == "pushed" for r in results)

def test_duplicate_detection_and_resolution(tmp_path: Path):
    runtime = tmp_path / "runtime"
    client = TestClient(create_app(JobStore(runtime)))
    pdf_bytes = _synthetic_pdf()
    response = client.post(
        "/jobs",
        files=[
            ("files", ("cv1.pdf", pdf_bytes, "application/pdf")),
            ("files", ("cv2.pdf", pdf_bytes, "application/pdf")),
        ],
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    _wait_for_done(client, job_id)

    storage = client.get("/storage/jobs")
    assert storage.status_code == 200
    job_item = next(j for j in storage.json()["jobs"] if j["job_id"] == job_id)
    files = job_item["files"]
    assert len(files) == 2
    assert all(f["is_duplicate"] is True for f in files)
    assert all(f["duplicate_count"] == 2 for f in files)
    assert files[0]["duplicate_group"] == files[1]["duplicate_group"]
    assert files[0]["duplicate_of"] == files[1]["file_id"]

    del_resp = client.delete(f"/jobs/{job_id}/anonymized/{files[0]['file_id']}")
    assert del_resp.status_code == 204
    client.delete(f"/jobs/{job_id}/raw/{files[0]['file_id']}")

    storage_after = client.get("/storage/jobs")
    job_after = next(j for j in storage_after.json()["jobs"] if j["job_id"] == job_id)
    rem_file = next(f for f in job_after["files"] if f["file_id"] == files[1]["file_id"])
    assert rem_file["is_duplicate"] is False
    assert rem_file["duplicate_count"] == 1


def test_selective_push_with_file_ids(tmp_path: Path, monkeypatch):
    runtime = tmp_path / "runtime"
    client = TestClient(create_app(JobStore(runtime)))
    response = client.post(
        "/jobs",
        files=[
            ("files", ("cv1.pdf", _synthetic_pdf(), "application/pdf")),
            ("files", ("cv2.pdf", _synthetic_pdf(), "application/pdf")),
        ],
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert response.status_code == 202
    job_id = response.json()["job_id"]
    job_payload = _wait_for_done(client, job_id)
    file_ids = [f["file_id"] for f in job_payload["files"]]

    monkeypatch.setenv("PUSH_AWS_HOST", "203.0.113.10")
    monkeypatch.setenv("PUSH_AWS_USER", "ec2-user")
    monkeypatch.setenv("PUSH_AWS_DIR", "/home/ec2-user/data/anonymized")
    monkeypatch.setenv("PUSH_KEY_PATH", "/home/devops/.ssh/company-push-key")
    remote_hashes: dict[str, str] = {}
    saved_manifests: list[dict] = []

    def fake_run(args, **kwargs):
        if args[0] == "scp":
            source_file = Path(args[-2])
            remote_path = str(args[-1]).split(":", 1)[1]
            content = source_file.read_bytes()
            remote_hashes[remote_path] = hashlib.sha256(content).hexdigest()
            if source_file.name == "manifest.json":
                saved_manifests.append(json.loads(content.decode("utf-8")))
            return subprocess.CompletedProcess(args, 0, "", "")
        command = str(args[-1])
        if command.startswith("mkdir -p"):
            return subprocess.CompletedProcess(args, 0, "", "")
        for remote_path, remote_checksum in remote_hashes.items():
            if remote_path in command:
                return subprocess.CompletedProcess(args, 0, f"{remote_checksum}  remote\n", "")
        return subprocess.CompletedProcess(args, 1, "", "not found")

    monkeypatch.setattr("anonymize.api.subprocess.run", fake_run)

    push1 = client.post("/storage/push", json={"job_id": job_id, "file_ids": [file_ids[0]]})
    assert push1.status_code == 200
    assert len(saved_manifests) == 1
    assert [c["file_id"] for c in saved_manifests[0]["candidates"]] == [file_ids[0]]

    push2 = client.post("/storage/push", json={"job_id": job_id, "file_ids": [file_ids[1]]})
    assert push2.status_code == 200
    assert len(saved_manifests) == 2
    assert set(c["file_id"] for c in saved_manifests[1]["candidates"]) == set(file_ids)

def test_push_in_background_updates_push_status_and_completes(tmp_path: Path, monkeypatch):
    runtime = tmp_path / "runtime"
    store = JobStore(runtime)
    client = TestClient(create_app(store))
    response = client.post(
        "/jobs",
        files=[
            ("files", ("first.pdf", _synthetic_pdf(), "application/pdf")),
        ],
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    job_id = response.json()["job_id"]
    _wait_for_done(client, job_id)

    monkeypatch.setenv("PUSH_AWS_HOST", "203.0.113.10")
    monkeypatch.setenv("PUSH_AWS_USER", "ec2-user")
    monkeypatch.setenv("PUSH_AWS_DIR", "/home/ec2-user/data/anonymized")
    monkeypatch.setenv("PUSH_KEY_PATH", str(tmp_path / "key"))
    monkeypatch.setenv("PUSH_KNOWN_HOSTS_PATH", str(tmp_path / "known_hosts"))
    (tmp_path / "key").write_text("fake-key", encoding="utf-8")
    (tmp_path / "known_hosts").write_text("fake-host", encoding="utf-8")

    remote_hashes = {}

    def fake_run(args, **kwargs):
        if args[0] == "scp":
            source_file = Path(args[-2])
            remote_path = args[-1].split(":")[-1]
            content = source_file.read_bytes()
            remote_hashes[remote_path] = hashlib.sha256(content).hexdigest()
            return subprocess.CompletedProcess(args, 0, "", "")
        command = str(args[-1])
        if command.startswith("mkdir -p"):
            return subprocess.CompletedProcess(args, 0, "", "")
        for remote_path, remote_checksum in remote_hashes.items():
            if remote_path in command:
                return subprocess.CompletedProcess(args, 0, f"{remote_checksum}  remote\n", "")
        return subprocess.CompletedProcess(args, 1, "", "not found")

    monkeypatch.setattr("anonymize.api.subprocess.run", fake_run)

    push_bg = client.post("/storage/push", json={"job_id": job_id, "background": True})
    assert push_bg.status_code == 200
    assert push_bg.json()["results"][0]["status"] == "started"

    target = None
    for _ in range(50):
        jobs_res = client.get("/storage/jobs").json()["jobs"]
        target = next(j for j in jobs_res if j["job_id"] == job_id)
        if not target["is_pushing"] and target["push_progress"] == 100:
            break
        time.sleep(0.05)

    assert target is not None
    assert target["push_progress"] == 100
    assert "Hoàn tất" in target["push_status_text"]
    assert target["files"][0]["push_status"] in {"pushed", "skipped_already_pushed"}

def test_cross_job_deduplication_cache(tmp_path: Path):
    runtime = tmp_path / "runtime"
    store = JobStore(runtime)
    client = TestClient(create_app(store))

    pdf_a = _synthetic_pdf()
    doc_b = pymupdf.open()
    doc_b.new_page().insert_text((72, 72), "Email: candidate_b@example.test\nSkills: Java")
    pdf_b = doc_b.tobytes()
    doc_b.close()

    resp1 = client.post(
        "/jobs",
        files=[
            ("files", ("cv_a.pdf", pdf_a, "application/pdf")),
            ("files", ("cv_b.pdf", pdf_b, "application/pdf")),
        ],
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert resp1.status_code == 202
    job1_id = resp1.json()["job_id"]
    job1_data = _wait_for_done(client, job1_id)
    assert job1_data["status"] == "DONE"
    assert all(f["is_cached"] is False for f in job1_data["files"])

    # Delete raw CVs of Job 1 to simulate privacy cleanup
    del_resp = client.delete(f"/jobs/{job1_id}/raw")
    assert del_resp.status_code == 204

    # Job 2: upload cv_a again (same content), plus a new cv_c
    doc_c = pymupdf.open()
    doc_c.new_page().insert_text((72, 72), "Email: candidate_c@example.test\nSkills: C++")
    pdf_c = doc_c.tobytes()
    doc_c.close()

    resp2 = client.post(
        "/jobs",
        files=[
            ("files", ("cv_a_renamed.pdf", pdf_a, "application/pdf")),
            ("files", ("cv_c.pdf", pdf_c, "application/pdf")),
        ],
        data={
            "redact_school": "true",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert resp2.status_code == 202
    job2_id = resp2.json()["job_id"]
    job2_data = _wait_for_done(client, job2_id)
    assert job2_data["status"] == "DONE"

    files2 = job2_data["files"]
    cached_file = next(f for f in files2 if f["is_cached"] is True)
    fresh_file = next(f for f in files2 if f["is_cached"] is False)

    assert cached_file["status"] == "DONE"
    assert fresh_file["status"] == "DONE"

    storage = client.get("/storage/jobs").json()
    job2_storage = next(j for j in storage["jobs"] if j["job_id"] == job2_id)
    st_cached = next(f for f in job2_storage["files"] if f["file_id"] == cached_file["file_id"])
    assert st_cached["is_cached"] is True
    assert str(st_cached["cached_from_job"]) == job1_id

    dl_resp = client.get(f"/jobs/{job2_id}/download/{cached_file['file_id']}")
    assert dl_resp.status_code == 200
    assert len(dl_resp.content) > 0

    # Job 3: upload cv_a with DIFFERENT policy (redact_school=false)
    resp3 = client.post(
        "/jobs",
        files=[
            ("files", ("cv_a_diff_policy.pdf", pdf_a, "application/pdf")),
        ],
        data={
            "redact_school": "false",
            "redact_company": "true",
            "redact_dob": "true",
            "redact_gender": "true",
        },
    )
    assert resp3.status_code == 202
    job3_id = resp3.json()["job_id"]
    job3_data = _wait_for_done(client, job3_id)
    assert job3_data["status"] == "DONE"
    assert job3_data["files"][0]["is_cached"] is False



def test_cross_job_duplicate_detection_and_resolution(tmp_path: Path):
    runtime = tmp_path / "runtime"
    client = TestClient(create_app(JobStore(runtime)))
    pdf_bytes = _synthetic_pdf()
    policy_data = {
        "redact_school": "true",
        "redact_company": "true",
        "redact_dob": "true",
        "redact_gender": "true",
    }

    # Create Job 1
    resp1 = client.post(
        "/jobs",
        files=[("files", ("candidate_a.pdf", pdf_bytes, "application/pdf"))],
        data={"job_title": "Backend 1", **policy_data},
    )
    assert resp1.status_code == 202
    job1_id = resp1.json()["job_id"]
    _wait_for_done(client, job1_id)

    # Create Job 2 with identical CV
    resp2 = client.post(
        "/jobs",
        files=[("files", ("candidate_a_repeat.pdf", pdf_bytes, "application/pdf"))],
        data={"job_title": "Frontend 2", **policy_data},
    )
    assert resp2.status_code == 202
    job2_id = resp2.json()["job_id"]
    _wait_for_done(client, job2_id)

    # Check cross-job duplicates endpoint
    dups_resp = client.get("/storage/duplicates")
    assert dups_resp.status_code == 200
    data = dups_resp.json()
    assert data["total_groups"] >= 1
    assert data["cross_job_groups_count"] >= 1
    group = next(g for g in data["groups"] if g["is_cross_job"])
    assert group["job_count"] == 2
    assert group["file_count"] == 2
    file_jobs = {f["job_id"] for f in group["files"]}
    assert str(job1_id) in file_jobs
    assert str(job2_id) in file_jobs

    # Test resolving by deleting file from Job 2 using atomic delete_job_file endpoint
    file_to_del = next(f for f in group["files"] if f["job_id"] == str(job2_id))
    del_resp = client.delete(f"/jobs/{job2_id}/files/{file_to_del['file_id']}")
    assert del_resp.status_code == 204

    # Verify duplicates endpoint after resolution
    dups_after = client.get("/storage/duplicates").json()
    assert not any(g["is_cross_job"] for g in dups_after["groups"])


def test_storage_jobs_includes_original_name_and_reason_and_approve_endpoint(tmp_path: Path):
    store = JobStore(tmp_path / "runtime")
    client = TestClient(create_app(store))
    pdf_bytes = _synthetic_pdf()

    resp = client.post(
        "/jobs",
        files=[("files", ("my-special-cv.pdf", pdf_bytes, "application/pdf"))],
        data={"job_title": "Test Review", "redact_school": "true", "redact_company": "true", "redact_dob": "true", "redact_gender": "true"},
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]
    _wait_for_done(client, job_id)

    # 1. Check /storage/jobs returns original_name and reason
    storage_resp = client.get("/storage/jobs")
    assert storage_resp.status_code == 200
    job_record = next(j for j in storage_resp.json()["jobs"] if j["job_id"] == job_id)
    file_item = job_record["files"][0]
    assert file_item["original_name"] == "my-special-cv.pdf"
    assert "reason" in file_item

    # Check single-job storage endpoint /storage/jobs/{job_id}
    single_storage_resp = client.get(f"/storage/jobs/{job_id}")
    assert single_storage_resp.status_code == 200
    single_data = single_storage_resp.json()
    assert single_data["job_id"] == job_id
    assert single_data["files"][0]["original_name"] == "my-special-cv.pdf"

    # 2. Simulate a file that was placed in REVIEW_REQUIRED state
    with store._lock:
        raw_rec = store.get(UUID(job_id))
        raw_rec["files"][0]["status"] = "REVIEW_REQUIRED"
        raw_rec["files"][0]["reason"] = "PDF_SCAN_MANUAL_REVIEW_REQUIRED"
        raw_rec["status"] = "REVIEW_REQUIRED"
        store._save(raw_rec)

    storage_review = client.get("/storage/jobs").json()
    review_job = next(j for j in storage_review["jobs"] if j["job_id"] == job_id)
    assert review_job["files"][0]["status"] == "REVIEW_REQUIRED"
    assert review_job["files"][0]["reason"] == "PDF_SCAN_MANUAL_REVIEW_REQUIRED"

    # 3. Call approve endpoint
    file_id = review_job["files"][0]["file_id"]
    approve_resp = client.post(f"/jobs/{job_id}/files/{file_id}/approve")
    assert approve_resp.status_code == 200
    approved_data = approve_resp.json()
    assert approved_data["status"] == "DONE"
    assert approved_data["output_name"] == f"{file_id}.pdf"
    assert approved_data["reason"] is None

    # Check updated job status
    updated_storage = client.get("/storage/jobs").json()
    updated_job = next(j for j in updated_storage["jobs"] if j["job_id"] == job_id)
    assert updated_job["status"] == "DONE"
    assert updated_job["files"][0]["status"] == "DONE"
