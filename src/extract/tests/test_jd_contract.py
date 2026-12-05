from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jd_extraction.parser import (
    DEFAULT_WEIGHTS,
    JDValidationError,
    MockJDParser,
    _decode_gemini_json,
    load_and_normalize,
    normalize_jd_text,
    sanitize_jd_text_for_llm,
    validate_jd,
)


def jd() -> dict:
    return {
        "jd_id": "synthetic-jd",
        "job_profile": {"title": "QA Engineer", "role": "Manual Tester", "target_level": "L1_JUNIOR"},
        "requirements": [
            {"id": "skill-1", "criterion": "skills", "priority": "required", "name": "API Testing"},
            {"id": "language-1", "criterion": "languages", "priority": "preferred", "language": "English", "minimum_cefr": "B2"},
            {"id": "language-2", "criterion": "languages", "priority": "preferred", "language": "Japanese", "minimum_cefr": "N3"},
            {"id": "experience-1", "criterion": "experience", "priority": "required", "minimum_years": 2},
        ],
        "responsibilities": [], "weights": DEFAULT_WEIGHTS, "scoring_policy": {},
        "uncertain_fields": [], "source": {"type": "synthetic", "parser": "manual", "confidence": 1.0},
    }


def test_jd_contract_preserves_multiple_language_requirements():
    normalized = validate_jd(jd())
    languages = [item for item in normalized["requirements"] if item["criterion"] == "languages"]
    assert [(item["language"], item["minimum_cefr"]) for item in languages] == [("English", "B2"), ("Japanese", "N3")]
    assert "schema_version" not in normalized


def test_machine_readable_jd_schema_is_valid_and_enforced_by_runtime_contract():
    schema_path = Path(__file__).resolve().parents[1] / "schemas" / "jd.schema.json"
    Draft202012Validator.check_schema(json.loads(schema_path.read_text(encoding="utf-8")))

    payload = jd()
    payload["source"] = {}
    with pytest.raises(JDValidationError, match="JD_SCHEMA_INVALID:source"):
        validate_jd(payload)


def test_jd_contract_defaults_and_validates_experience_scope():
    payload = jd()
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "overall"

    payload["requirements"][3]["experience_scope"] = "evidence_scoped"
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "evidence_scoped"

    payload["requirements"][3]["experience_scope"] = "invalid"
    with pytest.raises(JDValidationError, match="experience_scope"):
        validate_jd(payload)


def test_jd_contract_normalizes_common_llm_experience_scope_aliases():
    payload = jd()
    payload["requirements"][3]["experience_scope"] = "Total experience"
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "overall"

    payload["requirements"][3]["experience_scope"] = "relevant-experience"
    assert validate_jd(payload)["requirements"][3]["experience_scope"] == "evidence_scoped"


def test_jd_contract_rejects_legacy_groups():
    payload = jd()
    payload["must_have"] = {"skills": ["API Testing"]}
    with pytest.raises(JDValidationError, match="unexpected_top_level"):
        validate_jd(payload)


def test_text_parser_normalizes_canonical_mock_payload():
    normalized = normalize_jd_text("Need a tester", parser=MockJDParser(jd()))
    assert normalized["source"]["parser"] == "mock"
    assert normalized["job_profile"]["title"] == "QA Engineer"


def test_text_parser_defaults_omitted_non_scoring_collections_from_llm():
    payload = jd()
    payload["requirements"] = payload["requirements"][:1]
    payload.pop("responsibilities")
    payload.pop("uncertain_fields")
    normalized = normalize_jd_text("Requirements\nAPI Testing.", parser=MockJDParser(payload))
    assert normalized["responsibilities"] == []
    assert normalized["uncertain_fields"] == []


def test_text_parser_marks_a_jd_without_scoreable_requirements_for_configuration():
    payload = jd()
    payload["requirements"] = []
    normalized = normalize_jd_text("Responsibilities\n- Collaborate with the team.", parser=MockJDParser(payload))
    assert any(item.get("reason_code") == "NO_SCOREABLE_REQUIREMENTS" for item in normalized["uncertain_fields"])


def test_gemini_json_decoder_accepts_wrapped_object_and_rejects_malformed_content():
    wrapped = {"candidates": [{"content": {"parts": [{"text": "```json\n{\"title\": \"QA\"}\n```"}]}}]}
    assert _decode_gemini_json(wrapped) == {"title": "QA"}

    malformed = {"candidates": [{"content": {"parts": [{"text": "not-json"}]}}]}
    with pytest.raises(json.JSONDecodeError):
        _decode_gemini_json(malformed)


def test_text_parser_omits_unquantified_llm_experience_without_blocking_jd():
    payload = jd()
    payload["requirements"].append({
        "id": "database-experience",
        "criterion": "experience",
        "priority": "required",
        "name": "Kinh nghiệm làm việc với cơ sở dữ liệu",
        "domain": "Database systems",
    })

    with pytest.raises(JDValidationError, match="needs minimum_years"):
        validate_jd(payload)

    normalized = normalize_jd_text("Requirements\n2 years of experience.\nKinh nghiệm làm việc với cơ sở dữ liệu.", parser=MockJDParser(payload))

    assert all(item["id"] != "database-experience" for item in normalized["requirements"])
    assert any(row["id"] == "experience-1" for row in normalized["requirements"])
    assert {k: v for k, v in normalized.get("review_requirements", [])[-1].items() if k in {"id", "category", "priority", "text"}} == {
        "id": "database-experience",
        "category": "qualitative_experience",
        "priority": "required",
        "text": "Kinh nghiệm làm việc với cơ sở dữ liệu",
    }


