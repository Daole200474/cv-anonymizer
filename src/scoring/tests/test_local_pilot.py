"""Synthetic checks for the offline review page; never read private CVs."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


def runner():
    path = Path(__file__).resolve().parents[1] / "scripts" / "run_local_pilot.py"
    spec = importlib.util.spec_from_file_location("local_pilot", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compact_keeps_negative_and_uncertain_facts():
    module = runner()
    cv = {"years": 0, "scoring_allowed": False, "name": "SQL", "canonical_name": "SQL",
          "evidence_ids": ["e1"], "empty": None, "items": [{"text": "No automation"}]}
    assert module.compact(cv) == {"years": 0, "scoring_allowed": False,
                                  "name": "SQL", "items": [{"text": "No automation"}]}


def test_review_page_escapes_text_and_never_confirms_ai_labels(tmp_path):
    module = runner()
    pair = {"document_id": "synthetic-1", "jd_id": "synthetic-jd", "confirmed": False,
            "requirements": [{"id": "r1", "human_status": "matched",
                              "human_evidence": "</script><img src=x>",
                              "jd_requirement": {"name": "SQL"}}]}
    cvs = {"synthetic-1": {"skills": {"technical_skills": [{"name": "SQL"}]}}}
    results = {"synthetic-1": {"requirement_results": [{"id": "r1", "status": "matched"}]}}
    module.review_html(tmp_path, [pair], cvs, results, {"human_reviewed": False})
    text = (tmp_path / "review.html").read_text(encoding="utf-8")
    assert text.count("</script>") == 1
    assert '<input type="checkbox" data-confirm="0">' in text
    assert '"confirmed": false' in text
    assert "labels-reviewed.json" in text
    assert "&lt;/script&gt;" in text


def test_conclusion_handles_undefined_metrics_and_marks_ai_draft():
    module = runner()
    report = {"pair_count": 1, "overall": {"precision": None, "recall": None,
                                          "f1": None, "fp": 0, "fn": 0},
              "mae": 0, "by_criterion": {},
              "comparisons": [{"document_id": "synthetic-1", "system_score": 0,
                               "human_score": 0, "absolute_error": 0}]}
    text = module.conclusion({"rules": report})
    assert "N/A" in text
    assert "chưa phải độ chính xác" in text
    assert "labels-reviewed.json" in text


def test_judge_uses_only_local_endpoint_and_hides_predictions(monkeypatch):
    module = runner()

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({"message": {"content": '{"s":["M"],"p":["S"]}'}}).encode()

    def request(req, timeout):
        assert req.full_url == "http://127.0.0.1:11434/api/chat"
        assert timeout == 300
        assert "overall_fit_percent" not in req.data.decode()
        return Reply()

    monkeypatch.setattr(module.urllib.request, "urlopen", request)
    result = module.judge({"skills": {"technical_skills": [{"name": "SQL"}]},
                           "overall_fit_percent": 100},
                          {"requirements": [{"id": "sql", "name": "SQL"}]}, "synthetic-model")
    assert result[0]["status"] == "matched"
    assert result[0]["evidence"].startswith("skills.technical_skills")


def test_matched_label_requires_evidence_path(monkeypatch):
    module = runner()

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({"message": {"content": '{"s":["M"],"p":["X"]}'}}).encode()

    monkeypatch.setattr(module.urllib.request, "urlopen", lambda *a, **k: Reply())
    with pytest.raises(ValueError, match="MISSING_AI_EVIDENCE"):
        module.judge({}, {"requirements": [{"id": "sql"}]}, "synthetic-model")


def test_main_restores_cwd_before_windows_temp_cleanup(monkeypatch, tmp_path):
    module = runner()
    original = Path.cwd()
    used = []

    def fake_run(args):
        used.append(Path.cwd())
        assert Path.cwd() != original
        return 0

    monkeypatch.setattr(module, "run", fake_run)
    monkeypatch.setattr("sys.argv", ["pilot", "--output", str(tmp_path / "output")])
    # main sets offline-only flags; keep them isolated to this test.
    monkeypatch.setenv("SCORING_MODEL_LOCAL_ONLY", "1")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    assert module.main() == 0
    assert Path.cwd() == original
    assert not used[0].exists()
