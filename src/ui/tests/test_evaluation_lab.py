from __future__ import annotations

import json
import re
from fastapi.testclient import TestClient

from src.ui import app as ui
from src.ui import llm_evaluator
from src.ui.llm_evaluator import (
    evaluation_result_directory,
    extract_clean_json,
    validate_and_normalize_assessment,
    get_available_samples,
    get_local_evaluation_options,
    list_saved_evaluation_batches,
    load_saved_evaluation_batch,
    get_default_level_rubric,
)


def _authenticated_client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "evaluation-lab.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    response = client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    assert response.status_code == 200
    return client


def test_evaluation_lab_requires_recruiter_session(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "evaluation-lab.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    client = TestClient(ui.app)
    assert client.get("/evaluation-lab", follow_redirects=False).status_code == 303
    assert client.get("/api/evaluation-lab/samples").status_code == 401
    assert client.post("/api/evaluation-lab/evaluate", json={}).status_code == 401


def test_evaluation_lab_page_accessible_to_recruiter(tmp_path, monkeypatch):
    client = _authenticated_client(tmp_path, monkeypatch)
    response = client.get("/evaluation-lab")
    assert response.status_code == 200
    html = response.text
    assert "Phòng Đánh giá và So khớp Hồ sơ" in html
    assert "cvJsonInput" in html
    assert "jdJsonInput" in html
    assert "rubricJsonInput" in html
    assert "cvLocalSelect" in html
    assert "jdLocalSelect" in html
    assert "comparisonRadar" in html
    assert "Kết luận theo Khung Cấp bậc" in html
    assert "getLevelFitConclusion" in html


def test_evaluation_lab_zero_icons_and_zero_arrows(tmp_path, monkeypatch):
    client = _authenticated_client(tmp_path, monkeypatch)
    response = client.get("/evaluation-lab")
    assert response.status_code == 200
    html = response.text

    # Kiểm tra ký tự mũi tên
    arrow_pattern = re.compile(r"[\u2190-\u21FF\u27F0-\u27FF\u2900-\u297F\u2794\u25BA\u25B8\u25BC\u25B2]")
    arrows = arrow_pattern.findall(html)
    assert not arrows, f"Phát hiện ký tự mũi tên trong giao diện: {arrows}"

    # Kiểm tra ký tự emoji
    emoji_pattern = re.compile(r"[\U00010000-\U0010ffff\u2600-\u26FF\u2700-\u27BF]")
    emojis = emoji_pattern.findall(html)
    assert not emojis, f"Phát hiện ký tự emoji trong giao diện: {emojis}"


def test_api_evaluation_lab_samples(tmp_path, monkeypatch):
    monkeypatch.setattr(
        llm_evaluator,
        "get_local_evaluation_options",
        lambda: {"cvs": [], "jds": []},
    )
    client = _authenticated_client(tmp_path, monkeypatch)
    response = client.get("/api/evaluation-lab/samples")
    assert response.status_code == 200
    data = response.json()
    assert "cvs" in data
    assert "jds" in data
    assert "rubric" in data
    assert len(data["cvs"]) > 0
    assert len(data["jds"]) > 0
    assert "levels" in data["rubric"]
    assert "local_options" in data


def test_local_evaluation_options_use_extracted_cv_and_normalized_jd(tmp_path):
    cv_dir = tmp_path / "cv" / "extracted"
    jd_dir = tmp_path / "jd" / "normalized"
    cv_dir.mkdir(parents=True)
    jd_dir.mkdir(parents=True)
    (cv_dir / "candidate.json").write_text(json.dumps({
        "document_id": "candidate-001",
        "candidate_profile": {"target_role": {"value": "QA Engineer"}},
    }), encoding="utf-8")
    (jd_dir / "qa.json").write_text(json.dumps({
        "jd_id": "jd-qa",
        "job_profile": {"title": "Quality Assurance Engineer", "role": "QA Engineer", "target_level": None},
        "requirements": [{"id": "skill-1", "criterion": "skills", "priority": "required", "name": "Testing"}],
        "responsibilities": [],
        "weights": {"skills": 0.3, "tools": 0.25, "experience": 0.2, "projects": 0.1, "education_certifications": 0.1, "languages": 0.05},
        "scoring_policy": {}, "uncertain_fields": [], "source": {"type": "synthetic", "parser": "test", "confidence": 1.0},
    }), encoding="utf-8")

    options = get_local_evaluation_options(cv_dir=cv_dir, jd_dir=jd_dir)

    assert options["cvs"][0]["document_id"] == "candidate-001"
    assert options["cvs"][0]["role"] == "QA Engineer"
    assert options["jds"][0]["role"] == "QA Engineer"


def test_saved_evaluation_history_lists_and_loads_local_batch(tmp_path, monkeypatch):
    monkeypatch.setenv("CV_ANONYMIZER_EVALUATION_RESULTS_DIR", str(tmp_path))
    batch_id = "batch-20261113-abcd1234"
    payload = {
        "batch_id": batch_id,
        "created_at": "2026-11-13T00:00:00+00:00",
        "status": "COMPLETED",
        "jd": {"role": "Web Tester", "title": "Tester"},
        "total_cv_count": 1,
        "processed_cv_count": 1,
        "success_count": 1,
        "error_count": 0,
        "records": [],
    }
    path = evaluation_result_directory() / f"{batch_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")

    summaries = list_saved_evaluation_batches()

    assert summaries[0]["batch_id"] == batch_id
    assert load_saved_evaluation_batch(batch_id)["jd"]["role"] == "Web Tester"


