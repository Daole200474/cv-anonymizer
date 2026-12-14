from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.scoring.jd import DEFAULT_WEIGHTS, JDValidationError, MockJDParser, normalize_jd_text, validate_jd
from src.scoring.report import build_ranking_html
from src.scoring.rubric import match_detail, score_cv, score_directory
from src.scoring.semantic import MappingSemanticMatcher, NullSemanticMatcher


def jd() -> dict:
    return {
        "jd_id": "synthetic-qa-001",
        "job_profile": {"title": "QA Engineer", "role": "Manual Tester", "target_level": None},
        "requirements": [
            {"id": "skill-api", "criterion": "skills", "priority": "required", "name": "API testing"},
            {"id": "tool-postman", "criterion": "tools", "priority": "required", "name": "Postman"},
            {"id": "experience", "criterion": "experience", "priority": "required", "minimum_years": 2},
            {"id": "skill-regression", "criterion": "skills", "priority": "preferred", "name": "Regression testing"},
            {"id": "tool-jira", "criterion": "tools", "priority": "preferred", "name": "Jira"},
        ],
        "responsibilities": [], "weights": DEFAULT_WEIGHTS,
        "scoring_policy": {}, "uncertain_fields": [],
        "source": {"type": "json", "parser": "manual", "confidence": 1.0},
    }


def cv() -> dict:
    return {
        "document_id": "candidate-001",
        "extraction_metadata": {"anonymized_input": True, "extracted_at": "2026-01-01T00:00:00Z", "reader": "synthetic", "llm_enriched": False},
        "candidate_profile": {
            "target_role": {"value": "Manual Tester", "inferred": False, "confidence": 1.0, "evidence_ids": []},
            "total_years_experience": {"value": 3, "derived": True, "basis": "synthetic", "evidence_ids": []},
        },
        "skills": {
            "technical_skills": [{"name": "API testing", "canonical_name": "API testing"}, {"name": "Regression testing", "canonical_name": "Regression testing"}],
            "tools": [{"name": "Postman", "canonical_name": "Postman"}, {"name": "Jira", "canonical_name": "Jira"}],
            "languages": [],
        },
        "work_experience": [{"id": "work-1", "role": "Manual Tester", "start_date": None, "end_date": None, "is_current": False, "date_precision": "unknown", "employment_type": None, "responsibilities": [{"text": "API testing", "lang": None, "evidence_ids": []}], "evidence_ids": []}],
        "projects": [{"id": "project-1", "source_type": "work", "work_experience_id": "work-1", "label": "API quality project", "domains": ["API testing"], "start_date": None, "end_date": None, "is_current": False, "date_precision": "unknown", "technologies": [{"name": "Postman", "canonical_name": "Postman"}], "responsibilities": []}],
        "education": [], "certifications": [], "awards": [], "publications": [], "evidence": [], "uncertain_fields": [],
    }


def test_jd_validation_requires_weights_sum_to_one():
    payload = jd()
    payload["weights"] = {**DEFAULT_WEIGHTS, "skills": 0.2}
    with pytest.raises(JDValidationError):
        validate_jd(payload)


def test_txt_parser_normalizes_mock_payload_and_overrides_weights():
    parsed = normalize_jd_text("Need a tester", parser=MockJDParser(jd()), weights=DEFAULT_WEIGHTS)
    assert parsed["jd_id"] == "synthetic-qa-001"
    assert parsed["source"]["parser"] == "mock"


def test_txt_parser_uses_default_weights_when_not_overridden():
    parsed = normalize_jd_text("Need a tester", parser=MockJDParser(jd()))
    assert parsed["weights"] == DEFAULT_WEIGHTS
    assert parsed["source"]["weights_source"] == "default"


def test_txt_parser_accepts_string_source_metadata():
    class StringSourceParser:
        def parse(self, text):
            value = jd()
            value["source"] = "synthetic fixture"
            return value

    parsed = normalize_jd_text("Need a tester", parser=StringSourceParser())
    assert parsed["source"]["note"] == "synthetic fixture"


def test_score_is_deterministic_and_contains_evidence():
    first = score_cv(cv(), jd())
    second = score_cv(cv(), jd())
    assert first == second
    assert first["score"] > 0
    assert "skills: API testing" in first["evidence"]
    assert "skills: API testing" in first["comment"]["strengths"]