def test_text_parser_moves_an_incomplete_language_item_out_of_scoring():
    payload = jd()
    payload["requirements"].append({
        "id": "misclassified-agile", "criterion": "languages", "priority": "required",
        "name": "Agile/Scrum",
    })

    with pytest.raises(JDValidationError, match="needs language"):
        validate_jd(payload)

    normalized = normalize_jd_text(
        "Yêu cầu công việc\n- Kỹ năng teamwork tốt, quen thuộc với Agile/Scrum, Asana, Trello.",
        parser=MockJDParser(payload),
    )

    assert not any(item["id"] == "misclassified-agile" for item in normalized["requirements"])
    assert normalized.get("review_requirements", [])[-1]["text"] == "Agile/Scrum"
    assert any(note.get("reason_code") == "INCOMPLETE_LANGUAGE_REQUIREMENT"
               for note in normalized["uncertain_fields"])


def test_text_parser_filters_benefits_and_contact_before_calling_llm():
    payload = jd()
    received: list[str] = []

    class CapturingParser:
        def parse(self, text: str) -> dict:
            received.append(text)
            return payload

    normalize_jd_text(
        "# QA Engineer\n\n## Yêu cầu công việc\n- API testing\n\n"
        "## Quyền lợi\n- Lương thưởng cạnh tranh\n- Bảo hiểm\n\n"
        "## Thông tin liên hệ\nemail@example.test\n",
        parser=CapturingParser(),
    )

    assert received == ["# QA Engineer\n\n## Yêu cầu công việc\n- API testing"]


def test_sanitizer_keeps_matchable_sections_and_removes_logistics():
    sanitized = sanitize_jd_text_for_llm(
        "Yêu cầu\n- SQL\nĐịa điểm làm việc\nHồ Chí Minh\n"
        "Mô tả công việc\n- Xây dựng API\n"
    )
    assert "SQL" in sanitized
    assert "Xây dựng API" in sanitized
    assert "Hồ Chí Minh" not in sanitized


def test_review_requirements_are_validated_and_benefits_are_excluded():
    payload = jd()
    payload["review_requirements"] = [
        {"id": "teamwork", "category": "soft_skill", "priority": "required", "text": "Làm việc nhóm tốt"},
        {"id": "benefit", "category": "work_style", "priority": "preferred", "text": "Bảo hiểm sức khỏe"},
    ]
    normalized = validate_jd(payload)
    assert normalized["review_requirements"] == [
        {"id": "teamwork", "category": "soft_skill", "priority": "required", "text": "Làm việc nhóm tốt"}
    ]


def test_requirement_alternatives_keep_at_least_rule_as_one_requirement():
    payload = jd()
    payload["requirements"].append({
        "id": "two-of-three-languages",
        "criterion": "skills",
        "priority": "required",
        "alternatives": ["TypeScript", "Python", "Rust"],
        "minimum_matches": 2,
    })
    requirement = validate_jd(payload)["requirements"][-1]
    assert requirement["alternatives"] == ["TypeScript", "Python", "Rust"]
    assert requirement["minimum_matches"] == 2
    assert requirement["name"] == "At least 2 of: TypeScript, Python, Rust"


def test_requirement_alternatives_reject_an_impossible_minimum():
    payload = jd()
    payload["requirements"].append({
        "id": "invalid-choice-group",
        "criterion": "skills",
        "priority": "required",
        "alternatives": ["TypeScript", "Python"],
        "minimum_matches": 3,
    })
    with pytest.raises(JDValidationError, match="minimum_matches"):
        validate_jd(payload)


def test_requirement_alternatives_support_certifications_and_education_paths():
    payload = jd()
    payload["requirements"].extend([
        {
            "id": "cert-choice", "criterion": "certifications", "priority": "preferred",
            "alternatives": ["ISTQB Foundation", "ISTQB Advanced"], "minimum_matches": 1,
        },
        {
            "id": "education-major-choice", "criterion": "education", "priority": "required",
            "alternatives": ["Computer Science", "Mathematics"], "minimum_matches": 1,
        },
    ])
    normalized = validate_jd(payload)
    assert normalized["requirements"][-2]["alternatives"] == ["ISTQB Foundation", "ISTQB Advanced"]
    assert normalized["requirements"][-1]["alternatives"] == ["Computer Science", "Mathematics"]


def test_text_parser_scopes_experience_choice_groups_to_dated_evidence():
    payload = jd()
    payload["requirements"].append({
        "id": "java-or-dotnet", "criterion": "experience", "priority": "required",
        "name": "Backend development", "minimum_years": 2,
        "alternatives": ["Java", ".NET"], "minimum_matches": 1,
    })
    normalized = normalize_jd_text("Requirements\n- 2 years of Java or .NET backend development.", parser=MockJDParser(payload))
    requirement = normalized["requirements"][-1]
    assert requirement["experience_scope"] == "evidence_scoped"
    assert requirement["alternatives"] == ["Java", ".NET"]