def test_api_evaluation_lab_evaluate_mock(tmp_path, monkeypatch):
    client = _authenticated_client(tmp_path, monkeypatch)
    samples = get_available_samples(include_local=False)
    cv_sample = list(samples["cvs"].values())[0]
    jd_sample = list(samples["jds"].values())[0]
    rubric_sample = samples["rubric"]

    payload = {
        "cv_data": cv_sample,
        "jd_data": jd_sample,
        "rubric_data": rubric_sample,
        "selected_providers": ["gemini", "openai", "claude"],
        "provider_configs": {
            "gemini": {"model": "gemini-2.0-flash", "api_key": ""},
            "openai": {"model": "gpt-4o-mini", "api_key": ""},
            "claude": {"model": "claude-3-5-haiku-20241022", "api_key": ""},
        },
        "use_mock": True,
    }

    response = client.post("/api/evaluation-lab/evaluate", json=payload)
    assert response.status_code == 200
    res_data = response.json()
    assert "results" in res_data
    results = res_data["results"]
    assert "gemini" in results
    assert "openai" in results
    assert "claude" in results

    for p in ["gemini", "openai", "claude"]:
        p_res = results[p]
        assert p_res["status"] == "SUCCESS"
        assert p_res["is_mock"] is True
        assessment = p_res["assessment"]
        assert "candidate_level" in assessment
        assert "jd_level" in assessment
        assert "overall_fit_percent" in assessment
        assert "level_fit_percent" in assessment
        assert "axis_scores" in assessment
        assert "evidence" in assessment
        assert "gaps" in assessment
        assert "interview_questions" in assessment


def test_json_clean_extractor():
    raw_markdown = """```json
    {
      "candidate_level": {"level": "MIDDLE", "confidence": 0.9},
      "overall_fit_percent": 85.0
    }
    ```"""
    data = extract_clean_json(raw_markdown)
    assert data["candidate_level"]["level"] == "MIDDLE"
    assert data["overall_fit_percent"] == 85.0


def test_validate_and_normalize_assessment():
    raw_data = {
        "candidate_level": {
            "level": "senior",
            "confidence": 0.95,
            "rationale": "5 năm kinh nghiệm",
            "evidence": ["Đã dẫn dắt team"],
        },
        "jd_level": {"level": "junior"},
        "overall_fit_percent": 90,
        "level_fit_percent": 95,
        "axis_scores": {
            "skills": 90,
            "tools": 85,
            "experience": "80",
            "education": 90,
            "certifications": None,
            "languages": None,
        },
    }
    normalized = validate_and_normalize_assessment(raw_data)
    assert normalized["candidate_level"]["level"] == "SENIOR"
    assert normalized["axis_scores"]["experience"] == 80.0
    assert "projects" not in normalized["axis_scores"]
    assert normalized["axis_scores"]["certifications"] is None


def test_candidate_level_framework_values():
    rubric = get_default_level_rubric()
    assert rubric["rubric_id"] == "CANDIDATE_LEVEL_FRAMEWORK"

    levels_by_id = {lvl["level_id"]: lvl for lvl in rubric["ranking_levels"]}

    # 1. Kiem tra dai diem tieng Anh
    fresher_lang = levels_by_id["L0_FRESHER"]["cv_scorable_criteria"]["language_certificate"]
    assert fresher_lang["ielts_min"] == 3.0 and fresher_lang["ielts_max"] == 4.0
    assert fresher_lang["toeic_min"] == 225 and fresher_lang["toeic_max"] == 405

    junior_lang = levels_by_id["L1_JUNIOR"]["cv_scorable_criteria"]["language_certificate"]
    assert junior_lang["ielts_min"] == 4.0 and junior_lang["ielts_max"] == 5.0
    assert junior_lang["toeic_min"] == 405 and junior_lang["toeic_max"] == 600

    inter_lang = levels_by_id["L1_INTERMEDIATE"]["cv_scorable_criteria"]["language_certificate"]
    assert inter_lang["ielts_min"] == 5.0 and inter_lang["ielts_max"] == 6.0
    assert inter_lang["toeic_min"] == 600 and inter_lang["toeic_max"] == 750

    senior_lang = levels_by_id["L2_SENIOR"]["cv_scorable_criteria"]["language_certificate"]
    assert senior_lang["ielts_min"] == 6.0 and senior_lang["ielts_max"] == 6.5
    assert senior_lang["toeic_min"] == 750 and senior_lang["toeic_max"] == 850

    leader_lang = levels_by_id["L3_LEADER"]["cv_scorable_criteria"]["language_certificate"]
    assert leader_lang["ielts_min"] == 6.5 and leader_lang["ielts_max"] == 7.0

    manager_lang = levels_by_id["L4_MANAGER"]["cv_scorable_criteria"]["language_certificate"]
    assert manager_lang["ielts_min"] == 7.5 and manager_lang["ielts_max"] == 8.0

    # 2. Kiem tra Leader team_size va projects
    assert levels_by_id["L3_LEADER"]["cv_scorable_criteria"]["min_team_size"] == 20
    assert levels_by_id["L3_LEADER"]["cv_scorable_criteria"]["min_projects_completed"] == 0

    # 3. Kiem tra Manager va Head min_team_size la None
    assert levels_by_id["L4_MANAGER"]["cv_scorable_criteria"]["min_team_size"] is None
    assert levels_by_id["L5_HEAD"]["cv_scorable_criteria"]["min_team_size"] is None

    # 4. Kiem tra duong dan team_size va cong thuc thoi gian
    rules = rubric["rubric_metadata"]["cv_derivation_rules"]
    assert rules["team_size_rule"]["cv_source_fields"] == [
        "projects[].team_size",
        "projects[].role",
    ]
    assert "+ 1" not in rules["project_count_and_scale_rule"]["duration_calculation"]
