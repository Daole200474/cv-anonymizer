"""Functional language criteria must not cross-match unrelated abilities."""
import pytest

from test_jd_extraction_scoring import parsed
from test_scoring import cv
from src.scoring.rubric import score_cv


@pytest.mark.parametrize("requirement,proficiency,matched", [
    ("Giao tiếp tiếng Anh", "Giao tiếp", True),
    ("Giao tiếp tiếng Anh", "Đọc hiểu tài liệu kỹ thuật", False),
    ("Đọc hiểu tài liệu tiếng Anh", "Conversational", False),
    ("Đọc hiểu tài liệu tiếng Anh", "Reading technical documentation", True),
    ("Viết tiếng Anh", "Reading", False),
    ("Nghe nói tiếng Anh", "Conversational", True),
    ("English communication", "Listening and speaking", True),
    ("English reading and writing", "Reading only", False),
    ("English listening", "Speaking only", False),
    ("Giao tiếp tiếng Anh", None, False),
    ("English", None, True),
    ("English communication", "Not conversational; reading only", False),
    ("Nghe nói đọc viết tiếng Anh", "Communication, reading, writing", True),
])
def test_functional_language_matching(requirement, proficiency, matched):
    jd = parsed("Requirements\n" + requirement, [])
    candidate = cv()
    candidate["skills"]["languages"] = [{"language":"English", "proficiency":proficiency}]
    candidate["certifications"] = []
    rows = score_cv(candidate, jd)["requirement_results"]
    assert all(row["criterion"] == "languages" for row in rows)
    assert all(row["status"] == "matched" for row in rows) is matched


def test_functional_skills_do_not_leak_from_another_language():
    jd = parsed("Requirements\nEnglish communication", [])
    candidate = cv()
    candidate["skills"]["languages"] = [
        {"language":"English", "proficiency":"Reading"},
        {"language":"Japanese", "proficiency":"Conversational"},
    ]
    assert score_cv(candidate, jd)["requirement_results"][0]["status"] != "matched"


def test_numeric_threshold_and_functional_ability_are_both_required():
    jd = parsed("Requirements\nEnglish communication, TOEIC at least 800", [])
    candidate = cv()
    candidate["certifications"] = [{"name":"TOEIC", "score":850}]
    candidate["skills"]["languages"] = [{"language":"English", "proficiency":"Reading"}]
    assert score_cv(candidate, jd)["requirement_results"][0]["status"] != "matched"
    candidate["skills"]["languages"][0]["proficiency"] = "Conversational"
    assert score_cv(candidate, jd)["requirement_results"][0]["status"] == "matched"
    candidate["certifications"][0]["score"] = 750
    assert score_cv(candidate, jd)["requirement_results"][0]["status"] != "matched"


@pytest.mark.parametrize("ability", ["reading", "writing", "listening", "speaking", "communication"])
@pytest.mark.parametrize("certificate", [
    {"name": "IELTS band 6.5", "year": 2023},
    {"name": "IELTS Academic", "score": 6.5, "year": 2023},
    {"name": "IELTS General Training overall 6,5.", "year": 2023},
])
def test_ielts_result_supports_each_unquantified_english_ability(ability, certificate):
    from test_scoring import jd as jd_fixture
    contract = jd_fixture()
    contract["requirements"] = [{"id": "english", "criterion": "languages", "priority": "preferred",
        "language": "English", "language_skills": [ability]}]
    candidate = cv()
    candidate["skills"]["languages"] = [{"language": "English", "proficiency": "Not specified"}]
    candidate["certifications"] = [certificate]
    result = score_cv(candidate, contract)
    row = result["requirement_results"][0]
    assert row["status"] == "matched"
    proof = next(item for item in row["evidence"] if item["path"] == "certifications[0]")
    assert proof["score"] == 6.5
    assert proof["cefr"] is None
    assert "reading" in proof["language_skills"]