def test_text_parser_keeps_incomplete_choice_count_out_of_scoring():
    payload = jd()
    payload["requirements"].append({
        "id": "broken-choice", "criterion": "skills", "priority": "required",
        "name": "Backend technologies", "minimum_matches": 2,
    })
    normalized = normalize_jd_text("Requirements\n- Backend technologies.", parser=MockJDParser(payload))
    requirement = next(item for item in normalized["requirements"] if item["id"] == "broken-choice")
    assert requirement["minimum_matches"] is None
    assert any(note.get("reason_code") == "INCOMPLETE_CHOICE_GROUP"
               for note in normalized["uncertain_fields"])


def test_text_parser_recovers_qa_skills_and_keeps_generic_english_scoreable():
    payload = jd()
    payload["requirements"] = [
        {"id": "education", "criterion": "education", "priority": "required", "name": "Bachelor's degree"},
        {"id": "english", "criterion": "languages", "priority": "required", "language": "English"},
        {"id": "istqb", "criterion": "certifications", "priority": "preferred", "name": "ISTQB"},
    ]
    normalized = normalize_jd_text(
        "Your skills and experience\n- Good English skills.\n- Good understanding of software testing theory.\n"
        "- Hands on experience in applying manual test and test case design.\n"
        "- Experience in test automation, test management and defect tracking.",
        parser=MockJDParser(payload),
    )
    skill_names = {item["canonical_name"] for item in normalized["requirements"] if item["criterion"] == "skills"}
    assert skill_names == {
        "Software Testing Theory", "Manual Testing", "Test Case Design",
        "Test Management and Defect Tracking", "Test Automation",
    }
    language = next(item for item in normalized["requirements"] if item["criterion"] == "languages")
    assert language["language"] == "English" and language["minimum_cefr"] is None
    assert not any(item["text"] == "Good English skills." for item in normalized.get("review_requirements", []))


def test_text_parser_recovers_qa_criteria_from_long_qualification_headings_only():
    payload = jd()
    payload["requirements"] = [{
        "id": "jira", "criterion": "tools", "priority": "required", "name": "Jira",
    }]
    normalized = normalize_jd_text(
        "JOB RESPONSIBILITIES\n- Maintain production APIs.\n"
        "REQUIRED QUALIFICATIONS, CAPABILITIES AND SKILLS\n"
        "- Functional, integration, regression and API testing.\n"
        "- Requirements analysis, risk assessment, test case design and defect lifecycle.\n"
        "- Jira or equivalent.\n"
        "PREFERRED QUALIFICATIONS, CAPABILITIES AND SKILLS\n"
        "- Securities or fintech systems, real-time data, performance and security incidents.\n"
        "WHY YOU'LL LOVE WORKING HERE\n- Insurance and annual leave.",
        parser=MockJDParser(payload),
    )
    by_name = {item["canonical_name"]: item for item in normalized["requirements"]}
    assert by_name["Issue Tracking / Defect Management Tool"]["criterion"] == "tools"
    assert by_name["Functional Testing"]["priority"] == "required"
    assert by_name["Integration Testing"]["priority"] == "required"
    assert by_name["Regression Testing"]["priority"] == "required"
    assert by_name["API Testing"]["priority"] == "required"
    assert by_name["Requirements Analysis and Test Risk Assessment"]["priority"] == "required"
    assert by_name["Defect Lifecycle Management"]["priority"] == "required"
    assert not any(item["criterion"] == "projects" for item in normalized["requirements"])
    assert "Financial Services Domain" not in by_name
    assert "Maintain production APIs" not in by_name


def test_text_parser_recovers_vietnamese_qa_criteria_from_qualification_sections():
    payload = jd()
    payload["requirements"] = [
        {"id": "english", "criterion": "languages", "priority": "preferred", "language": "English"},
        {"id": "jira", "criterion": "tools", "priority": "required", "name": "Jira"},
    ]
    normalized = normalize_jd_text(
        "REQUIRED QUALIFICATIONS, CAPABILITIES AND SKILLS\n"
        "- Có khả năng phân tích yêu cầu, đánh giá rủi ro và thiết kế test case.\n"
        "- Có kinh nghiệm kiểm thử chức năng, tích hợp, hồi quy và API; dùng SQL.\n"
        "- Có kinh nghiệm quản lý vòng đời lỗi và sử dụng Jira hoặc công cụ tương đương.\n"
        "PREFERRED QUALIFICATIONS, CAPABILITIES AND SKILLS\n"
        "- Kiểm thử sản phẩm chứng khoán, fintech, ngân hàng số; mở tài khoản, eKYC, đặt lệnh.\n"
        "- Luồng dữ liệu thời gian thực, nhiều dịch vụ, lượng truy cập biến động lớn.\n"
        "- Kiểm thử tự động; hiệu năng, bảo mật hoặc sự cố production.\n"
        "- Đọc hiểu tài liệu kỹ thuật bằng tiếng Anh.",
        parser=MockJDParser(payload),
    )
    by_name = {item["canonical_name"]: item for item in normalized["requirements"]}
    assert {"Functional Testing", "Integration Testing", "Regression Testing", "API Testing", "SQL"}.issubset(by_name)
    assert by_name["Issue Tracking / Defect Management Tool"]["priority"] == "required"
    assert not any(item["criterion"] == "projects" for item in normalized["requirements"])
    assert "Financial Services Domain" not in by_name
    language = next(item for item in normalized["requirements"] if item["criterion"] == "languages")
    assert language["language_skills"] == ["reading"]
    assert language["priority"] == "preferred"