def test_review_only_requirements_never_change_deterministic_score():
    baseline = score_cv(cv(), jd())
    payload = jd()
    payload["review_requirements"] = [
        {
            "id": "teamwork",
            "category": "soft_skill",
            "priority": "required",
            "text": "Kỹ năng làm việc nhóm tốt",
        }
    ]
    reviewed = score_cv(cv(), payload)
    assert reviewed["score"] == baseline["score"]
    assert all(item["id"] != "teamwork" for item in reviewed["requirement_results"])


def test_skill_choice_group_requires_only_the_stated_number_of_alternatives():
    scoring_jd = jd()
    scoring_jd["requirements"].append({
        "id": "two-of-three-languages",
        "criterion": "skills",
        "priority": "required",
        "alternatives": ["TypeScript", "Python", "Rust"],
        "minimum_matches": 2,
    })
    payload = cv()
    payload["skills"]["technical_skills"].extend([
        {"name": "TypeScript", "canonical_name": "TypeScript"},
        {"name": "Python", "canonical_name": "Python"},
    ])
    result = score_cv(payload, scoring_jd)
    group = next(item for item in result["requirement_results"] if item["id"] == "two-of-three-languages")
    assert group["status"] == "matched"
    assert group["matched_alternatives"] == ["TypeScript", "Python"]

    payload["skills"]["technical_skills"] = payload["skills"]["technical_skills"][:-1]
    result = score_cv(payload, scoring_jd)
    group = next(item for item in result["requirement_results"] if item["id"] == "two-of-three-languages")
    assert group["status"] == "not_matched"


def test_issue_tracking_capability_accepts_jira_equivalent_tool_evidence():
    payload = cv()
    payload["skills"]["tools"] = [{"name": "Azure DevOps", "canonical_name": "Azure DevOps"}]
    scoring_jd = jd()
    scoring_jd["requirements"].append({
        "id": "issue-tracking", "criterion": "tools", "priority": "required",
        "name": "Issue Tracking / Defect Management Tool",
    })
    result = score_cv(payload, scoring_jd)
    requirement = next(item for item in result["requirement_results"] if item["id"] == "issue-tracking")
    assert requirement["status"] == "matched"
    assert requirement["evidence"][0]["value"] == "azure devops"


def test_experience_choice_group_requires_dated_evidence_for_an_option():
    payload = cv()
    payload["work_experience"][0].update({
        "role": "Python Developer", "start_date": "2020-01", "end_date": "2023-01",
        "date_precision": "month", "responsibilities": [{"text": "Built backend services with Python", "lang": None, "evidence_ids": []}],
    })
    scoring_jd = jd()
    scoring_jd["requirements"].append({
        "id": "java-or-python", "criterion": "experience", "priority": "required",
        "name": "Backend development", "minimum_years": 2, "experience_scope": "evidence_scoped",
        "alternatives": ["Java", "Python"], "minimum_matches": 1,
    })
    group = next(item for item in score_cv(payload, scoring_jd)["requirement_results"] if item["id"] == "java-or-python")
    assert group["status"] == "matched"
    assert group["matched_alternatives"] == ["Python"]


def test_regression_all_six_criteria_scored_when_jd_has_all():
    scoring_jd = jd()
    scoring_jd["requirements"].extend([
        {"id": "edu-1", "criterion": "education", "priority": "required", "degree": "bachelor"},
        {"id": "cert-1", "criterion": "certifications", "priority": "required", "name": "ISTQB"},
        {"id": "lang-1", "criterion": "languages", "priority": "required", "language": "English"},
    ])
    payload = cv()
    payload["education"] = [{"degree": "Bachelor of IT", "major": "Computer Science"}]
    payload["certifications"] = [{"name": "ISTQB Foundation"}]
    payload["skills"]["languages"] = [{"language": "English", "proficiency": "professional"}]

    result = score_cv(payload, scoring_jd)
    assert set(result["active_criteria"]) == {"experience", "skills", "tools", "education", "certifications", "languages"}
    assert "projects" not in result["axis_scores"]
    assert "projects" not in result["criteria"]
    assert abs(sum(result["effective_weights"].values()) - 1.0) < 1e-5
    assert result["score"] is not None


def test_regression_missing_criteria_marked_not_applicable_and_renormalized():
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "skill-api", "criterion": "skills", "priority": "required", "name": "API testing"},
        {"id": "tool-postman", "criterion": "tools", "priority": "required", "name": "Postman"},
    ]
    result = score_cv(cv(), scoring_jd)
    assert result["criteria"]["education"]["score"] is None
    assert result["criteria"]["experience"]["score"] is None
    assert result["criteria"]["certifications"]["score"] is None
    assert result["criteria"]["languages"]["score"] is None
    assert set(result["active_criteria"]) == {"skills", "tools"}
    assert abs(sum(result["effective_weights"].values()) - 1.0) < 1e-5
    assert result["effective_weights"]["education"] == 0.0
    assert result["score"] == 100.0


