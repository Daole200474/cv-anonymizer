"""Authentication, password policy, and SMTP password-reset helpers for recruiter UI."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 15
RESET_TOKEN_EXPIRE_MINUTES = 15


def normalize_username(username: str) -> str:
    return username.strip()


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_username(username: str) -> str | None:
    cleaned = normalize_username(username)
    if not USERNAME_RE.match(cleaned):
        return "Tên đăng nhập phải từ 3 đến 32 ký tự, chỉ gồm chữ cái, số và các ký tự _, ., -."
    return None


def validate_email(email: str) -> str | None:
    cleaned = normalize_email(email)
    if not cleaned or len(cleaned) > 254 or not EMAIL_RE.match(cleaned):
        return "Địa chỉ email không hợp lệ."
    return None


def validate_password_strength(password: str) -> str | None:
    if len(password) < 8:
        return "Mật khẩu phải có ít nhất 8 ký tự."
    if len(password) > 128:
        return "Mật khẩu không được vượt quá 128 ký tự."
    if not any(ch.isupper() for ch in password):
        return "Mật khẩu phải chứa ít nhất 1 chữ cái viết hoa."
    if not any(ch.islower() for ch in password):
        return "Mật khẩu phải chứa ít nhất 1 chữ cái viết thường."
    if not any(ch.isdigit() for ch in password):
        return "Mật khẩu phải chứa ít nhất 1 chữ số."
    return None


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_reset_token() -> tuple[str, str]:
    raw_token = secrets.token_urlsafe(32)
    return raw_token, hash_token(raw_token)


def smtp_is_configured() -> bool:
    return bool(os.getenv("SMTP_HOST", "").strip())


def send_password_reset_email(to_email: str, reset_url: str, username: str) -> bool:
    """Send password reset link via configured SMTP server.

    Returns True when sent successfully, False when SMTP is not configured.
    Raises RuntimeError if SMTP is configured but delivery fails.
    """
    host = os.getenv("SMTP_HOST", "").strip()
    if not host:
        logger.warning("SMTP_HOST is not configured; password reset email was not sent.")
        return False

    port = int(os.getenv("SMTP_PORT", "587").strip() or "587")
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip() or smtp_user or f"no-reply@{host}"
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() not in {"0", "false", "no"}

    msg = EmailMessage()
    msg["Subject"] = "Đặt lại mật khẩu - CV Anonymizer"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        f"Xin chào {username},\n\n"
        "Hệ thống nhận được yêu cầu đặt lại mật khẩu cho tài khoản nhà tuyển dụng của bạn.\n"
        f"Vui lòng truy cập liên kết sau để đặt mật khẩu mới (hiệu lực trong {RESET_TOKEN_EXPIRE_MINUTES} phút):\n\n"
        f"{reset_url}\n\n"
        "Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email này.\n"
    )

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                if use_tls:
                    server.starttls()
                if smtp_user and smtp_password:
                    server.login(smtp_user, smtp_password)
                server.send_message(msg)
        return True
    except Exception as exc:
        logger.error("Failed to send password reset email: %s", exc)
        raise RuntimeError("Không thể gửi email đặt lại mật khẩu qua máy chủ SMTP.") from exc
