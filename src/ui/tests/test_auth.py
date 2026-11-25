"""Tests for recruiter registration, password policy, lockout, change password, and SMTP reset."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from src.ui import app as ui


def test_register_and_login_with_username_or_email(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "auth.sqlite3")
    monkeypatch.delenv("REGISTRATION_INVITE_CODE", raising=False)
    client = TestClient(ui.app)

    # Weak password rejected
    weak = client.post(
        "/recruiter/register",
        data={
            "full_name": "Recruiter One",
            "username": "recruiter1",
            "email": "r1@example.com",
            "password": "short",
            "confirm_password": "short",
        },
        follow_redirects=False,
    )
    assert weak.status_code == 400

    # Valid registration
    created = client.post(
        "/recruiter/register",
        data={
            "full_name": "Recruiter One",
            "username": "recruiter1",
            "email": "R1@Example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    assert created.headers["location"] == "/recruiter/login?registered=1"

    # Duplicate email rejected
    dup = client.post(
        "/recruiter/register",
        data={
            "full_name": "Recruiter Two",
            "username": "recruiter2",
            "email": "r1@example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
        follow_redirects=False,
    )
    assert dup.status_code == 400

    # Login by email succeeds
    login_res = client.post(
        "/login",
        data={"username": "r1@example.com", "password": "StrongPass1"},
        follow_redirects=False,
    )
    assert login_res.status_code == 303
    assert login_res.headers["location"] == "/jobs"


def test_login_lockout_after_five_failed_attempts(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "lockout.sqlite3")
    monkeypatch.delenv("REGISTRATION_INVITE_CODE", raising=False)
    client = TestClient(ui.app)
    client.post(
        "/recruiter/register",
        data={
            "full_name": "Lock Test",
            "username": "lockuser",
            "email": "lock@example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
    )

    for attempt in range(4):
        res = client.post(
            "/login",
            data={"username": "lockuser", "password": "WrongPass1"},
            follow_redirects=False,
        )
        assert res.headers["location"] == "/recruiter/login?error=invalid", f"attempt {attempt}"

    fifth = client.post(
        "/login",
        data={"username": "lockuser", "password": "WrongPass1"},
        follow_redirects=False,
    )
    assert fifth.headers["location"] == "/recruiter/login?error=locked"

    # Even correct password is blocked while locked
    blocked = client.post(
        "/login",
        data={"username": "lockuser", "password": "StrongPass1"},
        follow_redirects=False,
    )
    assert blocked.headers["location"] == "/recruiter/login?error=locked"


def test_change_password_revokes_other_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "pwchange.sqlite3")
    monkeypatch.delenv("REGISTRATION_INVITE_CODE", raising=False)
    client_a = TestClient(ui.app)
    client_b = TestClient(ui.app)

    client_a.post(
        "/recruiter/register",
        data={
            "full_name": "Session User",
            "username": "sessuser",
            "email": "sess@example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
    )
    client_a.post("/login", data={"username": "sessuser", "password": "StrongPass1"})
    client_b.post("/login", data={"username": "sessuser", "password": "StrongPass1"})

    assert client_b.get("/jobs", follow_redirects=False).status_code == 200

    # Wrong current password fails
    bad = client_a.post(
        "/account/password",
        data={
            "current_password": "WrongPass1",
            "new_password": "NewStrongPass2",
            "confirm_password": "NewStrongPass2",
        },
        follow_redirects=False,
    )
    assert bad.status_code == 400

    # Valid password change succeeds and revokes client_b session
    ok = client_a.post(
        "/account/password",
        data={
            "current_password": "StrongPass1",
            "new_password": "NewStrongPass2",
            "confirm_password": "NewStrongPass2",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert ok.headers["location"] == "/account?password_changed=1"
    assert client_a.get("/jobs", follow_redirects=False).status_code == 200
    assert client_b.get("/jobs", follow_redirects=False).status_code == 303


def test_forgot_and_reset_password_via_smtp(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "reset.sqlite3")
    monkeypatch.delenv("REGISTRATION_INVITE_CODE", raising=False)
    sent_emails: list[dict[str, str]] = []

    def fake_send(to_email: str, reset_url: str, username: str) -> bool:
        sent_emails.append({"to": to_email, "url": reset_url, "username": username})
        return True

    monkeypatch.setattr(ui, "send_password_reset_email", fake_send)
    monkeypatch.setattr(ui, "smtp_is_configured", lambda: True)

    client = TestClient(ui.app)
    client.post(
        "/recruiter/register",
        data={
            "full_name": "Reset User",
            "username": "resetuser",
            "email": "reset@example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
    )
    client.post("/login", data={"username": "resetuser", "password": "StrongPass1"})

    req = client.post("/recruiter/forgot-password", data={"email": "reset@example.com"})
    assert req.status_code == 200
    assert len(sent_emails) == 1
    token = parse_qs(urlparse(sent_emails[0]["url"]).query)["token"][0]

    # Reset page valid
    assert client.get(f"/recruiter/reset-password?token={token}").status_code == 200

    # Submit new password
    reset_res = client.post(
        "/recruiter/reset-password",
        data={
            "token": token,
            "new_password": "ResetPass2",
            "confirm_password": "ResetPass2",
        },
        follow_redirects=False,
    )
    assert reset_res.status_code == 303
    assert reset_res.headers["location"] == "/recruiter/login?reset=1"

    # Old session revoked
    assert client.get("/jobs", follow_redirects=False).status_code == 303

    # Token cannot be reused
    reuse = client.post(
        "/recruiter/reset-password",
        data={
            "token": token,
            "new_password": "ResetPass3",
            "confirm_password": "ResetPass3",
        },
        follow_redirects=False,
    )
    assert reuse.status_code == 400

    # Login with new password works
    login_new = client.post(
        "/login",
        data={"username": "resetuser", "password": "ResetPass2"},
        follow_redirects=False,
    )
    assert login_new.status_code == 303
    assert login_new.headers["location"] == "/jobs"


def test_registration_invite_code_and_account_audit_log(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "DB_PATH", tmp_path / "invite.sqlite3")
    monkeypatch.setenv("REGISTRATION_INVITE_CODE", "IUH-2026")
    client = TestClient(ui.app)

    # Page shows invite field
    reg_page = client.get("/recruiter/register")
    assert reg_page.status_code == 200
    assert 'name="invite_code"' in reg_page.text

    # Wrong invite code rejected
    bad = client.post(
        "/recruiter/register",
        data={
            "full_name": "Invited User",
            "username": "invuser",
            "email": "inv@example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
            "invite_code": "WRONG",
        },
        follow_redirects=False,
    )
    assert bad.status_code == 400

    # Valid invite code accepted
    ok = client.post(
        "/recruiter/register",
        data={
            "full_name": "Invited User",
            "username": "invuser",
            "email": "inv@example.com",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
            "invite_code": "IUH-2026",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303

    # Login and check audit log rendered on /account
    client.post("/login", data={"username": "invuser", "password": "StrongPass1"})
    acc = client.get("/account")
    assert acc.status_code == 200
    assert "Nhật ký hoạt động bảo mật" in acc.text
    assert "register" in acc.text
    assert "login" in acc.text