def test_regression_jd_with_legacy_projects_ignored():
    scoring_jd = jd()
    scoring_jd["requirements"].append({"id": "legacy-proj", "criterion": "projects", "priority": "required", "domain": "Fintech"})
    result = score_cv(cv(), scoring_jd)
    assert "projects" not in result["criteria"]
    assert "projects" not in result["axis_scores"]
    assert all(r["criterion"] != "projects" for r in result["requirement_results"])


def test_regression_cv_with_projects_does_not_affect_scoring():
    scoring_jd = jd()
    cv_clean = cv()
    cv_clean["projects"] = []
    res_clean = score_cv(cv_clean, scoring_jd)

    cv_with_proj = cv()
    cv_with_proj["projects"] = [
        {
            "id": "proj-1",
            "source_type": "work",
            "work_experience_id": "work-1",
            "label": "Massive Banking App",
            "domains": ["Fintech"],
            "start_date": None,
            "end_date": None,
            "is_current": False,
            "date_precision": "unknown",
            "technologies": [],
            "responsibilities": [],
        }
    ]
    res_proj = score_cv(cv_with_proj, scoring_jd)
    assert res_clean["score"] == res_proj["score"]
    assert res_clean["axis_scores"] == res_proj["axis_scores"]
    assert res_clean["overall_fit_percent"] == res_proj["overall_fit_percent"]


def test_regression_custom_weights_for_six_fields():
    custom = {
        "experience": 0.15,
        "skills": 0.35,
        "tools": 0.20,
        "education": 0.15,
        "certifications": 0.10,
        "languages": 0.05,
    }
    scoring_jd = jd()
    scoring_jd["weights"] = custom
    result = score_cv(cv(), scoring_jd)
    assert abs(sum(result["effective_weights"].values()) - 1.0) < 1e-5
    for k in custom:
        assert k in result["weights"]
    assert "projects" not in result["weights"]


def test_old_cv_contract_is_rejected_before_scoring():
    payload = cv()
    payload["schema_version"] = "1.0"
    with pytest.raises(ValueError, match="CV_CONTRACT_INVALID"):
        score_cv(payload, jd())


def test_directory_skips_manifest_and_writes_safe_html(tmp_path: Path):
    (tmp_path / "candidate.json").write_text(json.dumps(cv()), encoding="utf-8")
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    results = score_directory(tmp_path, jd())
    assert len(results) == 1
    html = build_ranking_html(results, jd())
    assert "candidate-001" in html
    assert "<script" not in html.lower()


def test_unspecified_jd_criteria_are_not_scored_or_awarded_full_points():
    payload = jd()
    payload["requirements"] = [item for item in payload["requirements"] if item["criterion"] not in {"tools", "education", "certifications", "languages"}]
    result = score_cv(cv(), payload)
    assert result["criteria"]["tools"]["score"] is None
    assert result["criteria"]["tools"]["status"] == "not_specified"
    assert "tools" not in result["active_criteria"]
    assert result["active_weight"] < 1.0
    assert abs(sum(result["effective_weights"].values()) - 1.0) < 1e-5


def test_requirement_results_keep_semantic_evidence_and_missing_state():
    payload = cv()
    payload["skills"]["technical_skills"] = []
    payload["work_experience"][0]["responsibilities"][0]["text"] = "Tested REST APIs with Postman."
    scoring_jd = jd()
    scoring_jd["requirements"].append(
        {"id": "missing-python", "criterion": "skills", "priority": "required", "name": "Python"}
    )

    result = score_cv(payload, scoring_jd)
    by_id = {item["id"]: item for item in result["requirement_results"]}
    assert by_id["skill-api"]["status"] == "matched"
    assert by_id["skill-api"]["evidence"][0]["path"].endswith("responsibilities[0]")
    assert by_id["missing-python"]["status"] == "not_evidenced"
    assert result["axis_scores"]["skills"] < 100.0


