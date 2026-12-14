"""Synthetic regressions for negated evidence and overlapping employment."""
from copy import deepcopy
import unicodedata

import pytest

from src.scoring.rubric import match_detail, score_cv
from src.scoring.semantic import NullSemanticMatcher, MappingSemanticMatcher
from test_scoring import cv, jd
from src.scoring import rubric


@pytest.mark.parametrize("domain,role,responsibility", [
    ("phát triển backend", "Frontend Developer", "Phát triển giao diện web bằng React."),
    ("Backend development", "Frontend Developer", "Developed frontend screens and responsive layouts."),
    ("Backend", "Frontend Developer", "Tích hợp RESTful API với backend."),
    ("Backend", "Frontend Developer", "Phát triển giao diện tích hợp với backend."),
    ("Backend", "Frontend Developer", "Built frontend pages that call backend APIs."),
    ("Backend", "Frontend Developer", "Không phát triển backend; xây dựng giao diện React."),
    ("Frontend development", "Backend Developer", "Built backend services consumed by the frontend."),
    ("Automation Testing", "Manual Tester", "Performed manual testing and reported defects."),
])
@pytest.mark.parametrize("choice", [False, True])
def test_scoped_experience_rejects_shared_words_and_integration_mentions(domain, role, responsibility, choice):
    candidate = cv()
    candidate["work_experience"][0].update(role=role, start_date="2020-01", end_date="2022-12",
        date_precision="month", responsibilities=[{"text": responsibility}])
    requirement = {"id": "scoped", "criterion": "experience", "priority": "required",
        "name": domain, "domain": domain, "minimum_years": 1, "experience_scope": "evidence_scoped"}
    if choice:
        requirement.update(alternatives=[domain], minimum_matches=1)
    job = jd()
    job["requirements"] = [requirement]
    result = score_cv(candidate, job, semantic_matcher=NullSemanticMatcher())
    row = result["requirement_results"][0]
    assert row["status"] != "matched"
    assert row["evidence"] == []
    assert result["axis_scores"]["experience"] == 0


