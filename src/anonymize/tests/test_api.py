from __future__ import annotations

import io
import hashlib
import subprocess
import time
from pathlib import Path
from uuid import UUID, uuid4
import zipfile

import pymupdf
from fastapi.testclient import TestClient

from cv_privacy_processor.api import JobStore, create_app
from cv_privacy_processor.policy import Policy


def _synthetic_pdf() -> bytes:
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "Email: candidate@example.test\nSkills: Python")
    payload = document.tobytes()
    document.close()
    return payload


def _wait_for_done(client: TestClient, job_id: str) -> dict:
    for _ in range(100):
        response = client.get(f"/jobs/{job_id}")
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

    monkeypatch.setattr("cv_privacy_processor.api.convert_docx_to_pdf", fake_conversion)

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
    finished = _wait_for_done(client, job_id)
    file_id = finished["files"][0]["file_id"]
    output_path = runtime / "anonymized" / job_id / f"{file_id}.pdf"
    checksum = hashlib.sha256(output_path.read_bytes()).hexdigest()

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

    monkeypatch.setattr("cv_privacy_processor.api.subprocess.run", fake_run)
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