def test_language_score_above_band_boundary_is_still_a_match():
    payload = cv()
    payload["certifications"] = [{"id": "cert-ielts", "name": "IELTS", "year": 2025, "score": 7.0}]
    scoring_jd = jd()
    scoring_jd["requirements"].append(
        {
            "id": "english-ielts",
            "criterion": "languages",
            "priority": "required",
            "language": "English",
            "score_type": "IELTS",
            "minimum_score": 6.5,
        }
    )

    result = score_cv(payload, scoring_jd)
    language = next(item for item in result["requirement_results"] if item["id"] == "english-ielts")
    assert language["status"] == "matched"
    assert result["axis_scores"]["languages"] == 100.0


def test_intermediate_proficiency_matches_b1_language_requirement():
    payload = cv()
    payload["skills"]["languages"] = [{"language": "English", "proficiency": "Intermediate"}]
    scoring_jd = jd()
    scoring_jd["requirements"].append(
        {
            "id": "english-b1",
            "criterion": "languages",
            "priority": "required",
            "language": "English",
            "minimum_cefr": "B1",
        }
    )

    result = score_cv(payload, scoring_jd)
    language = next(item for item in result["requirement_results"] if item["id"] == "english-b1")
    assert language["status"] == "matched"
    assert result["axis_scores"]["languages"] == 100.0


def test_scoped_experience_never_uses_total_years_as_proof_of_a_specialty():
    payload = cv()
    payload["candidate_profile"]["total_years_experience"]["value"] = 5
    payload["work_experience"][0].update({"start_date": "2020-01", "end_date": "2024-12"})
    payload["work_experience"][0]["responsibilities"] = [{"text": "Manual exploratory testing", "lang": None, "evidence_ids": []}]
    scoring_jd = jd()
    scoring_jd["requirements"].append(
        {
            "id": "test-coding-years",
            "criterion": "experience",
            "priority": "required",
            "name": "Automated test coding",
            "canonical_name": "Automated test coding",
            "minimum_years": 2,
            "experience_scope": "evidence_scoped",
            "domain": "TypeScript, JavaScript, Python or Go",
        }
    )

    missing = next(item for item in score_cv(payload, scoring_jd)["requirement_results"] if item["id"] == "test-coding-years")
    assert missing["status"] == "not_evidenced"
    assert missing["experience_comparison"]["observed_years"] is None
    assert missing["experience_comparison"]["source_paths"] == []

    payload["work_experience"][0]["responsibilities"] = [{"text": "Wrote automated API tests with Python", "lang": None, "evidence_ids": []}]
    matched = next(item for item in score_cv(payload, scoring_jd)["requirement_results"] if item["id"] == "test-coding-years")
    assert matched["status"] == "matched"
    assert matched["evidence"][0]["path"] == "work_experience[0]"
    assert matched["experience_comparison"]["observed_years"] == 5
    assert matched["experience_comparison"]["scope"] == "evidence_scoped"


def test_team_size_without_leadership_role_does_not_promote_level():
    payload = cv()
    payload["projects"][0]["team_size"] = 30
    payload["projects"][0]["role"] = "QA Tester"

    result = score_cv(payload, jd())
    assert result["estimated_level"]["level"] == "Junior"


def test_variant_writing_of_same_database_matches_generic_requirement():
    payload = cv()
    payload["skills"]["tools"] = [{"name": "SQL Server", "canonical_name": "SQL Server"}]
    scoring_jd = jd()
    scoring_jd["requirements"].append({"id": "tool-sql", "criterion": "tools", "priority": "required", "name": "SQL"})

    result = score_cv(payload, scoring_jd)
    requirement = next(item for item in result["requirement_results"] if item["id"] == "tool-sql")
    assert requirement["status"] == "matched"
    assert requirement["evidence"][0]["value"] == "sql server"


def test_relatively_named_technologies_match_through_capability_groups():
    payload = cv()
    payload["skills"]["tools"] = [{"name": "PostgreSQL", "canonical_name": "PostgreSQL"}]
    scoring_jd = jd()
    scoring_jd["requirements"].append({
        "id": "relational-db", "criterion": "tools", "priority": "required",
        "name": "Relational Database",
    })

    result = score_cv(payload, scoring_jd)
    requirement = next(item for item in result["requirement_results"] if item["id"] == "relational-db")
    assert requirement["status"] == "matched"


def test_distinct_capability_families_do_not_match_each_other():
    payload = cv()
    payload["skills"]["tools"] = [{"name": "Kafka", "canonical_name": "Kafka"}]
    scoring_jd = jd()
    scoring_jd["requirements"].append({"id": "web-framework", "criterion": "tools", "priority": "required", "name": "React"})

    result = score_cv(payload, scoring_jd)
    requirement = next(item for item in result["requirement_results"] if item["id"] == "web-framework")
    assert requirement["status"] == "not_evidenced"


