"""JD v2 source boundaries and compatibility; synthetic inputs, no network."""
from copy import deepcopy

import pytest

from jd_extraction.parser import JDValidationError, jd_is_publishable, validate_jd, sanitize_jd_text_for_llm
from jd_extraction.v2 import finalize_v2
from test_jd_diversity import parse, req
from test_jd_contract import jd


@pytest.mark.parametrize("suffix", ["", "#", " ###"])
@pytest.mark.parametrize("preferred_heading", ["Ưu tiên (yêu cầu không bắt buộc):", "Yêu cầu không bắt buộc:"])
def test_job_board_headings_preserve_required_and_preferred_requirements(suffix, preferred_heading):
    source = (
        "Backend Developer\nGiới thiệu công ty#\nCông ty phát triển phần mềm.\n"
        f"Yêu cầu ứng viên{suffix}\n"
        "Có ít nhất 3 năm làm việc thực tế với Backend.\n"
        "Thành thạo Python và FastAPI.\n"
        f"{preferred_heading}\nCó kiến thức về Kubernetes.\n"
        "Chính sách đãi ngộ#\nThưởng theo năng suất."
    )
    sanitized = sanitize_jd_text_for_llm(source)
    assert "Thành thạo Python và FastAPI." in sanitized
    assert "Thưởng theo năng suất." not in sanitized
    result = parse(source, [
        req("Python", id="python", source_quote="Thành thạo Python và FastAPI."),
        req("FastAPI", id="fastapi", source_quote="Thành thạo Python và FastAPI."),
        req("Kubernetes", id="kubernetes", source_quote="Có kiến thức về Kubernetes."),
    ])
    named = {row["canonical_name"]: row["priority"] for row in result["requirements"] if row.get("canonical_name")}
    assert named["Python"] == named["FastAPI"] == "required"
    assert named["Kubernetes"] == "preferred"
    assert any(row["criterion"] == "experience" and row["minimum_years"] == 3
               and row["priority"] == "required" for row in result["requirements"])


@pytest.mark.parametrize("quote,years,scope", [
    ("Có từ 3 năm kinh nghiệm, trong đó có kinh nghiệm làm dự án BANK/tài chính/thanh toán", 3, "overall"),
    ("Có tối thiểu 18 tháng kinh nghiệm Backend.", 1.5, "evidence_scoped"),
    ("At least 3 years of experience.", 3, "overall"),
    ("3+ years of experience in Backend.", 3, "evidence_scoped"),
])
def test_explicit_single_duration_survives_model_omission(quote, years, scope):
    result = parse("Yêu cầu\n" + quote + "\nBiết Python.")
    rows = [row for row in result["requirements"] if row["criterion"] == "experience"]
    assert len(rows) == 1
    assert rows[0]["minimum_years"] == years
    assert rows[0]["experience_scope"] == scope
    assert rows[0]["source_quote"] == quote
    assert rows[0]["domain"] != "BANK/tài chính/thanh toán"


@pytest.mark.parametrize("heading,priority", [
    ("Yêu cầu ứng viên#", "required"),
    ("Ưu tiên (yêu cầu không bắt buộc):", "preferred"),
])
@pytest.mark.parametrize("quote,years", [
    ("Có ít nhất 3 năm làm việc thực tế với Backend.", 3),
    ("Có tối thiểu 18 tháng làm việc trong Backend.", 1.5),
    ("Có ít nhất 3 năm kinh nghiệm làm việc thực tế với Backend.", 3),
    ("Có từ 2 đến 4 năm làm việc thực tế với Backend.", 2),
])
def test_work_duration_survives_missing_model_experience(heading, priority, quote, years):
    result = parse(heading + "\n" + quote)
    rows = [row for row in result["requirements"] if row["criterion"] == "experience"]
    assert len(rows) == 1
    assert rows[0]["minimum_years"] == years
    assert rows[0]["domain"] == "Backend"
    assert rows[0]["experience_scope"] == "evidence_scoped"
    assert rows[0]["priority"] == priority
    assert rows[0]["source_quote"] == quote


