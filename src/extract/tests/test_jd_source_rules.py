"""Synthetic regressions for lessons generalized from source review."""
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from test_jd_diversity import parse, req  # noqa: E402


def test_programming_languages_misclassified_as_natural_languages_stay_scoreable():
    quote = "Use TypeScript and Node.js."
    result = parse("Requirements\n" + quote, [
        req("TypeScript", "languages", source_quote=quote),
        req("Node.js", "languages", id="runtime", source_quote=quote),
    ])
    assert {(item["name"], item["criterion"]) for item in result["requirements"]} == {
        ("TypeScript", "skills"), ("Node.js", "tools")}
    assert not result["source"].get("additional_qualifications", [])


def test_clear_and_list_cannot_be_reduced_to_any_one_library():
    quote = "Know Lit and Chakra UI."
    result = parse("Requirements\n" + quote, [req("UI libraries", "tools",
        alternatives=["Lit", "Chakra UI"], minimum_matches=1, source_quote=quote)])
    assert {item["name"] for item in result["requirements"]} == {"Lit", "Chakra UI"}
    assert all(not item["alternatives"] for item in result["requirements"])


def test_explicit_or_is_preserved_as_one_choice():
    quote = "Know Lit or Chakra UI."
    result = parse("Requirements\n" + quote, [req("UI libraries", "tools",
        alternatives=["Lit", "Chakra UI"], minimum_matches=1, source_quote=quote)])
    assert len(result["requirements"]) == 1
    assert result["requirements"][0]["minimum_matches"] == 1


def test_general_years_are_not_made_role_specific_from_the_profile():
    quote = "At least 4 years of experience."
    result = parse("Requirements\n" + quote, [req("Overall Experience", "experience",
        minimum_years=4, experience_scope="overall", source_quote=quote)])
    assert result["requirements"][0]["experience_scope"] == "overall"


def test_team_size_is_not_a_duration_or_a_preference_for_the_whole_leadership_condition():
    quote = "Có kinh nghiệm lead/mentor team QA (6-9 người là lợi thế)."
    review = [{"id": "lead", "category": "qualitative_experience", "priority": "preferred",
               "text": quote, "source_quote": quote}]
    result = parse("Yêu cầu\n" + quote, review=review)
    assert not any(item["criterion"] == "experience" for item in result["requirements"])
    assert result["source"].get("additional_qualifications", [])[0]["priority"] == "required"


def test_positive_years_without_a_source_duration_cannot_be_scored():
    quote = "Lead a team of 6 people."
    result = parse("Requirements\n" + quote, [req("Leadership", "experience", minimum_years=6, source_quote=quote)])
    assert not result["requirements"]
    assert result["source"]["scoring_readiness"]["status"] == "ready"


def test_student_status_is_not_a_completed_university_degree():
    quote = "University student in information technology."
    result = parse("Requirements\n" + quote, [req("University degree", "education", degree="Bachelor", source_quote=quote)])
    assert not any(item["criterion"] == "education" for item in result["requirements"])
    assert any("student" in item["text"] for item in result["source"].get("additional_qualifications", []))


def test_multi_position_advert_preserves_context_without_blocking_scoring():
    first = "QA Engineer: 3-5 years"
    second = "Junior QA Engineer: 0-1 years"
    result = parse("Experience:\n- " + first + "\n- " + second, [
        req("QA Engineer", "experience", minimum_years=3, source_quote="- " + first),
        req("Junior QA Engineer", "experience", minimum_years=0, id="junior", source_quote="- " + second),
    ])
    assert not result["requirements"]
    assert result["source"]["scoring_readiness"]["status"] == "ready"
    assert len(result["source"].get("additional_qualifications", [])) == 2


def test_stlc_and_testing_levels_are_kept_separate_without_duplicating_stlc():
    quote = "Know STLC and testing levels."
    result = parse("Requirements\n" + quote, [req("STLC", source_quote=quote)])
    assert {item["name"] for item in result["requirements"]} == {"Software Testing Life Cycle", "Testing Levels"}