def test_synonymous_requirement_wording_matches_candidate_phrase():
    payload = cv()
    payload["skills"]["technical_skills"] = [{"name": "RESTful API", "canonical_name": "REST API"}]
    scoring_jd = jd()
    scoring_jd["requirements"].append({"id": "rest-syn", "criterion": "skills", "priority": "required", "name": "Restful APIs"})

    result = score_cv(payload, scoring_jd)
    requirement = next(item for item in result["requirement_results"] if item["id"] == "rest-syn")
    assert requirement["status"] == "matched"


@pytest.mark.parametrize(
    ("jd_term", "cv_term"),
    [
        ("Java", "JavaScript"),
        ("C", "C#"),
        ("C", "C++"),
        ("React", "React Native"),
        ("Go", "Django"),
        ("Penetration testing", "Testing"),
        ("Docker Compose", "Docker"),
        ("Automated performance testing", "Manual testing"),
    ],
)
def test_substring_and_reverse_containment_traps_never_false_match(jd_term: str, cv_term: str):
    matched, tier, _ = match_detail(jd_term, cv_term, semantic_matcher=NullSemanticMatcher())
    assert matched is False
    assert tier is None


@pytest.mark.parametrize(
    ("jd_tool", "cv_tool"),
    [
        ("React", "Vue.js"),
        ("PostgreSQL", "MySQL"),
        ("Selenium", "Appium"),
        ("AWS", "Google Cloud"),
        ("Xcode", "Android Studio"),
        ("Elasticsearch", "Kibana"),
    ],
)
def test_sibling_products_in_same_capability_group_do_not_cross_match(jd_tool: str, cv_tool: str):
    payload = cv()
    payload["skills"]["tools"] = [{"name": cv_tool, "canonical_name": cv_tool}]
    payload["work_experience"][0]["responsibilities"] = []
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "specific-tool", "criterion": "tools", "priority": "required", "name": jd_tool}
    ]
    result = score_cv(payload, scoring_jd)
    req = result["requirement_results"][0]
    assert req["status"] == "not_evidenced"
    assert result["axis_scores"]["tools"] == 0.0


def test_bilingual_vietnamese_english_synonyms_match_across_criteria():
    payload = cv()
    payload["skills"]["technical_skills"] = [
        {"name": "Kiểm thử hồi quy", "canonical_name": "Kiểm thử hồi quy"},
        {"name": "Thiết kế kịch bản kiểm thử", "canonical_name": "Thiết kế kịch bản kiểm thử"},
    ]
    payload["education"] = [{"degree": "Cử nhân", "major": "Khoa học máy tính"}]
    payload["skills"]["languages"] = [{"language": "Tiếng Anh", "proficiency": "Thành thạo"}]

    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "s1", "criterion": "skills", "priority": "required", "name": "Regression testing"},
        {"id": "s2", "criterion": "skills", "priority": "required", "name": "Test case design"},
        {"id": "e1", "criterion": "education", "priority": "required", "degree": "Bachelor"},
        {"id": "e2", "criterion": "education", "priority": "required", "major": "Computer Science"},
        {"id": "l1", "criterion": "languages", "priority": "required", "language": "English", "minimum_cefr": "B2"},
    ]
    result = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert all(item["status"] == "matched" for item in result["requirement_results"])
    assert result["score"] == 100.0


def test_semantic_tier_matches_paraphrased_evidence_and_records_similarity():
    mock_sem = MappingSemanticMatcher({
        (
            "interactive kpi dashboard creation",
            "xây dựng báo cáo biểu đồ theo dõi doanh thu và tỷ lệ giữ chân người dùng",
        ): 0.82,
    })
    payload = cv()
    payload["skills"]["technical_skills"] = []
    payload["work_experience"][0]["responsibilities"] = [
        {
            "text": "Xây dựng báo cáo biểu đồ theo dõi doanh thu và tỷ lệ giữ chân người dùng",
            "lang": "vi",
            "evidence_ids": ["ev-resp-1"],
        }
    ]
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "kpi-dash", "criterion": "skills", "priority": "required", "name": "Interactive KPI dashboard creation"}
    ]

    result = score_cv(payload, scoring_jd, semantic_matcher=mock_sem)
    req = result["requirement_results"][0]
    assert req["status"] == "matched"
    assert req["evidence"][0]["match_tier"] == "semantic"
    assert req["evidence"][0]["similarity"] == 0.82
    assert req["evidence"][0]["evidence_ids"] == ["ev-resp-1"]

    scoring_jd["scoring_policy"] = {"semantic_matching": False}
    disabled = score_cv(payload, scoring_jd, semantic_matcher=mock_sem)
    assert disabled["requirement_results"][0]["status"] == "not_evidenced"