@pytest.mark.parametrize("role,responsibility", [
    ("Backend Developer", "Maintained production services."),
    ("Frontend Developer", "Built backend services with Python."),
    ("Frontend Developer", "Phát triển các dịch vụ backend bằng Python."),
])
def test_scoped_experience_accepts_backend_role_or_explicit_backend_work(role, responsibility):
    candidate = cv()
    candidate["work_experience"][0].update(role=role, start_date="2020-01", end_date="2022-12",
        date_precision="month", responsibilities=[{"text": responsibility}])
    job = jd()
    job["requirements"] = [{"id": "backend", "criterion": "experience", "priority": "required",
        "name": "Kinh nghiệm phát triển backend", "domain": "phát triển backend",
        "minimum_years": 1, "experience_scope": "evidence_scoped"}]
    row = score_cv(candidate, job, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert row["status"] == "matched"
    assert row["experience_comparison"]["observed_years"] == 3


def test_scoped_experience_counts_only_relevant_work_periods():
    candidate = cv()
    candidate["projects"] = []
    candidate["work_experience"] = [
        {"id": "front", "role": "Frontend Developer", "start_date": "2020-01", "end_date": "2022-12",
         "responsibilities": [{"text": "Phát triển giao diện và tích hợp API với backend."}]},
        {"id": "back", "role": "Backend Developer", "start_date": "2023-01", "end_date": "2023-06",
         "responsibilities": [{"text": "Built backend services."}]},
    ]
    job = jd()
    job["requirements"] = [{"id": "backend", "criterion": "experience", "priority": "required",
        "name": "phát triển backend", "domain": "phát triển backend", "minimum_years": 1,
        "experience_scope": "evidence_scoped"}]
    result = score_cv(candidate, job, semantic_matcher=NullSemanticMatcher())
    row = result["requirement_results"][0]
    assert row["status"] == "not_matched"
    assert row["experience_comparison"]["observed_years"] == 0.5
    assert row["experience_comparison"]["source_paths"] == ["work_experience[1]"]
    assert result["axis_scores"]["experience"] == 50


def test_scoped_experience_excludes_blocked_backend_responsibility():
    candidate = cv()
    candidate["work_experience"][0].update(role="Frontend Developer", start_date="2020-01",
        end_date="2022-12", responsibilities=[{"text": "Built backend services."}])
    candidate["uncertain_fields"] = [{"path": "work_experience[0].responsibilities[0]", "scoring_allowed": False}]
    job = jd()
    job["requirements"] = [{"id": "backend", "criterion": "experience", "priority": "required",
        "name": "Backend", "domain": "Backend", "minimum_years": 1, "experience_scope": "evidence_scoped"}]
    row = score_cv(candidate, job, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert row["status"] == "not_evidenced"
    assert row["evidence"] == []




def test_alias_chain_is_flattened_before_pair_and_phrase_matching(monkeypatch):
    aliases = rubric._resolve_alias_targets({
        "manual test": "kiểm thử thủ công", "kiểm thử thủ công": "manual testing"})
    assert set(aliases.values()) == {"manual testing"}
    monkeypatch.setattr(rubric, "_ALIAS_TABLE", aliases)
    monkeypatch.setattr(rubric, "_ALIAS_PATTERN", rubric._boundary_pattern(list(set(aliases) | set(aliases.values()))))
    for expected in ("manual test", "kiểm thử thủ công", "manual testing"):
        for observed in ("manual test", "kiểm thử thủ công", "manual testing"):
            assert match_detail(expected, observed, allow_semantic=False)[:2] == (True, "exact_or_alias")
        assert match_detail(expected, "Performed manual test on a web portal.", allow_semantic=False)[0]


def test_alias_graph_handles_long_chains_self_references_and_cycles_without_recursion():
    assert rubric._resolve_alias_targets({"a": "b", "b": "a", "c": "b", "d": "d"}) == {
        "a": "a", "b": "a", "c": "a", "d": "d"}
    chain = {f"term-{i}": f"term-{i+1}" for i in range(1500)}
    assert set(rubric._resolve_alias_targets(chain).values()) == {"term-1500"}


def test_canonical_targets_are_not_rewritten_by_shorter_alias_substrings(monkeypatch):
    aliases = rubric._resolve_alias_targets({"software testing": "qa", "stlc": "software testing life cycle"})
    monkeypatch.setattr(rubric, "_ALIAS_TABLE", aliases)
    monkeypatch.setattr(rubric, "_ALIAS_PATTERN", rubric._boundary_pattern(list(set(aliases) | set(aliases.values()))))
    canonical = rubric._canonical_phrase("STLC")
    assert canonical == "software testing life cycle"
    assert rubric._canonical_phrase(canonical) == canonical


@pytest.mark.parametrize("requirement,evidence,matched", [
    ("Kiểm thử", "manual testing", True),
    ("Kiểm thử", "API testing", True),
    ("Kiểm Soát Chất Lượng Sản Phẩm Số", "Manual Tester", True),
    ("Manual Testing", "Kiểm thử", False),
    ("Manual Testing", "Automation Testing", False),
    ("Kiểm thử", "No manual testing experience", False),
    ("Power Apps", "Microsoft Dynamics", False),
    ("Power Automate", "Power Apps", False),
    ("SecOps", "DevSecOps", False),
    ("Đánh giá chất lượng phần mềm", "System Testing", True),
    ("Software Quality Evaluation", "Kiểm thử hệ thống", True),
    ("Đánh giá chất lượng phần mềm", "Performed system testing before release.", True),
    ("Đánh giá chất lượng phần mềm", "No system testing experience", False),
    ("System Testing", "Đánh giá chất lượng phần mềm", False),
])
def test_broad_testing_accepts_specialties_without_equating_siblings(requirement, evidence, matched):
    assert match_detail(requirement, evidence, allow_semantic=False)[0] is matched


def test_high_semantic_similarity_does_not_reverse_a_capability_relationship():
    matcher = MappingSemanticMatcher({("system testing", "software quality assessment"): 1.0})
    assert not match_detail("System Testing", "Đánh giá chất lượng phần mềm", semantic_matcher=matcher)[0]


def test_system_testing_provides_scoreable_evidence_for_general_quality_assessment():
    candidate = cv()
    candidate["skills"]["technical_skills"] = [{"name": "System Testing", "canonical_name": "System Testing"}]
    candidate["skills"]["tools"] = []
    candidate["work_experience"] = []
    candidate["projects"] = []
    contract = jd()
    contract["requirements"] = [{"id": "quality", "criterion": "skills", "priority": "required",
                                 "name": "Đánh giá chất lượng phần mềm"}]
    row = score_cv(candidate, contract, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert row["status"] == "matched"
    assert row["evidence"][0]["path"] == "skills.technical_skills[0]"
    assert row["evidence"][0]["match_tier"] == "capability_group"


def test_vietnamese_decomposed_unicode_uses_the_same_aliases():
    phrase = unicodedata.normalize("NFD", "Kiểm thử")
    assert match_detail(phrase, "manual testing", allow_semantic=False)[0]


@pytest.mark.parametrize("requirement,evidence,matched", [
    ("MS Office", "Microsoft Excel", True),
    ("Microsoft Office", "MS Excel", True),
    ("MS Office", "Microsoft Word", True),
    ("Microsoft Office Suite", "Microsoft PowerPoint", True),
    ("MS Office", "Used Microsoft Excel to prepare test reports.", True),
    ("Microsoft Excel", "MS Office", False),
    ("Microsoft Word", "Microsoft Excel", False),
    ("Microsoft Excel", "Microsoft Word", False),
    ("MS Office", "No experience with Microsoft Excel", False),
    ("MS Office", "Postman", False),
    ("MS Office", "Microsoft Teams", False),
])
def test_office_suite_accepts_member_evidence_without_equating_products(requirement, evidence, matched):
    assert match_detail(requirement, evidence, allow_semantic=False)[0] is matched


def test_office_requirement_scores_excel_with_original_evidence_for_highlighting():
    candidate = cv()
    candidate["skills"]["technical_skills"] = []
    candidate["skills"]["tools"] = [{"name": "Microsoft Excel"}]
    candidate["work_experience"] = []
    candidate["projects"] = []
    contract = jd()
    contract["requirements"] = [{"id": "office", "criterion": "tools", "priority": "required",
                                 "name": "MS Office"}]
    row = score_cv(candidate, contract, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert row["status"] == "matched"
    assert row["evidence"][0]["match_tier"] == "capability_group"
    assert row["evidence"][0]["path"] == "skills.tools[0]"


@pytest.mark.parametrize("requirement,evidence", [
    ("Test Case Design", "Thiết kế ca kiểm thử"),
    ("Test Case Design", "thiet ke cac ca kiem thu"),
    ("Test Case Design", "testcase design"),
    ("Manual Testing", "kiem thu thu cong"),
    ("Regression Testing", "test hoi quy"),
    ("Integration Testing", "kiểm tra tích hợp"),
    ("Software Testing Life Cycle", "vong doi kiem thu phan mem"),
    ("SQL Querying", "viết truy vấn SQL"),
    ("BVT", "build verification testing"),
    ("Jira", "Atlassian Jira Software"),
    ("Postman", "Postman API Client"),
])
def test_collected_spellings_match_in_both_directions_without_a_model(requirement, evidence):
    assert match_detail(requirement, evidence, allow_semantic=False)[:2] == (True, "exact_or_alias")
    assert match_detail(evidence, requirement, allow_semantic=False)[:2] == (True, "exact_or_alias")


@pytest.mark.parametrize("requirement,evidence,matched", [
    ("Non-functional Testing", "compatibility tests", True),
    ("Compatibility Testing", "Non-functional Testing", False),
    ("Software Testing", "whitebox testing", True),
    ("White Box Testing", "Software Testing", False),
    ("API Testing", "Postman API Client", False),
    ("SQL Querying", "Microsoft SQL Server Database", False),
    ("Manual Testing", "test tu dong", False),
    ("Test Case Design", "No experience with designing test cases", False),
    ("API Testing", "Performed Postman API testing", True),
    ("API Testing", "Performed SoapUI API testing", True),
    ("Selenium", "Postman API Client", False),
    ("Postman", "SoapUI tool", False),
])
def test_collected_variants_keep_scope_product_and_negation_guards(requirement, evidence, matched):
    assert match_detail(requirement, evidence, allow_semantic=False)[0] is matched


def test_new_vietnamese_alias_produces_score_and_original_evidence_path():
    candidate = cv()
    candidate["skills"]["technical_skills"] = [{"name": "Thiết kế ca kiểm thử"}]
    candidate["skills"]["tools"] = []
    candidate["work_experience"] = []
    candidate["projects"] = []
    contract = jd()
    contract["requirements"] = [{"id": "design", "criterion": "skills", "priority": "required",
                                 "name": "Test Case Design"}]
    row = score_cv(candidate, contract, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert row["status"] == "matched"
    assert row["evidence"][0]["match_tier"] == "exact_or_alias"
    assert row["evidence"][0]["path"] == "skills.technical_skills[0]"


@pytest.mark.parametrize("requirement,text,expected", [
    ("API Testing", "No experience with API testing", False),
    ("SQL Querying", "No SQL querying experience", False),
    ("Kafka", "Have not used Kafka", False),
    ("Kafka", "Chưa từng sử dụng Kafka", False),
    ("Python", "No experience with Java, Python or C#", False),
    ("RabbitMQ", "No Kafka experience, but used RabbitMQ", True),
    ("SQL Querying", "Wrote SQL queries with no errors", True),
    ("NoSQL", "NoSQL", True),
    ("Kafka", "Not only Kafka but also RabbitMQ", True),
    ("Kafka", "Worked on Kafka without errors", True),
    ("API Testing", "Performed API testing for endpoints that were not returning data", True),
    ("RabbitMQ", "Built RabbitMQ without Kafka", True),
    ("Kafka", "Built RabbitMQ without Kafka", False),
    ("SQL Querying", "Wrote SQL queries without losing data", True),
])
def test_positive_evidence_cannot_be_created_from_negation(requirement, text, expected):
    assert match_detail(requirement, text, semantic_matcher=NullSemanticMatcher())[0] is expected


@pytest.mark.parametrize("periods,minimum,expected", [
    ([("2020-01", "2022-01"), ("2020-01", "2022-01")], 3, False),
    ([("2020-01", "2022-01"), ("2021-01", "2023-01")], 4, False),
    ([("2017-01", "2019-01"), ("2021-01", "2023-01")], 4, True),
    ([("2020-01", "2021-01"), ("2021-01", "2022-01")], 2.1, False),
])
@pytest.mark.parametrize("choice", [False, True])
def test_scoped_years_count_calendar_time_once(periods, minimum, expected, choice):
    candidate = cv()
    record = candidate["work_experience"][0]
    candidate["work_experience"] = [dict(deepcopy(record), id=f"work-{index}", role="Backend Developer",
        start_date=start, end_date=end, date_precision="month") for index, (start, end) in enumerate(periods)]
    candidate["projects"] = []
    contract = jd()
    req = {"id":"backend", "criterion":"experience", "priority":"required", "name":"Backend",
           "minimum_years":minimum, "experience_scope":"evidence_scoped"}
    if choice:
        req.update(alternatives=["Backend", "QA"], minimum_matches=1)
    contract["requirements"] = [req]
    row = score_cv(candidate, contract, semantic_matcher=NullSemanticMatcher())["requirement_results"][0]
    assert (row["status"] == "matched") is expected


class _RecordingSemanticMatcher:
    available = True
    backend_name = "test:recording"

    def __init__(self, pairs: dict[tuple[str, str], float]) -> None:
        self.pairs = pairs
        self.calls: list[tuple[str, str]] = []

    def warm(self, texts) -> None:
        return None

    def similarity(self, left: str, right: str) -> float:
        self.calls.append((left, right))
        return self.pairs.get((left, right), 0.0)


def test_short_acronyms_are_never_sent_to_semantic_tier():
    matcher = _RecordingSemanticMatcher({
        ("sdlc", "uat"): 0.95,
        ("abcd", "pqrs"): 0.95,
        ("software development life cycle", "user acceptance testing"): 0.22,
    })
    assert match_detail("SDLC", "User Acceptance Testing", allow_semantic=True, semantic_matcher=matcher)[0] is False
    assert ("sdlc", "uat") not in matcher.calls
    assert match_detail("SDLC", "UAT", allow_semantic=True, semantic_matcher=matcher)[0] is False
    assert match_detail("ABCD", "PQRS", allow_semantic=True, semantic_matcher=matcher)[0] is False
    assert ("abcd", "pqrs") not in matcher.calls


@pytest.mark.parametrize("requirement,evidence", [
    ("SDLC", "Software Development Life Cycle"),
    ("SDLC", "Vòng đời phát triển phần mềm"),
    ("SDLC", "Quy trình phát triển phần mềm"),
    ("UAT", "User Acceptance Testing"),
])
def test_sdlc_and_uat_aliases_still_match_deterministically(requirement, evidence):
    assert match_detail(requirement, evidence, allow_semantic=False)[:2] == (True, "exact_or_alias")
    assert match_detail(evidence, requirement, allow_semantic=False)[:2] == (True, "exact_or_alias")


@pytest.mark.parametrize("requirement,evidence", [
    ("Gitflow", "Tracked defects using Jira and Azure DevOps"),
    ("OpenID Connect", "OpenAI"),
    ("Database Design", "Data Structures"),
    ("Database Migration", "Automated data entry for uploaded files"),
    ("AI-assisted Coding", "Advanced Algorithms"),
    ("AI-assisted Coding", "Built an AI recommendation service"),
    ("Unit Testing", "Manual Testing"),
    ("Design Patterns", "Designed web application features"),
    ("Merge Request / Code Review Workflow", "Analyzed operational workflows"),
    ("Test Code Implementation", "Designed manual test cases"),
    ("Test Planning", "Executed existing test cases"),
    ("Test Case Design Techniques", "Manual Testing"),
    ("RESTful API", "API Testing"),
    ("Web Operation Principles", "Implemented webhook handlers"),
    ("Requirement Analysis", "Performed regression testing"),
    ("Requirement Analysis and Test Coverage", "Analyzed requirements with the team"),
    ("Database Design and SQL Query Optimization", "Designed relational database schemas"),
])
def test_semantic_nearness_cannot_supply_missing_requirement_scope(requirement, evidence):
    matcher = MappingSemanticMatcher({(requirement, evidence): 0.99})
    assert not match_detail(requirement, evidence, semantic_matcher=matcher)[0]


@pytest.mark.parametrize("requirement,evidence", [
    ("Database Design", "Created normalized relational schemas and table relationships"),
    ("Database Migration", "Moved existing SQL records between database schemas"),
    ("Unit Testing", "Wrote isolated tests for individual functions"),
    ("Design Patterns", "Applied singleton and observer approaches in application code"),
    ("AI-assisted Coding", "Used Copilot to draft application code and fix errors"),
    ("Test Code Implementation", "Programmed testing scripts to exercise application behavior"),
    ("Test Planning", "Scheduled QA activities and allocated testing resources"),
    ("Test Case Design", "Authored QA scenarios from business requirements"),
    ("Test Case Design Techniques", "Derived test scenarios using equivalence classes and edge values"),
    ("Web Operation Principles", "Traced HTTP requests from browser to server and explained response handling"),
    ("Requirement Analysis", "Reviewed specifications and clarified ambiguous business rules"),
])
def test_semantic_paraphrases_with_concrete_scope_remain_eligible(requirement, evidence):
    matcher = MappingSemanticMatcher({(requirement, evidence): 0.90})
    matched, tier, _ = match_detail(requirement, evidence, semantic_matcher=matcher)
    assert matched
    assert tier == "semantic"


def test_semantic_span_cannot_borrow_scope_from_a_different_clause():
    matcher = MappingSemanticMatcher({("database design", "designed data structures"): 0.99})
    assert not match_detail(
        "Database Design", "Designed data structures; reviewed database logs",
        semantic_matcher=matcher,
    )[0]