@pytest.mark.parametrize("certificate", [
    {"name": "IELTS Life Skills B1", "score": 6.5},
    {"name": "IELTS Speaking 6.5"},
    {"name": "IELTS preparation course band 6.5"},
    {"name": "IELTS mock band 6.5"},
    {"name": "IELTS", "year": 2023},
    {"name": "IELTS 2023"},
    {"name": "IELTS band 65"},
    {"name": "IELTS", "score": 6.3},
    {"name": "IELTS", "score": 0},
    {"name": "No IELTS band 6.5"},
])
def test_incomplete_partial_or_practice_results_do_not_prove_ielts_reading(certificate):
    contract = parsed("Requirements\nEnglish reading", [])
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [certificate]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] != "matched"


def test_ielts_band_threshold_and_blocked_certificate_still_apply():
    contract = parsed("Requirements\nEnglish reading, IELTS at least 7", [])
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [{"name": "IELTS band 6.5", "year": 2023}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "not_matched"
    candidate["certifications"] = [{"name": "IELTS Reading 7.0"}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] != "matched"  # not an overall score
    candidate["certifications"] = [{"name": "IELTS band 7.0"}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"
    candidate["uncertain_fields"] = [{"path": "certifications[0]", "scoring_allowed": False}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] != "matched"


def test_ielts_does_not_invent_a_cefr_level_or_an_overall_from_one_component():
    from test_scoring import jd as jd_fixture
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [{"name": "IELTS band 6.5"}]
    contract = jd_fixture()
    contract["requirements"] = [{"id": "b2", "criterion": "languages", "priority": "required",
                                 "language": "English", "minimum_cefr": "B2"}]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] != "matched"
    candidate["certifications"] = [{"name": "IELTS Reading 6.5"}]
    contract = parsed("Requirements\nEnglish reading", [])
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"
    contract = parsed("Requirements\nEnglish communication", [])
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] != "matched"


def test_cefr_alone_does_not_invent_functional_capabilities():
    jd = parsed("Requirements\nEnglish communication", [])
    candidate = cv()
    candidate["skills"]["languages"] = [{"language":"English", "cefr":"B2"}]
    assert score_cv(candidate, jd)["requirement_results"][0]["status"] != "matched"


def test_duty_only_language_is_not_a_candidate_qualification():
    jd = parsed("Responsibilities\nRead English documentation.\nRequirements\nUse Git.", [])
    assert not any(r["criterion"] == "languages" for r in jd["requirements"])


def test_two_aliases_of_the_same_language_keep_all_stated_abilities():
    jd = parsed("Requirements\nĐọc English và viết tiếng Anh.", [])
    rows = [r for r in jd["requirements"] if r["criterion"] == "languages"]
    assert len(rows) == 1
    assert rows[0]["language_skills"] == ["reading", "writing"]


def test_waived_language_does_not_become_a_mandatory_requirement():
    quote = "English is not required."
    jd = parsed("Requirements\n" + quote, [{"id":"english", "criterion":"languages",
        "priority":"required", "language":"English", "source_quote":quote}])
    assert not any(r["criterion"] == "languages" for r in jd["requirements"])


def test_consolidated_english_abilities_are_scored_individually_with_partial_credit():
    reading = "Có khả năng đọc hiểu tài liệu tiếng Anh chuyên môn tốt."
    communication = "Giao tiếp tiếng Anh cơ bản trong công việc."
    jd = parsed("Requirements\nLanguage\n" + reading + "\n" + communication, [
        {"id":"reading", "criterion":"languages", "priority":"required", "language":"English", "source_quote":reading},
        {"id":"speaking", "criterion":"languages", "priority":"required", "language":"English", "source_quote":communication},
    ])
    rows = [r for r in jd["requirements"] if r["criterion"] == "languages"]
    assert len(rows) == 1
    assert rows[0]["language_skills"] == ["communication", "reading"]
    candidate = cv()
    candidate["skills"]["languages"] = [{"language":"English", "proficiency":"Reading only"}]
    result = score_cv(candidate, jd)
    assert {r["requirement"]: r["status"] for r in result["requirement_results"]} == {
        "English · Giao tiếp": "not_evidenced", "English · Đọc hiểu": "matched"}
    assert result["axis_scores"]["languages"] == 50
    assert result["requirement_results"][1]["evidence"][0]["path"] == "skills.languages[0]"
    candidate["skills"]["languages"][0]["proficiency"] = "Reading and conversational"
    assert score_cv(candidate, jd)["requirement_results"][0]["status"] == "matched"