@pytest.mark.parametrize("similarity,override,expected", [
    (0.69999, None, False),
    (0.70, None, True),
    (0.65, 0.60, True),
    (0.75, 0.80, False),
])
def test_default_semantic_cutoff_and_explicit_jd_overrides(similarity, override, expected):
    requirement = "Interactive KPI dashboard creation"
    evidence = "Xây dựng báo cáo biểu đồ theo dõi doanh thu và tỷ lệ giữ chân người dùng"
    matcher = MappingSemanticMatcher({(requirement, evidence): similarity})
    payload, scoring_jd = cv(), jd()
    payload["skills"]["technical_skills"] = []
    payload["skills"]["tools"] = []
    payload["projects"] = []
    payload["work_experience"][0]["responsibilities"] = [{"text": evidence, "evidence_ids": []}]
    scoring_jd["requirements"] = [
        {"id": "dashboard", "criterion": "skills", "priority": "required", "name": requirement},
    ]
    if override is not None:
        scoring_jd["scoring_policy"]["semantic_threshold"] = override
    result = score_cv(payload, scoring_jd, semantic_matcher=matcher)
    assert (result["requirement_results"][0]["status"] == "matched") is expected


def test_hard_entity_guard_blocks_semantic_cross_match_on_named_technologies():
    # Even if an embedding model gave 0.95 cosine between Python and Java sentences,
    # the Hard-Entity Guard must block matching when JD requires Python and CV only names Java.
    over_eager_sem = MappingSemanticMatcher({
        (
            "automated api testing with python",
            "phát triển kịch bản kiểm thử api tự động bằng ngôn ngữ java",
        ): 0.95,
    })
    matched, tier, _ = match_detail(
        "Automated API testing with Python",
        "Phát triển kịch bản kiểm thử API tự động bằng ngôn ngữ Java",
        semantic_matcher=over_eager_sem,
    )
    assert matched is False
    assert tier is None


def test_experience_score_is_proportional_but_threshold_status_remains_strict():
    payload = cv()
    payload["candidate_profile"]["total_years_experience"]["value"] = 1.8
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "exp-2y", "criterion": "experience", "priority": "required", "minimum_years": 2}
    ]
    result = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    req = result["requirement_results"][0]
    assert req["status"] == "not_matched"
    assert result["axis_scores"]["experience"] == 90.0


@pytest.mark.parametrize("years,expected", [(7, 87.5), (8, 100), (10, 100), (0, 0)])
def test_experience_duration_ratio_is_capped_at_full_credit(years, expected):
    payload, scoring_jd = cv(), jd()
    payload["candidate_profile"]["total_years_experience"]["value"] = years
    scoring_jd["requirements"] = [{"id": "exp", "criterion": "experience", "priority": "required", "minimum_years": 8}]
    result = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert result["axis_scores"]["experience"] == expected
    assert result["requirement_results"][0]["status"] == ("matched" if years >= 8 else "not_matched")


def test_explicit_binary_experience_policy_is_still_supported():
    payload, scoring_jd = cv(), jd()
    payload["candidate_profile"]["total_years_experience"]["value"] = 7
    scoring_jd["requirements"] = [{"id": "exp", "criterion": "experience", "priority": "required", "minimum_years": 8}]
    scoring_jd["scoring_policy"]["experience_mode"] = "binary"
    assert score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())["axis_scores"]["experience"] == 0


@pytest.mark.parametrize("responsibility,expected", [("Wrote Python services", 62.5), ("Manual exploratory testing", 0)])
def test_duration_ratio_uses_only_dated_relevant_experience(responsibility, expected):
    payload, scoring_jd = cv(), jd()
    payload["candidate_profile"]["total_years_experience"]["value"] = 7
    payload["work_experience"][0].update(start_date="2020-01", end_date="2024-12")
    payload["work_experience"][0]["responsibilities"] = [{"text": responsibility, "lang": None, "evidence_ids": []}]
    scoring_jd["requirements"] = [{"id": "exp", "criterion": "experience", "priority": "required", "minimum_years": 8,
                                  "name": "Python experience", "experience_scope": "evidence_scoped", "domain": "Python"}]
    result = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert result["axis_scores"]["experience"] == expected
    assert result["requirement_results"][0]["status"] != "matched"


