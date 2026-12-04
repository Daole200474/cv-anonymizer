"""Synthetic regressions for technical evidence in job duties."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.parser import GeminiJDParser, normalize_jd_text  # noqa: E402
from test_jd_diversity import parse, req  # noqa: E402


def test_duty_stack_survives_as_independent_scoreable_criteria():
    source = """Mô tả công việc
Develop Microservices using Golang (Fiber v2, sqlx, Clean Architecture).
Build RESTful API; integrate WebSocket/MQTT and RabbitMQ/Kafka.
Store data in PostgreSQL and Redis; use công cụ AI hỗ trợ lập trình.
Yêu cầu
Use Git.
Quyền lợi
Free Docker training and Kafka workshops.
"""
    result = parse(source, [req("Git", "tools")])
    names = {r["canonical_name"] for r in result["requirements"]}
    assert {"Go", "Fiber", "sqlx", "Microservices", "Clean Architecture", "RESTful API",
            "WebSocket", "MQTT", "RabbitMQ", "Kafka", "PostgreSQL", "Redis",
            "AI Programming Assistant", "Git"} <= names
    assert "Docker" not in names  # benefits must never create matching criteria
    assert len(names) == len(result["requirements"])
    assert len(result["responsibilities"]) == 3
    assert result["review_requirements"] == []


def test_explicit_preference_and_or_choice_win_over_duty_mentions():
    result = parse("Responsibilities\nUse Golang and Redis.\nRequirements\n"
                   "Use MySQL or PostgreSQL.\nPreferred\nGolang.\nRedis.", [
        req("Golang", "skills", priority="preferred", source_quote="Golang."),
        req("Redis", "tools", id="redis", priority="preferred", source_quote="Redis."),
        req("Database", "tools", id="db", alternatives=["MySQL", "PostgreSQL"],
            minimum_matches=1, source_quote="Use MySQL or PostgreSQL."),
    ])
    assert len(result["requirements"]) == 3
    assert all(r["priority"] == "preferred" for r in result["requirements"] if not r["alternatives"])


def test_a_duty_or_group_is_not_recovered_as_two_mandatory_products():
    result = parse("Responsibilities\nUse MySQL or PostgreSQL.\nRequirements\nUse Git.")
    choices = [r for r in result["requirements"] if r["alternatives"]]
    assert len(choices) == 1
    assert set(choices[0]["alternatives"]) == {"MySQL", "PostgreSQL"}
    assert choices[0]["minimum_matches"] == 1
    assert len(result["requirements"]) == 1


def test_negated_technology_and_generic_collaboration_do_not_create_criteria():
    result = parse("Responsibilities\nCollaborate with teammates.\nDo not use Kafka.\n"
                   "Requirements\nUse Git.")
    assert result["requirements"] == []


def test_fallback_does_not_flatten_compound_choices_or_read_go_as_a_verb():
    result = parse("Responsibilities\nBuild using Go and Fiber or sqlx.\n"
                   "Help users go through workflows.\nRequirements\nUse Git.")
    assert result["requirements"] == []  # mixed AND/OR is handled by the model, not guessed


def test_functional_requirements_and_regression_analysis_do_not_imply_testing():
    result = parse("Responsibilities\nAnalyze functional requirements and regression analysis.\nRequirements\nUse Git.")
    assert not any("Testing" in r["canonical_name"] for r in result["requirements"])


def test_provider_extracts_open_vocabulary_duties_instead_of_using_only_catalog(monkeypatch):
    calls = []
    def generate(self, prompt, response_schema=None):
        calls.append(prompt)
        if "job_profile" in response_schema.get("properties", {}):
            return {"job_profile": {"title": "Synthetic Engineer", "role": "Backend Developer", "target_level": None},
                    "responsibilities": ["Build workflows using Temporal."]}
        duty = "DUTY EXTRACTION MODE" in prompt
        return {key: {"disposition": "extracted", "requirements": [
            {"criterion": "tools", "priority": "required", "name": "Temporal" if duty else "Git"}],
            "review_requirements": [], "reason": ""} for key in response_schema["required"]}
    monkeypatch.setattr(GeminiJDParser, "_generate", generate)
    result = GeminiJDParser(api_key="synthetic").parse(
        "Responsibilities\nBuild workflows using Temporal.\nRequirements\nUse Git.")
    assert {r["name"] for r in result["requirements"]} == {"Temporal", "Git"}
    assert len(calls) == 3
    assert result["source"]["qualification_ledger"]["processed"] == 1
    assert result["source"]["duty_ledger"]["processed"] == 1
    normalized = normalize_jd_text(
        "Responsibilities\nBuild workflows using Temporal.\nRequirements\nUse Git.",
        parser=GeminiJDParser(api_key="synthetic"),
    )
    assert {r["canonical_name"] for r in normalized["requirements"]} == {"Temporal", "Git"}