def test_text_parser_recovers_required_qa_capabilities_but_not_duty_only_testing_terms():
    payload = jd()
    payload["requirements"] = []
    normalized = normalize_jd_text(
        "What You'll Do\n- Perform regression and integration testing.\n"
        "What We're Looking For\n"
        "- Hands-on experience with manual and automated testing.\n"
        "- Design and execute test plans, test cases, and test scenarios.\n"
        "- Strong skills in defect management and root-cause analysis.\n"
        "- Experience validating data quality, business rules, APIs, integrations, and end-to-end workflows.\n"
        "- Practical knowledge of Azure DevOps, Azure Test Plans, Confluence, or comparable test management and collaboration tools.\n"
        "- Good understanding of CI/CD, cloud-based delivery environments such as AWS, and non-functional quality considerations, including performance, reliability, usability, accessibility, and security.",
        parser=MockJDParser(payload),
    )
    by_name = {item["canonical_name"]: item for item in normalized["requirements"]}
    expected = {
        "Manual Testing", "Test Automation", "Test Case Design", "Root Cause Analysis",
        "Data Quality and Business Rule Validation", "Integration and End-to-End Workflow Validation",
        "Test Management and Collaboration Tool", "CI/CD", "AWS Cloud Delivery",
        "Non-functional Quality Testing",
    }
    assert expected.issubset(by_name)
    assert all(by_name[name]["priority"] == "required" for name in expected)
    assert "Regression Testing" not in by_name
    assert "Integration Testing" not in by_name


def test_text_parser_normalizes_known_levels_and_marks_unknown_levels_for_review():
    payload = jd()
    payload["job_profile"]["target_level"] = "Mid"
    assert normalize_jd_text("Middle QA Engineer\nRequirements\n- API testing", parser=MockJDParser(payload))["job_profile"]["target_level"] == "Middle"

    payload["job_profile"]["target_level"] = "Nhân viên"
    normalized = normalize_jd_text("Requirements\n- API testing", parser=MockJDParser(payload))
    assert normalized["job_profile"]["target_level"] is None
    assert any(item.get("reason_code") == "UNSUPPORTED_TARGET_LEVEL" for item in normalized["uncertain_fields"])


def test_text_parser_keeps_senior_only_when_the_jd_states_it_directly():
    payload = jd()
    payload["job_profile"] = {"title": "Software Tester", "role": "Tester", "target_level": "Senior"}

    normalized = normalize_jd_text(
        "Senior Software Tester\nRequirements\n- API testing",
        parser=MockJDParser(payload),
    )

    assert normalized["job_profile"]["title"] == "Software Tester"
    assert normalized["job_profile"]["role"] == "Tester"
    assert normalized["job_profile"]["target_level"] == "Senior"


def test_text_parser_does_not_infer_level_when_jd_names_only_the_role_or_years():
    payload = jd()
    payload["job_profile"] = {"title": "Software Tester", "role": "Tester", "target_level": "Middle"}

    plain_role = normalize_jd_text(
        "Software Tester\nRequirements\n- API testing",
        parser=MockJDParser(payload),
    )
    years_only = normalize_jd_text(
        "Software Tester\nRequirements\n- Tối thiểu 2 năm kinh nghiệm\n- API testing",
        parser=MockJDParser(payload),
    )

    assert plain_role["job_profile"]["target_level"] is None
    assert years_only["job_profile"]["target_level"] is None


def test_text_parser_recovers_explicit_language_score_scoped_experience_and_education_details():
    payload = jd()
    payload["requirements"] = [
        {"id": "experience", "criterion": "experience", "priority": "required", "name": "Java backend development", "minimum_years": 3, "experience_scope": "overall"},
        {"id": "language", "criterion": "languages", "priority": "required", "language": "English"},
        {"id": "education", "criterion": "education", "priority": "required", "name": "Bachelor's degree"},
    ]
    normalized = normalize_jd_text(
        "3 years of Java backend development experience. English TOEIC score of at least 700. "
        "Bachelor's degree in Computer Science.",
        parser=MockJDParser(payload),
    )
    experience, language, education = normalized["requirements"]
    assert experience["experience_scope"] == "evidence_scoped"
    assert language["score_type"] == "TOEIC" and language["minimum_score"] == 700
    assert education["major"] == "Computer Science"


def test_text_parser_does_not_choose_a_conflicting_title_level():
    payload = jd()
    payload["job_profile"]["target_level"] = "Senior"
    normalized = normalize_jd_text(
        "Senior Full-Stack Developer\nMiddle Full-Stack Developer\nRequirements\nPython",
        parser=MockJDParser(payload),
    )
    assert normalized["job_profile"]["target_level"] is None
    assert any(item.get("reason_code") == "CONFLICTING_TARGET_LEVEL" for item in normalized["uncertain_fields"])