def test_duration_ratios_preserve_required_preferred_weighting():
    payload, scoring_jd = cv(), jd()
    payload["candidate_profile"]["total_years_experience"]["value"] = 7
    scoring_jd["requirements"] = [
        {"id": "required", "criterion": "experience", "priority": "required", "minimum_years": 8},
        {"id": "preferred", "criterion": "experience", "priority": "preferred", "minimum_years": 14}]
    assert score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())["axis_scores"]["experience"] == 76.25


@pytest.mark.parametrize("minimum_matches,expected", [(1, 1.0), (2, 0.75)])
def test_experience_choice_ratio_uses_best_required_options(minimum_matches, expected):
    from src.scoring.rubric import _experience_result
    requirement = {"id": "choice", "criterion": "experience", "priority": "required", "minimum_years": 4,
                   "alternatives": ["Python", "SQL"], "minimum_matches": minimum_matches}
    items = [{"source": "dated_work_record", "context": name, "path": f"work_experience[{index}]",
              "value": years, "start_month": 24000, "end_month": 24000 + years * 12 - 1}
             for index, (name, years) in enumerate([("Python", 2), ("SQL", 4)])]
    result = _experience_result(requirement, items, semantic_matcher=NullSemanticMatcher())
    assert result["fulfillment_ratio"] == expected
    assert result["status"] == ("matched" if minimum_matches == 1 else "not_matched")


def test_bachelor_degree_never_semantically_matches_college_or_associate_degree():
    over_eager_sem = MappingSemanticMatcher({
        ("bachelor's degree", "college degree"): 0.92,
        ("bachelor", "associate"): 0.92,
    })
    payload = cv()
    payload["education"] = [{"degree": "College degree", "major": "Information Technology"}]
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "deg-bachelor", "criterion": "education", "priority": "required", "name": "Bachelor's Degree"}
    ]
    result = score_cv(payload, scoring_jd, semantic_matcher=over_eager_sem)
    assert result["requirement_results"][0]["status"] == "not_evidenced"
    assert result["axis_scores"]["education"] == 0.0


def test_web_ui_testing_requires_ui_or_web_surface_evidence_in_semantic_tier():
    over_eager_sem = MappingSemanticMatcher({
        ("web ui testing", "test planning and test data preparation"): 0.85,
        ("ui testing", "test planning and test data preparation"): 0.85,
        ("web ui testing", "kiểm tra tương thích giao diện trên các trình duyệt web"): 0.84,
        ("ui testing", "kiểm tra tương thích giao diện trên các trình duyệt web"): 0.84,
    })
    matched_generic, _, _ = match_detail(
        "Web UI Testing",
        "Test planning and test data preparation",
        semantic_matcher=over_eager_sem,
    )
    assert matched_generic is False

    matched_ui, tier, _ = match_detail(
        "Web UI Testing",
        "Kiểm tra tương thích giao diện trên các trình duyệt web",
        semantic_matcher=over_eager_sem,
    )
    assert matched_ui is True
    assert tier == "semantic"


def test_disjunctive_game_or_qa_qc_scoped_experience_matches_senior_qa_engineer():
    payload = cv()
    payload["candidate_profile"]["target_role"]["value"] = "Senior QA Engineer"
    payload["candidate_profile"]["total_years_experience"]["value"] = 9.67
    payload["work_experience"][0].update({
        "role": "Senior QA Engineer",
        "start_date": "2018-01",
        "end_date": "2024-12",
        "date_precision": "month",
        "responsibilities": [
            {"text": "Executed functional, integration, and regression testing on enterprise platforms", "lang": "en", "evidence_ids": []}
        ],
    })
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {
            "id": "exp-game-or-qa",
            "criterion": "experience",
            "priority": "required",
            "name": "Experience in game testing or QA/QC",
            "canonical_name": "Game testing or QA/QC",
            "minimum_years": 2,
            "experience_scope": "evidence_scoped",
            "domain": "game",
        }
    ]
    result = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    req = result["requirement_results"][0]
    assert req["status"] == "matched"
    assert result["axis_scores"]["experience"] == 100.0