def test_technical_competencies_do_not_become_qualitative_role_experience():
    quote = "Experience assessing risk and proposing remediation."
    result = parse("Requirements\n" + quote, review=[{"id":"security", "category":"qualitative_experience",
        "priority":"required", "text":quote, "source_quote":quote}])
    assert {item["name"] for item in result["requirements"]} == {"Risk Assessment", "Remediation"}


def test_learning_does_not_invent_a_skill_from_a_duty_section():
    result = parse("Responsibilities\nKnow STLC and testing levels.\nRequirements\nUse TypeScript.")
    assert not any(item["name"] in {"Software Testing Life Cycle", "Testing Levels"} for item in result["requirements"])


def test_explicit_web_and_mobile_platforms_are_separate_required_competencies():
    quote = "Có kinh nghiệm kiểm thử trên cả Web Application và Mobile App (iOS / Android)."
    result = parse("Requirements\n" + quote, review=[{"id":"platforms", "category":"qualitative_experience",
        "priority":"required", "text":"Web Application and Mobile App Testing", "source_quote":quote}])
    assert {item["name"] for item in result["requirements"]} == {"Web Application Testing", "Mobile App Testing"}
    assert not result["source"].get("additional_qualifications", [])


def test_test_levels_alias_does_not_duplicate_source_testing_levels():
    quote = "Know STLC and testing levels."
    result = parse("Requirements\n" + quote, [req("Test Levels", source_quote=quote)])
    assert sum(item["name"] == "Testing Levels" for item in result["requirements"]) == 1


def test_parenthesized_stlc_and_prefixed_testing_levels_canonicalize_without_duplicates():
    quote = "Know STLC and testing levels."
    result = parse("Requirements\n" + quote, [req("Software Testing Life Cycle (STLC)", source_quote=quote),
        req("Software Testing Levels", id="levels", source_quote=quote)])
    assert {item["name"] for item in result["requirements"]} == {"Software Testing Life Cycle", "Testing Levels"}
    assert len(result["requirements"]) == 2


def test_alternative_integration_targets_stay_one_scoreable_choice_not_review_or_three_requirements():
    quote = "Có kinh nghiệm tích hợp các dịch vụ bên thứ ba, API hoặc hệ thống mobile app là một lợi thế."
    source = "Requirements\n- Preferred:\n  - " + quote
    for model_rows, model_review in [([], [{"id":"integration", "category":"qualitative_experience",
            "priority":"preferred", "text":quote, "source_quote":"- " + quote}]),
        ([req(label, source_quote="- " + quote, id=str(index)) for index, label in enumerate([
            "Third-Party Service Integration", "API Integration", "Mobile App System Integration"])], []),
        ([req(label, source_quote="- " + quote, id=str(index)) for index, label in enumerate([
            "API", "Mobile App Systems", "Third-Party Service Integration"])], [])]:
        result = parse(source, model_rows, model_review)
        choices = [item for item in result["requirements"] if item["alternatives"]]
        assert len(choices) == 1
        assert len(choices[0]["alternatives"]) == 3
        assert choices[0]["minimum_matches"] == 1
        assert choices[0]["priority"] == "preferred"
        assert len(result["requirements"]) == 1


def test_source_code_management_alias_is_not_added_as_a_second_workflow_requirement():
    quote = "Có kinh nghiệm làm việc với Git và quy trình quản lý source code theo nhóm."
    result = parse("Requirements\nPreferred\n" + quote, [
        req("Git", "tools", id="git", source_quote=quote),
        req("Source Code Management", id="workflow", source_quote=quote)])
    assert {r["canonical_name"] for r in result["requirements"]} == {"Git", "Source Code Management Workflow"}
    assert len(result["requirements"]) == 2