def test_vietnamese_jd_choice_group_language_score_and_education_recovery():
    payload = jd()
    payload["requirements"] = [
        {"id": "go", "criterion": "tools", "priority": "required", "name": "Golang"},
        {"id": "java", "criterion": "tools", "priority": "required", "name": "Java"},
        {"id": "edu", "criterion": "education", "priority": "required", "name": "Đại học"},
    ]
    source_vi = (
        "Backend Software Engineer\n"
        "Yêu cầu ứng viên\n"
        "- Tốt nghiệp Đại học chuyên ngành Công nghệ thông tin.\n"
        "- Thành thạo ít nhất 1 trong các ngôn ngữ sau: Golang, Java, Node.js.\n"
        "- Tiếng Anh TOEIC tối thiểu 650.\n"
    )
    normalized = normalize_jd_text(source_vi, parser=MockJDParser(payload))
    reqs = normalized["requirements"]
    assert any(r["criterion"] == "languages" and r["score_type"] == "TOEIC" and r["minimum_score"] == 650 for r in reqs)
    assert any(r["criterion"] == "education" and r["major"] == "Công nghệ thông tin" for r in reqs)
    assert any(r.get("minimum_matches") == 1 and set(r.get("alternatives") or []) == {"Go", "Java", "Node.js"} for r in reqs)


def test_text_parser_detects_conflicting_level_embedded_in_recruitment_sentence():
    payload = jd()
    normalized = normalize_jd_text(
        "Senior Full-Stack Developer\nJob Overview\nWe are looking for a Middle Full-Stack Developer.",
        parser=MockJDParser(payload),
    )
    assert normalized["job_profile"]["target_level"] is None
    assert any(item.get("reason_code") == "CONFLICTING_TARGET_LEVEL" for item in normalized["uncertain_fields"])


def test_text_parser_merges_technical_requirements_from_qualifications_and_duties():
    payload = jd()
    payload["requirements"] = []
    normalized = normalize_jd_text(
        "Requirements\n- Build RESTful APIs and frontend applications.\n"
        "Responsibilities\n- Maintain RESTful APIs.\n",
        parser=MockJDParser(payload),
    )
    recovered = [(item["priority"], item["canonical_name"]) for item in normalized["requirements"]]
    assert recovered == [("required", "RESTful API"), ("required", "Frontend Development")]


def test_text_parser_recovers_explicit_at_least_skill_group_from_source():
    payload = jd()
    payload["requirements"].extend([
        {"id": "typescript", "criterion": "tools", "priority": "required", "name": "TypeScript"},
        {"id": "python", "criterion": "tools", "priority": "required", "name": "Python"},
        {"id": "rust", "criterion": "tools", "priority": "required", "name": "Rust"},
    ])
    normalized = normalize_jd_text(
        "Requirements\nStrong experience with\nat least 2 of the following:\nTypeScript, Python/Rust\n",
        parser=MockJDParser(payload),
    )
    groups = [item for item in normalized["requirements"] if item.get("alternatives")]
    assert [{k: v for k, v in item.items() if k not in {"source_quote", "source_section", "source_quotes", "language_level"}} for item in groups] == [{
        "id": "choice-group-3", "criterion": "tools", "priority": "required",
        "name": "At least 2 of: TypeScript, Python, Rust",
        "canonical_name": "At least 2 of: TypeScript, Python, Rust",
        "minimum_years": None, "experience_scope": None, "domain": None,
        "language": None, "minimum_cefr": None, "score_type": None,
        "minimum_score": None, "degree": None, "major": None,
        "alternatives": ["TypeScript", "Python", "Rust"], "minimum_matches": 2,
    }]


def test_canonical_requirement_shape_validates():
    assert validate_jd(jd())["requirements"]


def test_filename_fallback_supplies_missing_llm_title(tmp_path: Path):
    payload = jd()
    payload["job_profile"] = {"role": "Tester", "target_level": None}
    source = tmp_path / "QUALITY-CONTROL.md"
    source.write_text("Role requirements", encoding="utf-8")

    normalized = load_and_normalize(source, parser=MockJDParser(payload))

    assert normalized["job_profile"]["title"] == "Quality Control"
    assert normalized["source"]["title_source"] == "filename_fallback"
    assert normalized["source"]["type"] == "md"
    assert any(item.get("path") == "job_profile.title" for item in normalized["uncertain_fields"])


def test_missing_title_without_safe_fallback_stays_blocked():
    payload = jd()
    payload["job_profile"] = {"role": "Tester", "target_level": None}

    with pytest.raises(JDValidationError, match="JD_LLM_OUTPUT_INVALID"):
        normalize_jd_text("Role requirements", parser=MockJDParser(payload))