def test_education_disjunctive_university_or_college_matches_bachelor_and_hierarchy():
    # Case 1: JD requires "Đại học/Cao đẳng", CV has "Cử nhân" -> matched
    payload = cv()
    payload["education"] = [{"degree": "Cử nhân", "major": "Khoa học máy tính"}]
    scoring_jd = jd()
    scoring_jd["requirements"] = [
        {"id": "edu-uni-college", "criterion": "education", "priority": "required", "name": "Đại học/Cao đẳng", "degree": "Đại học/Cao đẳng"}
    ]
    res1 = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert res1["requirement_results"][0]["status"] == "matched"
    assert res1["axis_scores"]["education"] == 100.0

    # Case 2: JD requires "Cao đẳng", CV has "Cử nhân" (higher degree tier) -> matched
    scoring_jd["requirements"] = [
        {"id": "edu-college", "criterion": "education", "priority": "required", "degree": "Cao đẳng"}
    ]
    res2 = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert res2["requirement_results"][0]["status"] == "matched"
    assert res2["requirement_results"][0]["evidence"][0]["match_tier"] == "degree_hierarchy"
    assert res2["axis_scores"]["education"] == 100.0

    # Case 3: JD requires "Đại học/Cao đẳng chuyên ngành Công nghệ thông tin hoặc các ngành liên quan"
    scoring_jd["requirements"] = [
        {
            "id": "edu-combined",
            "criterion": "education",
            "priority": "required",
            "name": "Tốt nghiệp Đại học/Cao đẳng chuyên ngành Công nghệ thông tin hoặc các ngành liên quan",
            "degree": "Đại học/Cao đẳng",
            "major": "Công nghệ thông tin hoặc các ngành liên quan",
        }
    ]
    res3 = score_cv(payload, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert res3["requirement_results"][0]["status"] == "matched"
    assert res3["axis_scores"]["education"] == 100.0

    # Case 4: Same combined requirement with unrelated major ("Kế toán") -> not matched
    payload_unrelated = cv()
    payload_unrelated["education"] = [{"degree": "Cử nhân", "major": "Kế toán"}]
    res4 = score_cv(payload_unrelated, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert res4["requirement_results"][0]["status"] == "not_evidenced"
    assert res4["axis_scores"]["education"] == 0.0

    # Case 5: JD requires "Đại học", CV has "Thạc sĩ" (higher) -> matched; CV has "Cao đẳng" (lower) -> not_evidenced
    scoring_jd["requirements"] = [
        {"id": "edu-bachelor", "criterion": "education", "priority": "required", "degree": "Đại học"}
    ]
    payload_master = cv()
    payload_master["education"] = [{"degree": "Thạc sĩ", "major": "Khoa học máy tính"}]
    res5a = score_cv(payload_master, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert res5a["requirement_results"][0]["status"] == "matched"
    assert res5a["axis_scores"]["education"] == 100.0

    payload_college = cv()
    payload_college["education"] = [{"degree": "Cao đẳng", "major": "Công nghệ thông tin"}]
    res5b = score_cv(payload_college, scoring_jd, semantic_matcher=NullSemanticMatcher())
    assert res5b["requirement_results"][0]["status"] == "not_evidenced"
    assert res5b["axis_scores"]["education"] == 0.0


def test_awards_and_publications_never_change_criteria_weights_scores_or_ranking():
    scoring_jd = jd()
    base_cv = cv()
    enriched_cv = cv()
    enriched_cv["awards"] = [{"id": "awards-1", "name": "Có giải thưởng", "year": None, "score": None, "evidence_ids": []}]
    enriched_cv["publications"] = [
        {"id": "publications-1", "name": "Có công bố khoa học", "year": None, "score": None, "evidence_ids": []},
        {"id": "publications-2", "name": "Có bản thảo đang xét duyệt", "year": None, "score": None, "evidence_ids": []},
        {"id": "publications-3", "name": "Có nghiên cứu khoa học", "year": None, "score": None, "evidence_ids": []},
    ]

    base_res = score_cv(base_cv, scoring_jd, semantic_matcher=NullSemanticMatcher())
    enriched_res = score_cv(enriched_cv, scoring_jd, semantic_matcher=NullSemanticMatcher())

    assert enriched_res["overall_fit_percent"] == base_res["overall_fit_percent"]
    assert enriched_res["score"] == base_res["score"]
    assert enriched_res["axis_scores"] == base_res["axis_scores"]
    assert enriched_res["active_criteria"] == base_res["active_criteria"]
    assert enriched_res["effective_weights"] == base_res["effective_weights"]
    assert "awards" not in enriched_res["active_criteria"]
    assert "publications" not in enriched_res["active_criteria"]
    assert "awards" not in enriched_res["axis_scores"]
    assert "publications" not in enriched_res["axis_scores"]
