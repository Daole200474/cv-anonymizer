"""Synthetic AI-tool source coverage, without real CVs or provider calls."""
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cv_extraction.contract.schema import normalize_payload, validate_payload  # noqa: E402
from cv_extraction.stages.stage_02_gemini_enrichment.ai_tools import recover_ai_tools  # noqa: E402
from cv_extraction.stages.stage_02_gemini_enrichment import enricher  # noqa: E402


def baseline():
    return normalize_payload({"document_id": "synthetic-ai", "skills": {}},
                             document_id="synthetic-ai", anonymized_input=True)


@pytest.mark.parametrize("source,names,coding", [
    ("Skills: Chat GPT, Google Gemini, GitHub Copilot.", {"ChatGPT", "Gemini", "GitHub Copilot"}, False),
    ("Used ChatGPT to generate code and debug Python services.", {"ChatGPT"}, True),
    ("AI tools: Cursor IDE and Claude Code.", {"Cursor", "Claude Code"}, False),
    ("Biết sử dụng công cụ AI để tổng hợp tài liệu.", {"AI Tools"}, False),
    ("Sử dụng AI hỗ trợ lập trình.", set(), True),
])
def test_explicit_ai_usage_survives_an_omitted_model_tool_list(source, names, coding):
    result = recover_ai_tools(baseline(), source)
    assert names <= {row["canonical_name"] for row in result["skills"]["tools"]}
    assert ("AI-assisted Coding" in {row["canonical_name"] for row in result["skills"]["technical_skills"]}) is coding
    assert validate_payload(result, source) == []


@pytest.mark.parametrize("source", [
    "Studied AI and Machine Learning.",
    "Used AI and machine learning for image classification.",
    "No experience with ChatGPT, Gemini and Cursor.",
    "Chưa sử dụng GitHub Copilot.",
    "Plan to learn ChatGPT and Gemini next year.",
    "VS Code, SQL cursor queries.",
])
def test_theory_negation_future_goals_and_editors_do_not_invent_ai_usage(source):
    result = recover_ai_tools(baseline(), source)
    assert result["skills"]["tools"] == []
    assert result["skills"]["technical_skills"] == []


def test_recovery_does_not_duplicate_a_normalized_ai_product():
    payload = baseline()
    payload["skills"]["tools"] = [{"name": "Chat GPT", "canonical_name": "Chat GPT"}]
    result = recover_ai_tools(normalize_payload(payload, document_id="synthetic-ai"), "Skills: Chat GPT.")
    assert len(result["skills"]["tools"]) == 1
    assert result["skills"]["tools"][0]["canonical_name"] == "ChatGPT"


def test_real_enrichment_boundary_recovers_and_links_model_omissions(monkeypatch):
    source = "Used ChatGPT to generate code."
    evidence = {"evidence_lines": [{"id": "e-ai", "page": 1, "section": "experience",
                                  "text": source, "bbox": [10, 20, 100, 35]}]}
    response = {"candidates": [{"content": {"parts": [{"text": json.dumps({"skills": {
        "tools": [], "technical_skills": [], "languages": []}})}]}}]}
    def urlopen(request, timeout):
        prompt = json.loads(request.data)["contents"][0]["parts"][0]["text"]
        assert "Preserve explicit AI tool usage" in prompt
        return io.BytesIO(json.dumps(response).encode())
    monkeypatch.setattr(enricher, "get_global_rotator", lambda: SimpleNamespace(
        has_keys=lambda: True, total_keys=1, get_current_key=lambda: "synthetic-key"))
    monkeypatch.setattr(enricher.urllib.request, "urlopen", urlopen)
    result = enricher.enrich_payload(baseline(), source, deterministic_evidence=evidence)
    assert result["extraction_metadata"]["llm_enriched"] is True
    for group in ("tools", "technical_skills"):
        assert result["skills"][group][0]["evidence_ids"] == ["e-ai"]
    assert result["evidence"][0]["text"] == source