def test_text_parser_recovers_invalid_llm_criteria_and_singular_aliases():
    payload = jd()
    payload["requirements"] = [
        {"id": "dup-id", "criterion": "skill", "priority": "must-have", "name": "C++", "experience_scope": "overall"},
        {"id": "dup-id", "criterion": "technology", "priority": "nice-to-have", "name": "Linux"},
        {"id": "req-8", "criterion": "domain", "priority": "preferred", "name": "Quantitative finance platforms and back-testing"},
        {"id": "req-9", "criterion": "soft_skills", "priority": "required", "name": "Self-motivated and proactive"},
    ]

    with pytest.raises(JDValidationError, match="invalid criterion"):
        validate_jd(payload)

    normalized = normalize_jd_text(
        "C++ Platform Engineer\nMust-have:\n- C++\n- Self-motivated and proactive\nNice to have:\n- Linux\n- Quantitative finance platforms and back-testing",
        parser=MockJDParser(payload),
    )

    reqs = normalized["requirements"]
    assert [(r["id"], r["criterion"], r["priority"], r["name"], r["experience_scope"]) for r in reqs] == [
        ("dup-id", "tools", "required", "C++", None),
        ("dup-id-2", "tools", "preferred", "Linux", None),
    ]
    review_texts = {(r["category"], r["priority"], r["text"]) for r in normalized.get("review_requirements", [])}
    assert ("domain_context", "preferred", "Quantitative finance platforms and back-testing") in review_texts
    assert ("soft_skill", "required", "Self-motivated and proactive") in review_texts
    assert any(u.get("reason_code") == "UNSUPPORTED_REQUIREMENT_CRITERION" for u in normalized["uncertain_fields"])


def test_text_parser_recovers_vietnamese_choice_group_misrouted_to_review():
    payload = jd()
    payload["requirements"] = [
        {"id": "exp-1", "criterion": "experience", "priority": "required", "name": "Backend development", "minimum_years": 3},
    ]
    payload["review_requirements"] = [
        {"id": "rev-1", "category": "qualitative_experience", "priority": "required", "text": "Golang, Java, Node.js"},
    ]
    source = (
        "Backend Software Engineer\n"
        "Yêu cầu ứng viên\n"
        "- Tối thiểu 3 năm kinh nghiệm phát triển hệ thống Backend.\n"
        "- Thành thạo ít nhất 1 trong các ngôn ngữ sau: Golang, Java, Node.js.\n"
    )
    normalized = normalize_jd_text(source, parser=MockJDParser(payload))
    choices = [r for r in normalized["requirements"] if r.get("minimum_matches") == 1]
    assert len(choices) == 1
    assert choices[0]["alternatives"] == ["Go", "Java", "Node.js"]
    assert not any("Golang" in r["text"] for r in normalized.get("review_requirements", []))


def test_vietnamese_jd_recovers_responsibilities_and_university_or_college_education():
    payload = jd()
    payload["responsibilities"] = []
    payload["requirements"] = [
        {"id": "req-py", "criterion": "skills", "priority": "required", "name": "Python"},
    ]
    source = (
        "Backend Python Developer\n"
        "Mô tả công việc:\n"
        "- Thiết kế và xây dựng REST API phục vụ hệ thống tuyển dụng.\n"
        "- Tối ưu truy vấn cơ sở dữ liệu PostgreSQL.\n"
        "Yêu cầu ứng viên:\n"
        "- Tốt nghiệp Đại học/Cao đẳng chuyên ngành Công nghệ thông tin.\n"
        "- Thành thạo Python.\n"
    )
    normalized = normalize_jd_text(source, parser=MockJDParser(payload))
    assert normalized["responsibilities"] == [
        "Thiết kế và xây dựng REST API phục vụ hệ thống tuyển dụng.",
        "Tối ưu truy vấn cơ sở dữ liệu PostgreSQL.",
    ]
    edu_reqs = [r for r in normalized["requirements"] if r["criterion"] == "education"]
    assert len(edu_reqs) == 1
    assert edu_reqs[0]["degree"] == "Đại học/Cao đẳng"
    assert edu_reqs[0]["major"] == "Công nghệ thông tin"


@pytest.mark.parametrize("bundle", [
    "Functional, Integration, Regression and API Testing",
    "functional integration regression and api testing",
    "Functional Testing / Integration Testing / Regression Testing / API Testing",
    "Functional, Integration, Regression, and API Testing",
])
def test_testing_bundle_does_not_double_count_atomic_skills(bundle):
    payload = jd()
    payload["requirements"] = [
        {"id": "combined", "criterion": "skills", "priority": "required",
         "name": bundle},
        {"id": "functional", "criterion": "skills", "priority": "required", "name": "Functional Testing"},
        {"id": "integration", "criterion": "skills", "priority": "required", "name": "Integration Testing"},
        {"id": "regression", "criterion": "skills", "priority": "required", "name": "Regression Testing"},
    ]
    normalized = normalize_jd_text(
        "Requirements\n- Có kinh nghiệm kiểm thử chức năng, tích hợp, hồi quy và API.",
        parser=MockJDParser(payload),
    )
    assert sorted(item["canonical_name"] for item in normalized["requirements"]) == [
        "API Testing", "Functional Testing", "Integration Testing", "Regression Testing",
    ]
    assert payload["requirements"][0]["name"] == bundle


def test_testing_choice_group_keeps_its_alternatives():
    payload = jd()
    payload["requirements"] = [{
        "id": "choice", "criterion": "skills", "priority": "preferred",
        "name": "Functional and API Testing", "alternatives": ["Functional Testing", "API Testing"],
        "minimum_matches": 1,
    }]
    normalized = normalize_jd_text("Preferred\nFunctional Testing or API Testing.", parser=MockJDParser(payload))
    assert len(normalized["requirements"]) == 1
    assert normalized["requirements"][0]["minimum_matches"] == 1


