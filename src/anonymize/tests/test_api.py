from __future__ import annotations

import io
import time
from pathlib import Path
from uuid import UUID
import zipfile

import pymupdf
from fastapi.testclient import TestClient

from cv_privacy_processor.api import JobStore, create_app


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
