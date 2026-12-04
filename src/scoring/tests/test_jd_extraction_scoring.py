"""Synthetic extraction-to-scoring contracts for open families and SQL skills."""
import sys
from pathlib import Path

import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "extract/src"))
from jd_extraction.parser import MockJDParser, normalize_jd_text  # noqa: E402
from src.scoring.rubric import match_detail, score_cv  # noqa: E402
from test_scoring import cv, jd  # noqa: E402
from cv_extraction.stages.stage_02_gemini_enrichment.ai_tools import recover_ai_tools  # noqa: E402


def parsed(source, requirements):
    payload = jd()
    payload["requirements"] = requirements
    return normalize_jd_text(source, parser=MockJDParser(payload))


@pytest.mark.parametrize("required,observed,matched", [
    ("AI Tool", "ChatGPT", True), ("AI Coding Tool", "GitHub Copilot", True),
    ("Kiểm thử phần mềm", "Manual Tester", True),
    ("Manual Tester", "Software Testing", False),
    ("Software Testing Life Cycle", "Mô hình Agile/Scrum", False),
    ("Software Testing Life Cycle", "STLC", True),
])
def test_requested_term_relationships_keep_specialties_and_processes_distinct(required, observed, matched):
    assert match_detail(required, observed, allow_semantic=False)[0] is matched


def test_vietnamese_generic_testing_experience_accepts_dated_manual_role_evidence():
    contract = jd()
    contract["requirements"] = [{"id": "experience", "criterion": "experience", "priority": "required",
        "name": "lĩnh vực kiểm thử phần mềm Experience", "minimum_years": 1,
        "experience_scope": "evidence_scoped", "domain": "lĩnh vực kiểm thử phần mềm"}]
    candidate = cv()
    candidate["work_experience"][0].update(role="Manual Tester", start_date="2024-01", end_date="2025-02",
                                         is_current=False, responsibilities=[])
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"
    candidate["work_experience"][0].update(start_date=None, end_date=None)
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "not_evidenced"


