from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from src.ui import app as ui

UI_ROOT = Path(__file__).resolve().parents[2]


def test_bug01_apply_phone_pattern_escapes_hyphen_for_regex_v_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(ui, "UPLOAD_ROOT", tmp_path / "uploads")
    from conftest import synthetic_normalize_jd_text
    monkeypatch.setattr(ui, "normalize_jd_text", synthetic_normalize_jd_text)
    client = TestClient(ui.app)
    client.post("/login", data={"username": "demo", "password": "demo-local-only"})
    jid = client.post(
        "/jobs",
        data={"title": "QA Phone Pattern", "jd_text": "Title: QA Phone Pattern\nSkills: Testing", "status": "open", "confirm_jd": "on"},
        follow_redirects=False,
    ).headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/apply/{jid}")
    assert page.status_code == 200
    match = re.search(r'id="contact-phone"[^>]*pattern="([^"]+)"', page.text)
    assert match is not None
    pattern = match.group(1)
    assert r"[\s.\-]" in pattern
    assert r"[\s.-]" not in pattern


def test_bug04_register_has_client_side_password_match_check(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    page = client.get("/recruiter/register")
    assert page.status_code == 200
    assert "setCustomValidity('Mật khẩu xác nhận không khớp.')" in page.text


def test_bug06_login_auth_links_have_i18n_keys_in_en_and_vi(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    login_html = client.get("/recruiter/login").text
    for key in ("login_forgot_password", "login_no_account", "login_create_account"):
        assert f'data-i18n="{key}"' in login_html
        for locale in ("vi.json", "en.json"):
            data = json.loads((UI_ROOT / "static" / "locales" / locale).read_text(encoding="utf-8"))
            assert key in data and data[key].strip()


def test_bug08_apply_invalid_job_id_renders_styled_404_page(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    res = client.get("/apply/00000000-0000-0000-0000-000000000000")
    assert res.status_code == 404
    assert "<!doctype html>" in res.text.lower()
    assert "/jobs/open" in res.text


def test_bug12_forgot_password_has_no_duplicate_back_to_login_link(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DATABASE_URL", "")
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "test.sqlite3")
    client = TestClient(ui.app)
    html = client.get("/recruiter/forgot-password").text
    assert html.count('href="/recruiter/login"') == 1