@pytest.mark.parametrize("subclause,expected_count", [
    ("có kinh nghiệm kiểm thử sản phẩm web và mobile", 1),
    ("có 2 năm kinh nghiệm kiểm thử sản phẩm web và mobile", 2),
])
def test_experience_subclause_does_not_inherit_parent_duration(subclause, expected_count):
    payload = jd()
    payload["requirements"] = [
        {"id": "software", "criterion": "experience", "priority": "required",
         "name": "Kinh nghiệm kiểm thử phần mềm", "minimum_years": 3},
        {"id": "web", "criterion": "experience", "priority": "required",
         "name": "Kinh nghiệm kiểm thử sản phẩm web và mobile", "minimum_years": 2 if expected_count == 2 else 3},
    ]
    normalized = normalize_jd_text(
        f"Yêu cầu công việc\n- Có 3-6 năm kinh nghiệm kiểm thử phần mềm, trong đó {subclause}.",
        parser=MockJDParser(payload),
    )
    experience = [item for item in normalized["requirements"] if item["criterion"] == "experience"]
    assert len(experience) == expected_count
    assert experience[0]["id"] == "software"
    assert experience[0]["minimum_years"] == 3
    if expected_count == 1:
        assert any(item["id"] == "web" and item["text"] == subclause
                   for item in normalized.get("review_requirements", []))
    else:
        assert experience[1]["minimum_years"] == 2


def test_technical_english_reading_keeps_source_wording_priority_and_no_duplicate():
    payload = jd()
    payload["requirements"] = [{
        "id": "english", "criterion": "languages", "priority": "required", "language": "English",
    }]
    sentence = "Đọc hiểu tài liệu kỹ thuật bằng tiếng Anh."
    payload["review_requirements"] = [{
        "id": "reading", "category": "qualitative_experience", "priority": "preferred", "text": sentence,
    }]
    normalized = normalize_jd_text(f"Ưu tiên\n- {sentence}", parser=MockJDParser(payload))
    assert len(normalized["requirements"]) == 1
    assert normalized["requirements"][0]["language_skills"] == ["reading"]
    assert normalized["requirements"][0]["priority"] == "preferred"
    assert normalized.get("review_requirements", []) == []


@pytest.mark.parametrize("tool_name", ["Jira", "Issue Tracking / Defect Management Tool"])
def test_jira_equivalent_and_related_education_fields_keep_source_details(tool_name):
    payload = jd()
    payload["requirements"] = [
        {"id": "jira", "criterion": "tools", "priority": "required", "name": tool_name},
        {"id": "education", "criterion": "education", "priority": "required",
         "degree": "Cao đẳng hoặc Đại học", "major": "Công nghệ Thông tin"},
    ]
    normalized = normalize_jd_text(
        "Yêu cầu công việc\n- Sử dụng Jira hoặc công cụ tương đương.\n"
        "- Tốt nghiệp cao đẳng hoặc đại học chuyên ngành Công nghệ Thông tin, Hệ thống Thông tin hoặc lĩnh vực liên quan.",
        parser=MockJDParser(payload),
    )
    tools = [item for item in normalized["requirements"] if item["criterion"] == "tools"]
    assert len(tools) == 1
    assert tools[0]["name"] == "Jira hoặc công cụ tương đương"
    assert tools[0]["canonical_name"] == "Issue Tracking / Defect Management Tool"
    education = next(item for item in normalized["requirements"] if item["criterion"] == "education")
    assert "lĩnh vực liên quan" in education["major"]


def test_qa_skill_repair_preserves_atomic_skills_and_moves_domain_experience_to_review():
    payload = jd()
    labels = [
        ("required", "test planning and test case design"),
        ("required", "functional integration regression and api testing"),
        ("required", "Functional Testing"),
        ("required", "Integration Testing"),
        ("required", "Regression Testing"),
        ("preferred", "financial or fintech product testing experience"),
        ("preferred", "real-time data flow and high traffic system testing"),
        ("preferred", "Real-time and Distributed Systems"),
    ]
    payload["requirements"] = [
        {"id": f"skill-{index}", "criterion": "skills", "priority": priority, "name": name}
        for index, (priority, name) in enumerate(labels)
    ]
    source = (
        "Yêu cầu công việc\n"
        "- Có khả năng lập phương án kiểm thử và thiết kế test case.\n"
        "- Có kinh nghiệm kiểm thử chức năng, tích hợp, hồi quy và API.\n"
        "Ưu tiên\n"
        "- Có kinh nghiệm kiểm thử sản phẩm chứng khoán, fintech, ngân hàng số.\n"
        "- Từng kiểm thử luồng dữ liệu thời gian thực, hệ thống tích hợp nhiều dịch vụ hoặc sản phẩm có lượng truy cập biến động lớn."
    )
    normalized = normalize_jd_text(source, parser=MockJDParser(payload))
    names = [item["canonical_name"] for item in normalized["requirements"]]
    assert len(names) == len(set(names))
    assert {"Test Planning", "Test Case Design", "Functional Testing", "Integration Testing",
            "Regression Testing", "API Testing", "Real-time Data Testing",
            "Multi-service Integration Testing", "High-traffic System Testing"}.issubset(set(names) | {option for row in normalized["requirements"] for option in row["alternatives"]})
    assert not any(name in names for _, name in labels if name.islower())
    assert "Real-time and Distributed Systems" not in names
    domain = next(item for item in normalized.get("review_requirements", []) if item["category"] == "domain_context")
    assert domain["priority"] == "preferred"
    assert domain["text"] == "Có kinh nghiệm kiểm thử sản phẩm chứng khoán, fintech, ngân hàng số."


