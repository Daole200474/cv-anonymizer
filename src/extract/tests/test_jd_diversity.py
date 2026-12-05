"""Synthetic regressions for diverse source formats and scoring safety."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.parser import MockJDParser, normalize_jd_text, sanitize_jd_text_for_llm  # noqa: E402
from jd_extraction.repairs import repair_source_priorities  # noqa: E402


def parse(text, requirements=None, review=None):
    payload = {
        "jd_id": "synthetic-diversity",
        "job_profile": {"title": "Software Engineer", "role": None, "target_level": None},
        "requirements": requirements or [], "review_requirements": review or [],
        "responsibilities": [], "uncertain_fields": [], "weights": {},
        "scoring_policy": {}, "source": {},
    }
    return normalize_jd_text(text, parser=MockJDParser(payload))


def req(name, criterion="skills", **extra):
    return {"id": "source-item", "name": name, "criterion": criterion,
            "priority": "required", **extra}


def test_markdown_preferred_heading_does_not_leak_required_priority():
    result = parse("Requirements\n**Nice-to-Haves:**\n- Automated testing and CI/CD pipelines.")
    assert result["requirements"]
    assert all(item["priority"] == "preferred" for item in result["requirements"])


def test_bold_benefit_section_is_removed_and_requirements_resume():
    sanitized = sanitize_jd_text_for_llm(
        "**Benefits:**\nPrivate insurance and free lunches.\n**Requirements:**\nPython skills.")
    assert "insurance" not in sanitized
    assert "Python skills" in sanitized


def test_backend_api_and_performance_do_not_imply_testing_skills():
    result = parse("Requirements\n- RESTful API development and performance optimization.")
    names = [item["name"] for item in result["requirements"]]
    assert "REST APIs" in names
    assert not any("Testing" in name for name in names)


def test_recovery_does_not_duplicate_restful_api_or_translated_test_case():
    result = parse("Requirements\n- RESTful API development.\n- Viết Test Case.", [
        req("RESTful API"), req("Viết Test Case", id="cases"),
    ])
    assert len(result["requirements"]) == 2


@pytest.mark.parametrize("level", [None, "A2", "C1"])
def test_qualitative_english_cannot_acquire_a_guessed_cefr_level(level):
    result = parse("Requirements\n- Basic English for technical documentation.", [
        req("English", "languages", language="English", minimum_cefr=level),
    ])
    language = next(item for item in result["requirements"] if item["criterion"] == "languages")
    assert language["minimum_cefr"] is None
    assert language["minimum_score"] is None
    assert not any("Basic English" in item["text"] for item in result.get("review_requirements", []))


@pytest.mark.parametrize("text,fields,expected", [
    ("English B2", {"minimum_cefr": "B2"}, {"minimum_cefr": "B2"}),
    ("English TOEIC at least 760", {"score_type": "TOEIC", "minimum_score": 760},
     {"score_type": "TOEIC", "minimum_score": 760}),
    ("English TOEIC at least 760", {"score_type": "TOEIC", "minimum_score": 900},
     {"score_type": "TOEIC", "minimum_score": 760}),
])
def test_language_thresholds_are_preserved_or_recovered_from_source(text, fields, expected):
    result = parse("Requirements\n- " + text, [req("English", "languages", language="English", **fields)])
    language = next(item for item in result["requirements"] if item["criterion"] == "languages")
    assert all(language[key] == value for key, value in expected.items())


def test_additional_requirements_use_literal_quote_to_correct_priority():
    quote = "Knowledge of automated testing is required."
    result = parse("Yêu cầu khác\n- " + quote, [
        req("Automated testing", source_quote=quote, priority="preferred"),
    ])
    assert result["requirements"][0]["priority"] == "required"
    assert result["requirements"][0]["source_quote"]


def test_invented_quote_does_not_override_priority():
    item = req("Rust", priority="preferred", source_quote="Invented Rust requirement.")
    payload = {"requirements": [item]}
    repair_source_priorities(payload, [("required", "Python is required.")])
    assert item["priority"] == "preferred"
    assert "source_quote" not in item


def test_recommendation_and_student_status_are_review_not_completed_credentials():
    student = "Current undergraduate students in engineering."
    letter = "Official university recommendation letter is mandatory."
    result = parse("Requirements\n- " + student + "\n- " + letter, [
        req("Bachelor degree", "education", degree="Bachelor", source_quote=student),
        req("Recommendation letter", "certifications", id="letter", source_quote=letter),
    ])
    assert not any(item["criterion"] in {"education", "certifications"}
                   for item in result["requirements"])
    assert {item["text"] for item in result.get("review_requirements", [])} == {student, letter}


def test_internship_commitment_is_not_previous_work_experience():
    quote = "Commitment: full-time internship duration 6 months."
    result = parse("Requirements\n- " + quote, [
        req("Commitment duration", "experience", minimum_years=0.5, source_quote=quote),
    ])
    assert not any(item["criterion"] == "experience" for item in result["requirements"])
    assert any(note.get("reason_code") in {"LOGISTICS_NOT_WORK_EXPERIENCE", "UNSUPPORTED_REQUIREMENT_SOURCE"}
               for note in result["uncertain_fields"])


def test_source_priority_repair_does_not_change_explicit_local_preference():
    quote = "Docker is a plus."
    result = parse("Requirements\n- " + quote, [req("Docker", "tools", source_quote=quote, priority="preferred")])
    assert result["requirements"][0]["priority"] == "preferred"


def test_multiple_languages_on_one_line_do_not_share_each_others_levels():
    result = parse("Requirements\n- English B2, Japanese N3.", [
        req("English", "languages", language="English", minimum_cefr="N3"),
        req("Japanese", "languages", id="jp", language="Japanese", minimum_cefr="B2"),
    ])
    actual = {item["language"]: item["minimum_cefr"] for item in result["requirements"]
              if item["criterion"] == "languages"}
    assert next(r for r in result["requirements"] if r["language"] == "Japanese")["language_level"] == {"system":"JLPT", "value":"N3"}
    assert actual == {"English": "B2", "Japanese": None}


def test_quoted_technical_duty_stays_out_of_requirements():
    duty = "Implement the server endpoints using Rust."
    result = parse("Responsibilities\n- " + duty + "\nRequirements\n- Python.", [
        req("Rust", source_quote=duty),
    ])
    assert not any(item["name"] == "Rust" for item in result["requirements"])
    assert any(note.get("reason_code") == "UNSUPPORTED_REQUIREMENT_SOURCE"
                   for note in result["uncertain_fields"])


def test_explicit_or_recovers_missing_minimum_count_from_verified_source_only():
    quote = "Experience with MySQL or PostgreSQL."
    result = parse("Requirements\n- " + quote, [
        req("SQL database", "tools", alternatives=["MySQL", "PostgreSQL"],
            source_quote=quote, minimum_matches=None),
    ])
    assert result["requirements"][0]["minimum_matches"] == 1


def test_group_without_a_source_count_is_preserved_for_review():
    quote = "Familiarity with software architecture patterns."
    result = parse("Requirements\n- " + quote, [
        req("Patterns", alternatives=["MVC", "MVVM"], source_quote=quote),
    ])
    assert not result["requirements"]
    assert result.get("review_requirements", [])[0]["text"] == quote


def test_freeform_qualification_without_headings_can_use_verified_source():
    quote = "Python programming skills are required."
    result = parse(quote, [req("Python", source_quote=quote)])
    assert result["requirements"][0]["name"] == "Python"


def test_provider_request_requires_source_quotes_in_structured_output(monkeypatch):
    import json
    from jd_extraction.parser import GeminiJDParser
    captured = []
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}).encode()
    def urlopen(request, **kwargs):
        captured.append(json.loads(request.data))
        return Response()
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    GeminiJDParser(api_key="synthetic-key", audit=False).parse("Requirements\nPython.")
    schema = captured[0]["generationConfig"]["responseJsonSchema"]
    for name in ("requirement", "reviewRequirement"):
        assert "source_quote" in schema["$defs"][name]["required"]


@pytest.mark.parametrize("heading", ["**What we need from you:**", "Must-have:", "Your profile", "Who you are"])
def test_candidate_subheading_preserves_verified_qualification(heading):
    quote = "Python development skills are required."
    result = parse("Your skills and experience\n" + heading + "\n- " + quote, [
        req("Python", source_quote=quote),
    ])
    assert any(item["name"] == "Python" for item in result["requirements"])


def test_good_to_have_heading_marks_recovered_skills_preferred():
    result = parse("Must-have:\n- Python.\nGood to Have\n- CI/CD.")
    assert any(item["name"] == "CI/CD" and item["priority"] == "preferred"
               for item in result["requirements"])


def test_backend_distributed_architecture_does_not_imply_distributed_testing():
    result = parse("Requirements\n- Distributed systems design and microservices architecture.")
    assert not any(item["name"] == "Distributed Systems Testing" for item in result["requirements"])


def test_conditional_degree_and_certificate_remain_one_eligibility_review_item():
    quote = "Bachelor in IT or another major with ISTQB certification."
    result = parse("Requirements\n- " + quote, [
        req("Bachelor degree", "education", degree="Bachelor", source_quote=quote),
        req("ISTQB", "certifications", id="cert", source_quote=quote),
    ])
    assert not result["requirements"]
    assert [item["text"] for item in result.get("review_requirements", [])] == [quote]


def test_final_year_student_alternative_does_not_require_completed_degree():
    quote = "Bachelor degree (final-year students are welcome)."
    result = parse("Requirements\n- " + quote, [
        req("Bachelor degree", "education", degree="Bachelor", source_quote="Bachelor degree"),
    ])
    assert not result["requirements"]
    assert "final-year students" in result.get("review_requirements", [])[0]["text"]


def test_same_or_group_is_not_duplicated_once_per_alternative():
    quote = "Use Kotlin or Swift."
    result = parse("Requirements\n- " + quote, [
        req("Kotlin", alternatives=["Kotlin", "Swift"], minimum_matches=1, source_quote=quote),
        req("Swift", id="second", alternatives=["Swift", "Kotlin"], minimum_matches=1, source_quote=quote),
    ])
    assert len(result["requirements"]) == 1


@pytest.mark.parametrize("audit,expected_calls", [(True, 2), (False, 1)])
def test_provider_audits_source_coverage_unless_explicitly_disabled(monkeypatch, audit, expected_calls):
    from jd_extraction.parser import GeminiJDParser
    prompts = []
    def generate(self, prompt, response_schema=None):
        prompts.append(prompt)
        if response_schema and "job_profile" in response_schema.get("properties", {}):
            return {"job_profile": {"title": "Synthetic Engineer", "role": None, "target_level": None}, "responsibilities": []}
        if response_schema:
            return {key: {"disposition": "extracted", "requirements": [
                {"criterion": "skills", "priority": "required", "name": "Rust"},
                {"criterion": "skills", "priority": "required", "name": "SQL"}],
                "review_requirements": [], "reason": ""}
                for key in response_schema["required"]}
        return {"jd_id": "synthetic", "source": {}, "requirements": []}
    monkeypatch.setattr(GeminiJDParser, "_generate", generate)
    result = GeminiJDParser(api_key="synthetic", audit=audit).parse("Requirements\nRust and SQL.")
    assert len(prompts) == expected_calls
    assert result["source"]["quality_audit"] is audit
    if audit:
        assert "QUALIFICATION UNITS" in prompts[-1]
        assert "Rust and SQL" in prompts[-1]


@pytest.mark.parametrize("quote", ["Preferably with knowledge of Rust.", "React (plus Vue and Angular)."])
def test_inline_preference_marker_is_not_overridden_by_required_section(quote):
    result = parse("Requirements\n- " + quote, [
        req("Rust", source_quote=quote, priority="preferred"),
    ])
    assert result["requirements"][0]["priority"] == "preferred"


def test_zero_years_is_not_a_substitute_for_an_unbounded_experience_statement():
    quote = "Experience building scalable systems."
    result = parse("Requirements\n- " + quote, [
        req("Scalable systems experience", "experience", minimum_years=0, source_quote=quote),
    ])
    assert not any(item["criterion"] == "experience" for item in result["requirements"])
    assert any("Scalable" in item["text"] for item in result.get("review_requirements", []))


def test_explicit_zero_year_entry_requirement_remains_valid():
    quote = "0 years of experience required."
    result = parse("Requirements\n- " + quote, [
        req("Entry level experience", "experience", minimum_years=0, source_quote=quote),
    ])
    assert result["requirements"][0]["minimum_years"] == 0