@pytest.mark.parametrize("quote", [
    "Tối đa 3 năm làm việc thực tế với Backend.",
    "Không yêu cầu 3 năm làm việc thực tế với Backend.",
    "Cam kết 3 năm làm việc thực tế với Backend.",
    "Có khả năng làm việc thực tế với Backend.",
    "Có ít nhất 3 năm làm việc thực tế với Backend hoặc Frontend.",
])
def test_work_duration_does_not_invent_minimum_or_choose_between_domains(quote):
    result = parse("Yêu cầu ứng viên#\n" + quote)
    assert not any(row["criterion"] == "experience" for row in result["requirements"])


@pytest.mark.parametrize("quote", ["Tối đa 3 năm kinh nghiệm.", "Không yêu cầu 3 năm kinh nghiệm.", "Up to 2 years of experience."])
def test_single_duration_fallback_does_not_invent_a_minimum(quote):
    result = parse("Yêu cầu\n" + quote + "\nBiết Python.")
    assert not any(row["criterion"] == "experience" for row in result["requirements"])


def test_v2_only_candidate_requirements_are_scored_and_provenance_survives():
    result = parse("Responsibilities\nBuild APIs using Golang and PostgreSQL.\nTech stack\nDocker, Redis\nRequirements\nUse Python.\nPreferred\nUse Git.", [
        req("Golang", "tools", source_quote="Build APIs using Golang and PostgreSQL."),
        req("Python", id="python", source_quote="Use Python."),
        req("Git", id="git", source_quote="Use Git.")])
    assert result["schema_version"] == 2
    assert {(row["canonical_name"], row["criterion"], row["priority"]) for row in result["requirements"]} == {
        ("Python", "tools", "required"), ("Git", "tools", "preferred")}
    assert result["source"]["environment"] == ["Docker, Redis"]
    assert result["responsibilities"] == ["Build APIs using Golang and PostgreSQL."]
    assert all(row["source_quote"] and row["source_section"] for row in result["requirements"])


def test_required_knowledge_and_preferred_duration_remain_distinct():
    result = parse("Requirements\nKnow Python.\nPreferred\n2 years of Python experience.", [
        req("Python", "tools", id="python", source_quote="Know Python."),
        req("Python", "tools", id="years", priority="preferred", minimum_years=2, source_quote="2 years of Python experience.")])
    assert [(row["criterion"], row["priority"], row["minimum_years"]) for row in result["requirements"]] == [
        ("tools", "required", None), ("experience", "preferred", 2)]


def test_same_priority_duration_subsumes_only_matching_technology():
    payload = {"requirements": [req("Python", "tools", id="base", source_quote="Know Python."),
        req("Python", "tools", id="years", minimum_years=2, source_quote="2 years Python.")], "source": {}, "uncertain_fields": []}
    finalize_v2(payload, [("required", "Know Python."), ("required", "2 years Python.")], "")
    assert len(payload["requirements"]) == 1
    assert payload["requirements"][0]["criterion"] == "experience"
    assert len(payload["requirements"][0]["source_quotes"]) == 2


def test_identical_requirement_deduplicates_with_both_sources():
    result = parse("Requirements\nUse Python.\nPreferred\nUse Python.", [
        req("Python", "tools", id="a", priority="required", source_quote="Use Python."),
        req("Python", "tools", id="b", priority="preferred", source_quote="Use Python.")])
    assert len(result["requirements"]) == 1
    assert result["requirements"][0]["priority"] == "required"
    assert len(result["requirements"][0]["source_quotes"]) == 2


def test_simple_or_group_is_one_scored_requirement():
    source = "Requirements\nBiết SQL, MySQL hoặc MongoDB."
    result = parse(source, [req(name, "tools", id=name, source_quote="Biết SQL, MySQL hoặc MongoDB.") for name in ("SQL", "MySQL", "MongoDB")])
    assert len(result["requirements"]) == 1
    assert set(result["requirements"][0]["alternatives"]) == {"SQL", "MySQL", "MongoDB"}
    assert result["requirements"][0]["minimum_matches"] == 1