def test_required_and_preferred_language_abilities_do_not_leak_or_merge():
    jd = parsed("Requirements\nEnglish communication.\nPreferred\nEnglish reading.", [
        {"id":"comm", "criterion":"languages", "priority":"required", "language":"English"},
        {"id":"read", "criterion":"languages", "priority":"preferred", "language":"English"},
    ])
    rows = [r for r in jd["requirements"] if r["criterion"] == "languages"]
    assert len(rows) == 2
    assert {r["priority"]:r["language_skills"] for r in rows} == {
        "required":["communication"], "preferred":["reading"]}


def test_different_language_score_conditions_are_preserved():
    jd = parsed("Requirements\nEnglish IELTS at least 6.5\nEnglish TOEIC at least 800", [
        {"id":"ielts", "criterion":"languages", "priority":"required", "language":"English", "score_type":"IELTS", "minimum_score":6.5},
        {"id":"toeic", "criterion":"languages", "priority":"required", "language":"English", "score_type":"TOEIC", "minimum_score":800},
    ])
    rows = [r for r in jd["requirements"] if r["criterion"] == "languages"]
    assert {(r["score_type"],r["minimum_score"]) for r in rows} == {("IELTS",6.5),("TOEIC",800)}
    assert len(rows) == 2


def test_bracketed_bonus_language_stays_preferred_during_source_recovery():
    jd = parsed("Requirements\n[Điểm cộng] Giao tiếp tiếng Anh.", [])
    row = next(r for r in jd["requirements"] if r["criterion"] == "languages")
    assert row["priority"] == "preferred"


@pytest.mark.parametrize("certificate", [
    {"name": "TOEIC 600 point", "year": 2020},
    {"name": "TOEIC", "score": 600, "year": 2020},
    {"name": "TOEIC L&R 750"},
])
def test_standard_toeic_supports_reading_and_listening_only(certificate):
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [certificate]
    for req_text in ("English", "English reading", "Đọc hiểu tiếng Anh", "English listening"):
        result = score_cv(candidate, parsed("Requirements\n" + req_text, []))
        assert result["requirement_results"][0]["status"] == "matched", req_text
    for req_text in ("English communication", "English speaking", "English writing"):
        result = score_cv(candidate, parsed("Requirements\n" + req_text, []))
        assert result["requirement_results"][0]["status"] != "matched", req_text


@pytest.mark.parametrize("certificate", [
    {"name": "TOEIC", "year": 2020},
    {"name": "TOEIC 2020"},
    {"name": "TOEIC preparation course 800"},
    {"name": "TOEIC mock test 750"},
])
def test_unscored_year_or_practice_toeic_does_not_prove_reading_or_score(certificate):
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [certificate]
    assert score_cv(candidate, parsed("Requirements\nEnglish reading", []))["requirement_results"][0]["status"] != "matched"
    from test_scoring import jd as jd_fixture
    contract = jd_fixture()
    contract["requirements"] = [{
        "id": "toeic-900", "criterion": "languages", "priority": "required",
        "language": "English", "score_type": "TOEIC", "minimum_score": 900,
    }]
    row = score_cv(candidate, contract)["requirement_results"][0]
    assert row["status"] == "not_evidenced"


def test_toeic_four_skills_and_speaking_writing_variants():
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [{"name": "TOEIC 4 skills 850"}]
    assert score_cv(candidate, parsed("Requirements\nEnglish communication", []))["requirement_results"][0]["status"] == "matched"
    candidate["certifications"] = [{"name": "TOEIC Speaking & Writing 320"}]
    assert score_cv(candidate, parsed("Requirements\nEnglish writing", []))["requirement_results"][0]["status"] == "matched"
    assert score_cv(candidate, parsed("Requirements\nEnglish reading", []))["requirement_results"][0]["status"] != "matched"


