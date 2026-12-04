import json
import urllib.error

import pytest

from src.scoring.scripts.run_gemini_threshold_pilot import (
    BoundedGemini, authorized_key, normalize_reply, save, validate_labels,
)


def budget(path, used=0):
    save(path / "api-budget.json", {"limit": 20, "requests_attempted": used, "generate_attempted": 0})


def test_success_is_cached_and_key_is_never_in_the_artifact(tmp_path, monkeypatch):
    budget(tmp_path)
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({"candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": '{"ok":true}'}]}}]}).encode()

    def request(req, timeout):
        calls.append(req)
        assert req.full_url.startswith("https://generativelanguage.googleapis.com/")
        assert "synthetic-key" not in req.full_url
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", request)
    api = BoundedGemini(tmp_path, "gemini-test", "synthetic-key")
    assert api.generate("one", "synthetic prompt", {}) == {"ok": True}
    assert api.generate("one", "synthetic prompt", {}) == {"ok": True}
    assert len(calls) == 1
    assert "synthetic-key" not in (tmp_path / "cache/one.json").read_text(encoding="utf-8")


def test_quota_failure_is_counted_and_is_not_retried(tmp_path, monkeypatch):
    budget(tmp_path, 19)
    calls = []

    def request(req, timeout):
        calls.append(req)
        raise urllib.error.HTTPError(req.full_url, 429, "quota", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", request)
    api = BoundedGemini(tmp_path, "gemini-test", "synthetic-key")
    with pytest.raises(RuntimeError, match="without retry"):
        api.generate("one", "prompt", {})
    with pytest.raises(RuntimeError, match="exhausted"):
        api.generate("two", "prompt", {})
    assert len(calls) == 1
    assert json.loads((tmp_path / "api-budget.json").read_text())["requests_attempted"] == 20


def test_authorized_loader_does_not_load_other_environment_variables(tmp_path, monkeypatch):
    monkeypatch.delenv("OTHER_SYNTHETIC_SECRET", raising=False)
    path = tmp_path / "synthetic.env"
    path.write_text('OTHER_SYNTHETIC_SECRET=unused\nLLM_API_KEYS="first,second"\n', encoding="utf-8")
    assert authorized_key(path) == "first"
    import os
    assert "OTHER_SYNTHETIC_SECRET" not in os.environ


def test_a_positive_draft_needs_a_real_field_and_literal_quote():
    cases = [{"id": "one"}]
    evidence = [{"path": "skills[0]", "text": "Wrote SQL queries"}]
    reply = {"labels": [{"id": "one", "status": "M", "evidence_indexes": [0], "evidence_quote": "SQL queries"}]}
    assert validate_labels(reply, cases, evidence)["one"]["human_confirmed"] is False
    reply["labels"][0]["evidence_quote"] = "automated browser tests"
    with pytest.raises(ValueError, match="literal"):
        validate_labels(reply, cases, evidence)
    preserved = validate_labels(reply, cases, evidence, strict=False)["one"]
    assert preserved["status"] == "M"
    assert preserved["annotation_valid"] is False
    assert preserved["human_confirmed"] is False


def test_normalization_must_reference_a_real_source_unit():
    jobs = [{"jd_id": "j", "source_units": [{"id": "q-001", "section": "qualification", "priority_hint": "preferred"}]}]
    reply = {"jobs": [{"jd_id": "j", "requirements": [{"name": "SQL Querying", "criterion": "skills",
                                                         "source_unit_ids": ["q-001"]}], "excluded_unit_ids": []}]}
    result = normalize_reply(reply, jobs)["j"]
    assert result["human_confirmed"] is False
    assert result["requirements"][0]["priority"] == "preferred"
    reply["jobs"][0]["requirements"][0]["source_unit_ids"] = ["invented"]
    with pytest.raises(ValueError, match="provenance"):
        normalize_reply(reply, jobs)