@pytest.mark.parametrize("requirement,source,matched", [
    ("AI Tools", "Skills: ChatGPT.", True),
    ("AI Tool Usage", "Skills: Gemini.", True),
    ("AI Coding Tools", "Skills: GitHub Copilot.", True),
    ("AI Programming Assistant", "AI tools: Cursor IDE.", True),
    ("AI Coding Tools", "Used ChatGPT to generate code and debug Python services.", True),
    ("AI Coding Tools", "Skills: ChatGPT.", False),
    ("AI Tools", "Knowledge of Machine Learning and TensorFlow.", False),
    ("AI Tools", "Never used ChatGPT.", False),
    ("GitHub Copilot", "AI tools: Cursor IDE.", False),
    ("ChatGPT", "Skills: Gemini.", False),
    ("AI Coding Tools", "Skills: VS Code.", False),
])
def test_cv_ai_tool_extraction_is_consumed_by_jd_scoring(requirement, source, matched):
    from src.scoring.semantic import NullSemanticMatcher
    candidate = cv()
    candidate["skills"]["technical_skills"] = []
    candidate["skills"]["tools"] = []
    candidate["work_experience"] = []
    candidate["projects"] = []
    candidate = recover_ai_tools(candidate, source)
    contract = jd()
    contract["requirements"] = [{"id": "ai", "criterion": "tools", "priority": "required", "name": requirement}]
    row = score_cv(candidate, contract, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert (row["status"] == "matched") is matched
    if matched:
        assert row["evidence"]


def test_duty_only_technology_is_actually_used_for_scoring():
    contract = parsed("Responsibilities\nBuild services using Golang and Kafka.\nRequirements\nUse Git.", [])
    candidate = cv()
    candidate["skills"]["technical_skills"] = [{"name": "Golang", "canonical_name": "Golang"}]
    candidate["skills"]["tools"] = []
    candidate["work_experience"] = []
    candidate["projects"] = []
    result = score_cv(candidate, contract)
    rows = {r["requirement"]: r for r in result["requirement_results"]}
    assert rows["Go"]["status"] == "matched"
    assert rows["Kafka"]["status"] != "matched"
    assert rows["Go"]["evidence"][0]["path"] == "skills.technical_skills[0]"


def test_old_persisted_review_flag_no_longer_blocks_scoring_or_mutates_jd():
    contract = jd()
    contract["source"]["scoring_readiness"] = {
        "status": "review_required", "reasons": ["CONDITIONAL_EXPERIENCE_REQUIREMENT"]}
    result = score_cv(cv(), contract)
    assert result["score"] is not None
    assert contract["source"]["scoring_readiness"]["status"] == "review_required"


def test_missing_sql_query_skill_is_recovered_separately_from_database_examples():
    quote = "Write SQL queries against RDBMS (PostgreSQL, MySQL, ...)."
    contract = parsed("Requirements\n" + quote, [
        {"id": "db", "criterion": "tools", "priority": "required", "name": "SQL databases",
         "alternatives": ["PostgreSQL", "MySQL"], "minimum_matches": 1, "source_quote": quote}])
    assert {(item["criterion"], item["canonical_name"]) for item in contract["requirements"]} == {
        ("skills", "SQL Querying"), ("tools", "Relational Database")}
    candidate = cv()
    candidate["skills"]["technical_skills"] = []
    candidate["skills"]["tools"] = [{"name": "SQL Server", "canonical_name": "SQL Server"}]
    candidate["work_experience"] = []
    candidate["projects"] = []
    scored = score_cv(candidate, contract)
    statuses = {item["requirement"]: item["status"] for item in scored["requirement_results"]}
    assert statuses["Relational Database"] == "matched"
    assert statuses["SQL Querying"] != "matched"
    candidate["skills"]["technical_skills"] = [{"name": "SQL", "canonical_name": "SQL"}]
    scored = score_cv(candidate, contract)
    assert all(item["status"] == "matched" for item in scored["requirement_results"])


def test_equivalent_api_tool_is_matchable_without_literal_equivalent_tool_option():
    quote = "Use Postman or an equivalent API testing tool."
    contract = parsed("Requirements\n" + quote, [{"id": "tool", "criterion": "tools",
        "priority": "required", "name": "Postman", "alternatives": ["Postman", "equivalent tool"],
        "minimum_matches": 1, "source_quote": quote}])
    assert contract["requirements"][0]["canonical_name"] == "API Testing Tool"
    assert contract["requirements"][0]["alternatives"] == []
    candidate = cv()
    candidate["skills"]["tools"] = [{"name": "Insomnia", "canonical_name": "Insomnia"}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"


def test_explicit_named_api_tool_choice_is_not_relaxed_to_an_open_family():
    quote = "Use either Postman or SoapUI."
    contract = parsed("Requirements\n" + quote, [{"id": "tool", "criterion": "tools",
        "priority": "required", "name": "API tools", "alternatives": ["Postman", "SoapUI"],
        "minimum_matches": 1, "source_quote": quote}])
    assert contract["requirements"][0]["alternatives"] == ["Postman", "SoapUI"]
    candidate = cv()
    candidate["skills"]["tools"] = [{"name": "Insomnia", "canonical_name": "Insomnia"}]
    candidate["work_experience"] = []
    candidate["projects"] = []
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] != "matched"


def test_api_testing_competency_is_separate_from_its_open_tool_choice():
    quote = "Thành thạo Postman (hoặc công cụ tương đương) trong kiểm thử API."
    contract = parsed("Requirements\n" + quote, [{"id":"api-tool", "criterion":"tools",
        "priority":"required", "name":"Postman", "source_quote":quote}])
    assert {(item["criterion"], item["canonical_name"]) for item in contract["requirements"]} == {
        ("tools", "API Testing Tool"), ("skills", "API Testing")}


@pytest.mark.parametrize("degree,major,matched", [
    ("College degree", "Computer Science", True),
    ("Bachelor degree", "Information Systems", True),
    ("High School", "Computer Science", False),
    ("Bachelor degree", "Architecture", False),
])
def test_nested_major_choices_do_not_bypass_the_degree_threshold(degree, major, matched):
    quote = "- Completed College/Bachelor degree in:\n- Computer Science\n- Information Systems"
    contract = parsed("Requirements\n- Completed College/Bachelor degree in:\n  - Computer Science\n  - Information Systems", [{
        "id":"education", "criterion":"education", "priority":"required", "name":"College/Bachelor degree",
        "degree":"College/Bachelor", "alternatives":["Computer Science", "Information Systems"],
        "minimum_matches":1, "source_quote":quote}])
    candidate = cv()
    candidate["education"] = [{"degree":degree, "major":major}]
    row = score_cv(candidate, contract)["requirement_results"][0]
    assert (row["status"] == "matched") is matched


def test_redacted_required_technology_scores_known_facts_without_guessing_hidden_names():
    quote = "Use [protected info] and NestJS."
    contract = parsed("Requirements\n" + quote, [{"id":"framework", "criterion":"tools",
        "priority":"required", "name":"NestJS", "source_quote":quote}])
    assert "REDACTED_QUALIFICATION_SOURCE" in contract["source"]["scoring_readiness"]["reasons"]
    assert "score" in score_cv(cv(), contract)


def test_redacted_duty_does_not_make_complete_qualifications_unusable():
    contract = parsed("Responsibilities\nMaintain [protected info].\nRequirements\nUse Git.", [{
        "id":"git", "criterion":"tools", "priority":"required", "name":"Git", "source_quote":"Use Git."}])
    assert contract["source"]["scoring_readiness"]["status"] == "ready"


@pytest.mark.parametrize("end,role,matched", [
    ("2025-04", "Backend Developer", False),
    ("2025-07", "Backend Developer", True),
    ("2025-12", "Frontend Developer", False),
])
def test_six_month_backend_threshold_uses_dated_role_evidence(end, role, matched):
    contract = parsed("Requirements\nCó từ 06 tháng đến 02 năm kinh nghiệm Backend.", [])
    candidate = cv()
    candidate["work_experience"][0].update(role=role, start_date="2025-01", end_date=end,
                                         date_precision="month", responsibilities=[])
    candidate["projects"] = []
    result = score_cv(candidate, contract)
    assert (result["requirement_results"][0]["status"] == "matched") is matched


@pytest.mark.parametrize("candidate,expected", [
    ("SQL", True), ("PostgreSQL", False), ("SQL Server", False),
    ("used SQL Server for storage", False), ("wrote SQL queries", True),
    ("optimized queries against PostgreSQL", True), ("T-SQL", True),
    ("MongoDB queries", False), ("SQL injection testing", False),
])
def test_sql_querying_requires_query_evidence_instead_of_only_a_product(candidate, expected):
    assert match_detail("SQL Querying", candidate, allow_semantic=False)[0] is expected


def test_same_named_tool_can_be_evidenced_in_the_cv_technical_skill_collection():
    candidate = cv()
    candidate["skills"]["tools"] = []
    candidate["skills"]["technical_skills"] = [{"name": "Insomnia", "canonical_name": "Insomnia"}]
    candidate["work_experience"] = []
    candidate["projects"] = []
    contract = jd()
    contract["requirements"] = [{"id": "api", "criterion": "tools", "priority": "required", "name": "API Testing Tool"}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"


def test_multi_role_experience_diagnostic_does_not_block_scoring():
    source = "Experience:\n- QA Engineer: 3-4 years\n- Junior QA Engineer: 0-1 years"
    contract = parsed(source, [
        {"id":"qa", "criterion":"experience", "priority":"required", "name":"QA Engineer", "minimum_years":3, "source_quote":"- QA Engineer: 3-4 years"},
        {"id":"jr", "criterion":"experience", "priority":"required", "name":"Junior QA Engineer", "minimum_years":0, "source_quote":"- Junior QA Engineer: 0-1 years"},
    ])
    assert "score" in score_cv(cv(), contract)
    # A recruiter-authored structured configuration has a fresh, explicit role/threshold.
    manual = jd()
    manual["source"] = {"type":"structured", "parser":"structured-form", "confidence":1.0}
    assert score_cv(cv(), manual)["requirement_results"]


def test_source_truncation_diagnostic_does_not_block_valid_scoring():
    contract = parsed("Requirements\n- API testing.\n- Remaining requirements are truncated.", [
        {"id":"api", "criterion":"skills", "priority":"required", "name":"API Testing"}])
    assert "score" in score_cv(cv(), contract)


def test_extraction_contract_is_usable_by_all_six_scoring_axes():
    source = "Requirements\n3 years of experience.\nSQL.\nAPI testing tool.\nBachelor in Computer Science.\nISTQB certification.\nEnglish B2."
    contract = parsed(source, [
        {"id":"years", "criterion":"experience", "priority":"required", "name":"Work Experience", "minimum_years":3, "experience_scope":"overall"},
        {"id":"sql", "criterion":"skills", "priority":"required", "name":"SQL Querying"},
        {"id":"tools", "criterion":"tools", "priority":"required", "name":"API Testing Tool"},
        {"id":"edu", "criterion":"education", "priority":"required", "name":"Bachelor", "degree":"Bachelor", "major":"Computer Science"},
        {"id":"cert", "criterion":"certifications", "priority":"required", "name":"ISTQB"},
        {"id":"language", "criterion":"languages", "priority":"required", "language":"English", "minimum_cefr":"B2"},
    ])
    candidate = cv()
    candidate["skills"]["technical_skills"] = [{"name":"SQL", "canonical_name":"SQL"}]
    candidate["skills"]["tools"] = [{"name":"Insomnia", "canonical_name":"Insomnia"}]
    candidate["education"] = [{"degree":"Bachelor", "major":"Computer Science"}]
    candidate["certifications"] = [{"name":"ISTQB Foundation"}]
    candidate["skills"]["languages"] = [{"language":"English", "cefr":"B2"}]
    result = score_cv(candidate, contract)
    assert set(result["active_criteria"]) == {"experience","skills","tools","education","certifications","languages"}
    assert all(item["status"] == "matched" for item in result["requirement_results"])