def test_reviews_remain_canonical_and_no_requirements_blocks_publish():
    result = parse("Requirements\nWork well with teammates.", review=[{
        "id": "teamwork", "category": "soft_skill", "priority": "required", "text": "Teamwork", "source_quote": "Work well with teammates."}])
    assert result["review_requirements"]
    assert not result["requirements"]
    assert not jd_is_publishable(result)
    assert any(row["severity"] == "blocking" for row in result["uncertain_fields"])


@pytest.mark.parametrize("system,value,language", [("JLPT", "N2", "Japanese"), ("TOPIK", "5", "Korean"), ("HSK", "6", "Chinese"), ("CEFR", "B2", "English")])
def test_language_level_uses_the_source_system(system, value, language):
    quote = f"{language} {system} {value}."
    result = parse("Requirements\n" + quote, [req(language, "languages", language=language,
        language_level={"system": system, "value": value}, source_quote=quote)])
    row = next(row for row in result["requirements"] if row["criterion"] == "languages")
    assert row["language_level"] == {"system": system, "value": value}
    assert row["minimum_cefr"] == (value if system == "CEFR" else None)


def test_descriptive_language_level_stays_reference_only():
    result = parse("Requirements\nEnglish Intermediate.", [req("English", "languages", language="English",
        language_level={"system": "descriptive", "value": "Intermediate"}, source_quote="English Intermediate.")])
    assert not result["requirements"]
    assert result["review_requirements"][0]["text"] == "English Intermediate."


def test_legacy_validation_is_not_an_in_place_migration():
    payload = jd()
    original = deepcopy(payload)
    result = validate_jd(payload)
    assert payload == original
    assert "schema_version" not in result
    assert result["requirements"][2]["minimum_cefr"] == "N3"  # v1 remains readable as stored


def test_v2_does_not_accept_duration_on_a_tool_or_untraceable_requirements():
    result = parse("Requirements\nUse Python.", [req("Python", "tools", source_quote="Use Python.")])
    result["requirements"][0]["minimum_years"] = 2
    with pytest.raises(JDValidationError, match="durations"):
        validate_jd(result)


    result["requirements"][0]["minimum_years"] = None
    result["requirements"][0].pop("source_quote")
    with pytest.raises(JDValidationError, match="source_quote"):
        validate_jd(result)


def test_warning_excludes_only_its_target_and_does_not_mutate_input():
    result = parse("Requirements\nUse Python.\nUse Git.", [req("Python", "tools", id="python", source_quote="Use Python."), req("Git", "tools", id="git", source_quote="Use Git.")])
    result["uncertain_fields"].append({"path": "requirements[0]", "reason_code": "UNCLEAR_PRIORITY", "note": "Clarify this item.", "severity": "warning"})
    before = deepcopy(result)
    validated = validate_jd(result)
    assert [item["id"] for item in validated["requirements"]] == ["git"]
    assert result == before


@pytest.mark.parametrize("system,needed,observed,status", [
    ("JLPT", "N2", "JLPT N1", "matched"), ("JLPT", "N2", "JLPT N3", "not_matched"),
    ("JLPT", "N2", "CEFR C1", "not_evidenced"), ("TOPIK", "4", "TOPIK 5", "matched"),
    ("HSK", "6", "HSK 5", "not_matched"),
])
def test_language_scoring_compares_only_the_same_system(system, needed, observed, status):
    from src.scoring.rubric import _language_result
    row = {"id": "language", "criterion": "languages", "priority": "required", "language": "Japanese",
           "language_level": {"system": system, "value": needed}}
    result = _language_result(row, [{"value": "Japanese", "proficiency": observed, "path": "skills.languages[0]"}])
    assert result["status"] == status
