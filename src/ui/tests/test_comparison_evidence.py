"""Evidence-driven colors, synthetic data only; never access user records."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from src.ui import app as ui
from src.ui.comparison import build_comparison_summary, matched_evidence_paths


def profile():
    return {
        "candidate_profile":{"target_role":{"value":"Manual Tester"}, "total_years_experience":{"value":7}},
        "skills":{"technical_skills":[], "tools":[{"name":"MS SQL", "canonical_name":"SQL Server"}], "languages":[]},
        "education":[], "certifications":[{"name":"ISTQB Foundation", "issuer":"Synthetic Board", "year":2022}],
        "work_experience":[{"role":"Manual Tester", "responsibilities":[
            {"text":f"Synthetic task {index}"} for index in range(4)] + [{"text":"Wrote SQL queries to validate data."}]}],
        "projects":[],
    }


def test_proof_paths_drive_compound_labels_and_keep_late_responsibilities_visible():
    payload = profile()
    payload["skills"]["tools"].append({"name":"MS SQL", "canonical_name":"SQL Server"})
    summary = ui.extraction_summary(payload, matched_paths={"skills.tools[0]", "certifications[0].name",
                                                          "work_experience[0].responsibilities[4]"})
    assert [item["matched"] for item in summary["tool_items"]] == [True, False]
    assert summary["certification_items"][0]["matched"]
    assert "2022" in summary["certification_items"][0]["label"]
    assert len(summary["work"][0]["evidence_items"]) == 4
    assert summary["work"][0]["evidence_items"][-1]["matched"]
    assert not summary["work"][0]["matched"]


def test_ielts_supports_reading_and_colors_both_language_and_certificate():
    from cv_extraction.contract.schema import normalize_payload
    from src.scoring.rubric import score_cv
    from src.scoring.semantic import NullSemanticMatcher
    payload = profile()
    payload["skills"]["languages"] = [{"language": "English", "proficiency": "Not specified"}]
    payload["certifications"] = [{"name": "IELTS band 6.5", "year": 2023}]
    payload = normalize_payload(payload, document_id="synthetic-ielts", anonymized_input=True)
    contract = {"jd_id": "reading", "job_profile": {"title": "Tester", "role": "Tester", "target_level": None},
                "requirements": [{"id": "reading", "criterion": "languages", "priority": "preferred",
                                  "language": "English", "language_skills": ["reading"]}],
                "weights": ui.equal_active_weights([{"criterion": "languages"}]),
                "responsibilities": [], "review_requirements": [], "uncertain_fields": [], "scoring_policy": {},
                "source": {"type": "synthetic", "parser": "fixture", "confidence": 1.0}}
    result = score_cv(payload, contract, semantic_matcher=NullSemanticMatcher())
    assert result["requirement_results"][0]["status"] == "matched"
    summary = ui.extraction_summary(payload, matched_paths=matched_evidence_paths(result))
    assert summary["language_items"][0]["matched"]
    assert summary["certification_items"][0]["matched"]
    assert "2023" in summary["certification_items"][0]["label"]


def test_related_project_management_education_is_highlighted_without_relabeling_the_major():
    from cv_extraction.contract.schema import normalize_payload
    from src.scoring.rubric import score_cv
    from src.scoring.semantic import NullSemanticMatcher
    payload = profile()
    payload["education"] = [{"degree": "Bachelor", "major": "Project Management", "start_year": 2019, "end_year": 2023}]
    payload = normalize_payload(payload, document_id="synthetic-project-degree", anonymized_input=True)
    contract = {"jd_id": "related-major", "job_profile": {"title": "Tester", "role": "Tester", "target_level": None},
                "requirements": [{"id": "education", "criterion": "education", "priority": "required", "degree": "College or Bachelor",
                                  "major": "Công nghệ Thông tin, Hệ thống thông tin hoặc lĩnh vực liên quan"}],
                "weights": ui.equal_active_weights([{"criterion": "education"}]), "responsibilities": [],
                "review_requirements": [], "uncertain_fields": [], "scoring_policy": {},
                "source": {"type": "synthetic", "parser": "fixture", "confidence": 1.0}}
    result = score_cv(payload, contract, semantic_matcher=NullSemanticMatcher())
    assert result["requirement_results"][0]["status"] == "matched"
    summary = ui.extraction_summary(payload, matched_paths=matched_evidence_paths(result))
    assert summary["education"][0]["matched"]
    assert "Project Management" in summary["education"][0]["title"] + summary["education"][0]["subtitle"]


def test_family_only_role_relationship_is_neutral_and_experience_is_independent():
    score = {"requirement_results":[{"criterion":"experience", "status":"matched"}]}
    summary = build_comparison_summary("Manual Tester", "Kiểm thử tích hợp hệ thống", score)
    assert summary["position"] == "related"
    assert summary["experience"] == "matched"
    summary = build_comparison_summary("Frontend Developer", "Backend Developer", score)
    assert summary["position"] == "unmatched"
    assert summary["experience"] == "matched"


def test_generic_testing_role_accepts_manual_but_manual_requirement_stays_specific():
    assert build_comparison_summary("Manual Tester", "Kiểm thử phần mềm", {})["position"] == "matched"
    assert build_comparison_summary("Software Testing", "Manual Tester", {})["position"] == "related"
    assert build_comparison_summary("Automation Tester", "Manual Tester", {})["position"] == "related"


@pytest.mark.parametrize("title", ["Kiểm Soát Chất Lượng Sản Phẩm Số", "Chuyên viên kiểm soát chất lượng phần mềm",
                                  "Kiểm thử sản phẩm số", "Digital Product Quality Control"])
def test_digital_product_quality_titles_accept_manual_testing_role(title):
    assert build_comparison_summary("Manual Tester", title, {})["position"] == "matched"
    assert build_comparison_summary("Backend Developer", title, {})["position"] == "unmatched"


def test_manufacturing_quality_control_is_not_inferred_to_be_software_testing():
    assert build_comparison_summary("Manual Tester", "Kiểm soát chất lượng dây chuyền sản xuất", {})["position"] == "unmatched"


def test_new_scoring_alias_automatically_applies_to_role_colors(monkeypatch):
    from src.scoring import rubric
    aliases = {**rubric._ALIAS_TABLE, "synthetic digital qa role": "qa"}
    monkeypatch.setattr(rubric, "_ALIAS_TABLE", aliases)
    monkeypatch.setattr(rubric, "_ALIAS_PATTERN", rubric._boundary_pattern(list(set(aliases) | set(aliases.values()))))
    # This phrase is deliberately absent from the UI role-family list.
    assert build_comparison_summary("Manual Tester", "Synthetic Digital QA Role", {})["position"] == "matched"


def test_empty_old_score_collections_have_no_claimed_matches():
    assert matched_evidence_paths({"requirement_results":None}) == set()
    assert matched_evidence_paths({"requirement_results":[{"status":"matched", "evidence":None}]}) == set()
    assert build_comparison_summary(None, None, {"requirement_results":None})["experience"] == "unknown"


def test_candidate_html_colors_actual_paths_and_shows_the_fifth_proof_line(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "ui.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    monkeypatch.setattr(ui, "RUNTIME", tmp_path)
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.delenv("PGHOST", raising=False)
    client = TestClient(ui.app)
    client.post("/login", data={"username":"demo", "password":"demo-local-only"})
    response = client.post("/jobs", data={"title":"Kiểm thử tích hợp hệ thống", "role":"Kiểm thử tích hợp hệ thống",
        "skills":"SQL Querying", "certifications":"ISTQB Foundation", "min_years_experience":"3"}, follow_redirects=False)
    job_id = response.headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    jd = json.loads(conn.execute("select jd_input from jobs where id=?", (job_id,)).fetchone()[0])["normalized"]
    rows = []
    for req in jd["requirements"]:
        path, value = {
            "skills":("work_experience[0].responsibilities[4]", "wrote sql queries to validate data."),
            "certifications":("certifications[0].name", "istqb foundation"),
            "experience":("candidate_profile.total_years_experience", 7),
        }[req["criterion"]]
        rows.append({"id":req["id"], "criterion":req["criterion"], "requirement":req.get("name") or "Experience",
                     "status":"matched", "priority":"required", "evidence":[{"path":path,"value":value}]})
    conn.execute("insert into submissions(id,job_id,filename,path,status,score,extracted_json,score_json) values (?,?,?,?,?,?,?,?)",
        ("synthetic-colors",job_id,"synthetic.pdf","unused","DONE",90,json.dumps(profile()),json.dumps({"requirement_results":rows})))
    conn.commit()
    page = client.get("/candidates/synthetic-colors")
    assert page.status_code == 200
    assert 'data-evidence-path="certifications[0]" class="is-jd-matched"' in page.text
    assert 'data-evidence-path="work_experience[0].responsibilities[4]" class="is-jd-matched-text"' in page.text
    assert 'class="cv-neutral" data-comparison-role="cv"><small data-i18n="cand_field_target_role"' in page.text
    assert 'class="is-jd-matched" data-experience-summary data-evidence-path="candidate_profile.total_years_experience"><small data-i18n="cand_field_est_exp"' in page.text
    assert page.text.count('data-i18n="cand_jd_field_experience"') == 1
    assert 'data-req-id="experience-' in page.text


def test_language_partial_match_and_single_experience_block_in_real_candidate_page(tmp_path, monkeypatch):
    from cv_extraction.contract.schema import normalize_payload
    from src.scoring.rubric import score_cv
    from src.scoring.semantic import NullSemanticMatcher
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "ui.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    monkeypatch.setattr(ui, "RUNTIME", tmp_path)
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.delenv("PGHOST", raising=False)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    created = client.post("/jobs", data={"title": "Kiểm thử phần mềm", "role": "Kiểm thử phần mềm",
        "min_years_experience": "1"}, follow_redirects=False)
    job_id = created.headers["location"].rsplit("/", 1)[-1]
    conn = ui.db()
    source = json.loads(conn.execute("select jd_input from jobs where id=?", (job_id,)).fetchone()[0])
    contract = source["normalized"]
    contract["requirements"].append({"id": "english", "criterion": "languages", "priority": "required",
        "language": "English", "language_skills": ["communication", "reading"]})
    contract["weights"] = ui.equal_active_weights(contract["requirements"])
    payload = profile()
    payload["skills"]["languages"] = [{"language": "Tiếng Anh", "proficiency": "Đọc hiểu tài liệu kỹ thuật"}]
    payload = normalize_payload(payload, document_id="synthetic-language", anonymized_input=True)
    score = score_cv(payload, contract, semantic_matcher=NullSemanticMatcher())
    assert score["axis_scores"]["languages"] == 50
    assert score["score"] == 75
    conn.execute("update jobs set jd_input=? where id=?", (json.dumps(source), job_id))
    conn.execute("update jd_versions set normalized_json=? where job_id=?", (json.dumps(contract), job_id))
    conn.execute("insert into submissions(id,job_id,filename,path,status,score,extracted_json,score_json) values (?,?,?,?,?,?,?,?)",
        ("synthetic-language", job_id, "synthetic.pdf", "unused", "DONE", score["score"], json.dumps(payload), json.dumps(score)))
    conn.commit()
    page = client.get("/candidates/synthetic-language")
    assert page.status_code == 200
    assert 'data-req-id="english::language::communication"' in page.text
    assert 'data-req-id="english::language::reading"' in page.text
    assert 'data-not-evidenced-req-ids=\'["english::language::communication"]\'' in page.text
    assert '<span data-evidence-path="skills.languages[0]" class="is-jd-matched">Tiếng Anh · Đọc hiểu tài liệu kỹ thuật</span>' in page.text
    assert len(page.context["language_evidence"]) == 1
    assert page.text.count('data-i18n="cand_jd_field_experience"') == 1
    assert 'class="is-jd-matched" data-comparison-role="jd"><small data-i18n="cand_jd_field_title"' in page.text
    (tmp_path / "candidate-preview.html").write_text(page.text, encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="Node is needed to execute actual template JavaScript")
def test_jd_color_javascript_uses_ids_and_exact_legacy_values():
    script = r"""
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[1],'utf8');
const start=source.indexOf('function highlightMatchedJdChips()');
const end=source.lastIndexOf('highlightMatchedJdChips();');
const cases=[
 {text:'JavaScript',id:'js',matched:['Java'],unmatched:['JavaScript'],mi:[],ui:[],expected:'is-jd-unmatched'},
 {text:'Postman',id:'new-id',matched:['Postman'],unmatched:[],mi:['old-id'],ui:[],expected:null},
 {text:'New requirement',id:'new-id',matched:['Postman'],unmatched:[],mi:[],ui:[],expected:null},
 {text:'translated text',id:'known',matched:[],unmatched:[],mi:['known'],ui:[],expected:'is-jd-matched'},
 {text:'Postman',id:'known',matched:['Postman'],unmatched:[],mi:[],ui:['known'],expected:'is-jd-unmatched'},
 {text:'English · Giao tiếp',id:'comm',matched:[],unmatched:[],mi:[],ui:['comm'],ni:['comm'],expected:null}
];
for(const c of cases){
 const classes=new Set();
 const chip={textContent:c.text,dataset:{reqId:c.id},classList:{add:x=>classes.add(x),remove:(...xs)=>xs.forEach(x=>classes.delete(x))}};
 const panel={dataset:{matchedJdValues:JSON.stringify(c.matched),unmatchedJdValues:JSON.stringify(c.unmatched),matchedReqIds:JSON.stringify(c.mi),unmatchedReqIds:JSON.stringify(c.ui),notEvidencedReqIds:JSON.stringify(c.ni||[])},querySelectorAll:()=>[chip]};
 vm.runInNewContext(source.slice(start,end)+';highlightMatchedJdChips();',{document:{getElementById:()=>panel}});
 if(c.expected ? !classes.has(c.expected) : classes.size) throw Error(JSON.stringify({case:c,classes:[...classes]}));
}
"""
    template = Path(__file__).resolve().parents[1] / "static/comparison.js"
    subprocess.run([shutil.which("node"), "-e", script, str(template)], check=True, capture_output=True, text=True)