@pytest.mark.parametrize("certificate,expected_cefr", [
    ({"name": "TOEFL iBT 95"}, None),
    ({"name": "VSTEP B2"}, "b2"),
    ({"name": "PTE Academic 65"}, None),
    ({"name": "Cambridge B2 First (FCE)"}, "b2"),
    ({"name": "APTIS C1"}, "c1"),
])
def test_four_skill_english_certificates_match_general_and_functional_skills(certificate, expected_cefr):
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [certificate]
    for req_text in ("English", "English reading", "English communication", "English writing"):
        row = score_cv(candidate, parsed("Requirements\n" + req_text, []))["requirement_results"][0]
        assert row["status"] == "matched", (certificate, req_text)
    if expected_cefr:
        from test_scoring import jd as jd_fixture
        contract = jd_fixture()
        contract["requirements"] = [{
            "id": "cefr", "criterion": "languages", "priority": "required",
            "language": "English", "minimum_cefr": expected_cefr.upper(),
        }]
        assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"


def test_non_english_certificates_in_certifications_match_language_and_level():
    candidate = cv()
    candidate["skills"]["languages"] = []
    candidate["certifications"] = [
        {"name": "Japanese Language Proficiency Test N4", "year": 2022},
        {"name": "TOPIK 4"},
        {"name": "HSK 5"},
    ]
    contract = parsed(
        "Requirements\nJapanese JLPT N4\nJapanese JLPT N3\nKorean TOPIK 3\nChinese HSK 5",
        [
            {"id": "jp-n4", "criterion": "languages", "priority": "required", "language": "Japanese",
             "language_level": {"system": "JLPT", "value": "N4"}, "source_quote": "Japanese JLPT N4", "source_section": "required"},
            {"id": "jp-n3", "criterion": "languages", "priority": "required", "language": "Japanese",
             "language_level": {"system": "JLPT", "value": "N3"}, "source_quote": "Japanese JLPT N3", "source_section": "required"},
            {"id": "kr-3", "criterion": "languages", "priority": "required", "language": "Korean",
             "language_level": {"system": "TOPIK", "value": "3"}, "source_quote": "Korean TOPIK 3", "source_section": "required"},
            {"id": "cn-5", "criterion": "languages", "priority": "required", "language": "Chinese",
             "language_level": {"system": "HSK", "value": "5"}, "source_quote": "Chinese HSK 5", "source_section": "required"},
        ],
    )
    by_id = {row["id"]: row["status"] for row in score_cv(candidate, contract)["requirement_results"]}
    assert by_id == {"jp-n4": "matched", "jp-n3": "not_matched", "kr-3": "matched", "cn-5": "matched"}
    assert score_cv(candidate, parsed("Requirements\nJapanese reading", []))["requirement_results"][0]["status"] == "matched"


def test_certificate_written_inside_languages_section_is_parsed():
    from test_scoring import jd as jd_fixture
    candidate = cv()
    candidate["certifications"] = []
    candidate["skills"]["languages"] = [{"language": "English", "proficiency": "TOEIC 750"}]
    contract = jd_fixture()
    contract["requirements"] = [{
        "id": "toeic-600", "criterion": "languages", "priority": "required",
        "language": "English", "score_type": "TOEIC", "minimum_score": 600,
    }]
    assert score_cv(candidate, contract)["requirement_results"][0]["status"] == "matched"
    assert score_cv(candidate, parsed("Requirements\nEnglish reading", []))["requirement_results"][0]["status"] == "matched"


def test_fluent_proficiency_supports_skills_while_basic_only_matches_general():
    candidate = cv()
    candidate["certifications"] = []
    candidate["skills"]["languages"] = [{"language": "Tiếng Anh", "proficiency": "Thành thạo"}]
    for req_text in ("English", "English reading", "English communication", "English writing"):
        assert score_cv(candidate, parsed("Requirements\n" + req_text, []))["requirement_results"][0]["status"] == "matched"

    candidate["skills"]["languages"] = [{"language": "Tiếng Anh", "proficiency": "Cơ bản"}]
    assert score_cv(candidate, parsed("Requirements\nEnglish", []))["requirement_results"][0]["status"] == "matched"
    assert score_cv(candidate, parsed("Requirements\nEnglish communication", []))["requirement_results"][0]["status"] != "matched"
