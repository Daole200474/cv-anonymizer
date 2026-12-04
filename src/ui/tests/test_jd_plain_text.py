"""Exercise create/retry/render with real JD parsing and synthetic LLM transport."""
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from src.ui import app as ui
from jd_extraction import parser
from src.scoring.jd import normalize_jd_text, MockJDParser


SOURCE = """Backend Developer
Mô tả công việc
Build backend services.
Yêu cầu
Tốt nghiệp Cao đẳng/Đại học các chuyên ngành:
Công nghệ thông tin
Khoa học máy tính
Có tối thiểu 2 năm kinh nghiệm backend.
Có kinh nghiệm với các hệ quản trị cơ sở dữ liệu như:
SQLite
MariaDB
Hiểu rõ RESTful API.
Ưu tiên:
Git và Docker.
Quyền lợi
Paid leave.
"""


def test_plain_pasted_jd_keeps_required_criteria_through_create_retry_and_render(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    monkeypatch.setattr(ui, "RUNTIME", tmp_path)
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.delenv("PGHOST", raising=False)
    monkeypatch.setenv("LLM_JD_AUDIT", "1")
    monkeypatch.setattr(parser, "get_global_rotator", lambda: SimpleNamespace(has_keys=lambda: True))
    generations = []

    def generate(self, prompt, response_schema=None):
        generations.append(prompt)
        assert "Paid leave" not in prompt
        if "job_profile" in response_schema["properties"]:
            return {"job_profile":{"title":"Backend Developer", "role":"Backend Developer", "target_level":None},
                    "responsibilities":[]}
        units = json.loads(prompt.split("QUALIFICATION UNITS:\n", 1)[1])
        response = {}
        for unit in units:
            text = unit["text"]
            if "DUTY EXTRACTION MODE" in prompt:
                response[unit["unit_id"]] = {"disposition": "excluded", "requirements": [],
                                             "review_requirements": [], "reason": "No explicit technical competency."}
                continue
            if "Tốt nghiệp" in text:
                assert "Khoa học máy tính" in text
                rows = [{"criterion":"education", "name":"Cao đẳng/Đại học", "degree":"Cao đẳng/Đại học",
                         "alternatives":["Công nghệ thông tin", "Khoa học máy tính"], "minimum_matches":1}]
            elif "2 năm" in text:
                rows = [{"criterion":"experience", "name":"Backend Development", "minimum_years":2,
                         "experience_scope":"evidence_scoped"}]
            elif "cơ sở dữ liệu" in text:
                assert "SQLite" in text and "MariaDB" in text
                rows = [{"criterion":"tools", "name":"Relational Database", "examples":["SQLite", "MariaDB"]}]
            elif "RESTful" in text:
                rows = [{"criterion":"skills", "name":"RESTful API"}]
            else:
                assert "Git" in text and unit["section_priority"] == "preferred"
                rows = [{"criterion":"tools", "name":name} for name in ("Git", "Docker")]
            for row in rows:
                row["priority"] = unit["section_priority"]
            response[unit["unit_id"]] = {"disposition":"extracted", "requirements":rows,
                                         "review_requirements":[], "reason":""}
        return response

    monkeypatch.setattr(parser.GeminiJDParser, "_generate", generate)
    client = TestClient(ui.app)
    client.post("/login", data={"username":"demo", "password":"demo-local-only"})
    created = client.post("/jobs", data={"input_mode":"text", "jd_text":SOURCE}, follow_redirects=False)
    assert created.status_code == 303
    location = created.headers["location"]
    job_id = location.rsplit("/", 1)[-1]

    def stored():
        return json.loads(ui.db().execute("select jd_input from jobs where id=?", (job_id,)).fetchone()[0])

    first = stored()
    assert first["validation_status"] == "valid"
    assert len([r for r in first["normalized"]["requirements"] if r["priority"] == "required"]) == 4
    assert first["normalized"]["source"]["qualification_ledger"]["total"] == 5
    assert 'class="jd-summary-count">4</strong>' in client.get(location).text
    assert f'id="retry-jd-form" method="post" action="/jobs/{job_id}/retry-jd"' in client.get(location).text

    # Simulate a previously saved JD that lost every required criterion.
    first["normalized"]["requirements"] = [r for r in first["normalized"]["requirements"] if r["priority"] == "preferred"]
    conn = ui.db()
    conn.execute("update jobs set jd_input=? where id=?", (json.dumps(first), job_id))
    conn.commit()
    previous_calls = len(generations)
    retried = client.post(f"/jobs/{job_id}/retry-jd", follow_redirects=False)
    assert retried.status_code == 303
    assert len(generations) > previous_calls
    final = stored()["normalized"]
    assert len([r for r in final["requirements"] if r["priority"] == "required"]) == 4
    assert final["source"]["qualification_ledger"]["total"] == 5
    page = client.get(location)
    assert page.status_code == 200
    assert 'class="jd-summary-count">4</strong>' in page.text
    assert "RESTful API" in page.text


def test_jd_view_shows_functional_language_ability_separately_from_level():
    payload = {"jd_id":"language-ui", "job_profile":{"title":"Backend Developer", "role":None, "target_level":None},
               "requirements":[{"id":identifier,"criterion":"languages","priority":"required","language":"English"}
                               for identifier in ("reading", "communication")],
               "review_requirements":[], "responsibilities":[], "uncertain_fields":[],
               "weights":{}, "scoring_policy":{}, "source":{}}
    normalized = normalize_jd_text("Requirements\nĐọc hiểu tài liệu kỹ thuật tiếng Anh.\nGiao tiếp tiếng Anh.", parser=MockJDParser(payload))
    display = ui.jd_for_display({"normalized":normalized})
    labels = display["normalized"]["must_have"]["languages"]
    assert labels == ["English · Giao tiếp", "English · Đọc hiểu"]
    assert display["normalized"]["jd_summary"]["required_count"] == 2