@pytest.mark.parametrize("quote,years", [
    ("Có từ 06 tháng đến 02 năm kinh nghiệm Backend.", 0.5),
    ("Có từ 03 đến 09 tháng kinh nghiệm Backend.", 0.25),
    ("Có từ 1-3 năm kinh nghiệm Backend.", 1),
    ("From 6 months to 2 years of experience in Backend.", 0.5),
])
def test_explicit_month_and_year_range_is_numeric_scoped_experience(quote, years):
    result = parse("Requirements\n" + quote, review=[{"id":"duration", "category":"qualitative_experience",
        "priority":"required", "text":quote, "source_quote":quote}])
    row = next(r for r in result["requirements"] if r["criterion"] == "experience")
    assert row["minimum_years"] == years
    assert row["experience_scope"] == "evidence_scoped"
    assert row["domain"] == "Backend"
    assert not result["source"].get("additional_qualifications", [])


def test_month_range_does_not_turn_internship_commitment_into_experience():
    result = parse("Requirements\nCam kết từ 3 đến 6 tháng kinh nghiệm Backend.")
    assert not any(r["criterion"] == "experience" for r in result["requirements"])


def test_month_range_corrects_model_using_upper_bound_as_the_minimum():
    quote = "Có từ 06 tháng đến 02 năm kinh nghiệm Backend."
    result = parse("Requirements\n" + quote, [req("Backend", "experience", minimum_years=2, source_quote=quote)])
    assert result["requirements"][0]["minimum_years"] == 0.5
    assert result["source"]["experience_ranges"][0]["maximum_years"] == 2


def test_reversed_experience_range_is_diagnostic_without_blocking_scoring():
    result = parse("Requirements\nCó từ 2 năm đến 6 tháng kinh nghiệm Backend.")
    assert result["source"]["scoring_readiness"]["status"] == "ready"
    assert "AMBIGUOUS_EXPERIENCE_RANGE" in result["source"]["scoring_readiness"]["reasons"]


def test_fresher_exception_keeps_numeric_experience_and_accepted_level():
    quote = "Từ 1 - 3 năm kinh nghiệm kiểm thử phần mềm; Fresher có nền tảng tốt và dự án thực hành vẫn được xem xét."
    result = parse("Requirements\n" + quote, [req("Software Testing", "experience", minimum_years=1, source_quote=quote)])
    experience = next(r for r in result["requirements"] if r["criterion"] == "experience")
    assert experience["minimum_years"] == 1
    assert result["source"]["experience_ranges"][0]["maximum_years"] == 3
    assert result["job_profile"]["target_level"] == "Fresher"
    assert result["source"]["fresher_accepted"] is True
    assert result["source"]["fresher_condition"] == quote
    assert result["review_requirements"] == []
    assert result["source"]["scoring_readiness"]["status"] == "ready"


def test_bracketed_bonus_certificates_are_preferred_not_required():
    quote = "[Điểm cộng] Chứng chỉ về Testing (ISTQB), Salesforce."
    result = parse("Requirements\nEducation\n" + quote, [
        req("ISTQB", "certifications", source_quote=quote),
        req("Salesforce", "certifications", id="salesforce", source_quote=quote)])
    assert all(r["priority"] == "preferred" for r in result["requirements"])


def test_golang_preference_is_preserved_alongside_duty_technologies():
    quote = "Ưu tiên ứng viên đã làm dự án Golang."
    result = parse("Responsibilities\nUse Fiber, sqlx and Kafka.\nRequirements\n" + quote,
        review=[{"id":"golang", "category":"qualitative_experience", "priority":"preferred",
                 "text":"Golang project experience", "source_quote":quote}])
    assert any(r["canonical_name"] == "Golang" and r["priority"] == "preferred" for r in result["requirements"])
    assert {"Fiber", "sqlx", "Kafka"} <= {r["canonical_name"] for r in result["requirements"]}