def test_system_testing_recovery_uses_only_capabilities_explicit_in_requirements():
    payload = jd()
    payload["requirements"] = [
        {"id": "systems", "criterion": "skills", "priority": "preferred", "name": "Real-time and Distributed Systems"},
    ]
    normalized = normalize_jd_text(
        "Responsibilities\n- Test high-traffic systems.\nPreferred\n- Experience testing real-time data.",
        parser=MockJDParser(payload),
    )
    assert [item["canonical_name"] for item in normalized["requirements"]] == ["Real-time Data Testing"]
    assert normalized["requirements"][0]["priority"] == "preferred"


def test_skill_repairs_keep_choice_groups_extra_capabilities_and_numeric_experience():
    payload = jd()
    payload["requirements"] = [
        {"id": "choice", "criterion": "skills", "priority": "preferred",
         "name": "functional integration regression and api testing",
         "alternatives": ["Functional Testing", "API Testing"], "minimum_matches": 1},
        {"id": "other-skill", "criterion": "skills", "priority": "required", "name": "Real-time data and database testing"},
        {"id": "unknown-list", "criterion": "skills", "priority": "required", "name": "Functional and Security Testing"},
        {"id": "domain-years", "criterion": "experience", "priority": "preferred",
         "name": "Financial product testing experience", "minimum_years": 2},
    ]
    normalized = normalize_jd_text("Requirements\nFunctional and Security Testing.\nReal-time data and database testing.\nPreferred\nFunctional Testing or API Testing.\n2 years of Financial product testing experience.", parser=MockJDParser(payload))
    by_id = {item["id"]: item for item in normalized["requirements"]}
    assert by_id["choice"]["alternatives"] == ["Functional Testing", "API Testing"]
    assert by_id["choice"]["minimum_matches"] == 1
    assert by_id["other-skill"]["name"] == "Real-time data and database testing"
    assert by_id["unknown-list"]["name"] == "Functional and Security Testing"
    assert by_id["domain-years"]["minimum_years"] == 2


def test_system_testing_alternatives_do_not_become_additional_mandatory_skills():
    payload = jd()
    payload["requirements"] = [{
        "id": "systems-choice", "criterion": "skills", "priority": "preferred",
        "name": "System testing", "alternatives": ["Real-time Data Testing", "High-traffic System Testing"],
        "minimum_matches": 1,
    }]
    normalized = normalize_jd_text(
        "Preferred\n- Experience with at least 1 of: Real-time Data Testing, High-traffic System Testing.",
        parser=MockJDParser(payload),
    )
    assert len(normalized["requirements"]) == 1
    assert normalized["requirements"][0]["minimum_matches"] == 1
    assert normalized["requirements"][0]["alternatives"] == ["Real-time Data Testing", "High-traffic System Testing"]


@pytest.mark.parametrize("name", [
    "fintech product testing experience",
    "Kinh nghiệm kiểm thử sản phẩm fintech",
])
def test_industry_review_uses_matching_source_priority_and_deduplicates(name):
    sentence = "Có kinh nghiệm kiểm thử sản phẩm fintech."
    payload = jd()
    payload["requirements"] = [{
        "id": "industry", "criterion": "skills", "priority": "required", "name": name,
    }]
    payload["review_requirements"] = [{
        "id": "existing", "category": "qualitative_experience", "priority": "preferred", "text": sentence,
    }]
    normalized = normalize_jd_text(
        f"Requirements\n- Banking product testing experience.\nPreferred\n- {sentence}",
        parser=MockJDParser(payload),
    )
    assert normalized["requirements"] == []
    assert len(normalized.get("review_requirements", [])) == 1
    assert normalized.get("review_requirements", [])[0]["category"] == "domain_context"
    assert normalized.get("review_requirements", [])[0]["priority"] == "preferred"
    assert normalized.get("review_requirements", [])[0]["text"] == sentence


def test_test_planning_alone_does_not_imply_case_design_or_defect_management():
    payload = jd()
    payload["requirements"] = []
    normalized = normalize_jd_text("Requirements\n- Test planning.", parser=MockJDParser(payload))
    assert [item["canonical_name"] for item in normalized["requirements"]] == ["Test Planning"]


def test_event_driven_architecture_does_not_imply_real_time_or_distributed_systems():
    payload = jd()
    payload["requirements"] = []
    normalized = normalize_jd_text(
        "Preferred\n- Experience with event-driven architecture.", parser=MockJDParser(payload),
    )
    assert [item["canonical_name"] for item in normalized["requirements"]] == ["Event-driven Architecture"]
