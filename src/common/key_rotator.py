"""Quản lý tập trung và tự động xoay vòng danh sách API Key cho toàn bộ hệ thống."""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import urllib.error


def _auto_load_env() -> None:
    """Tự động tìm và nạp file .env từ thư mục hiện tại lên các thư mục cha."""
    if os.getenv("LLM_ENV_ONLY") == "1":
        return
    try:
        from dotenv import load_dotenv
        cur = Path.cwd()
        for parent in [cur, *cur.parents]:
            candidate = parent / ".env"
            if candidate.is_file():
                load_dotenv(candidate, override=True)
                return
    except Exception:
        pass

    # Fallback tự đọc .env cơ bản nếu môi trường chưa cài python-dotenv
    cur = Path.cwd()
    for parent in [cur, *cur.parents]:
        candidate = parent / ".env"
        if candidate.is_file():
            try:
                for line in candidate.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip().strip("'\"")
                    if k:
                        os.environ[k] = v
                return
            except Exception:
                pass


_auto_load_env()


class KeyRotator:
    """Quản lý danh sách API Key và tự động đổi key khi bị hết hạn ngạch (quota/429)."""

    def __init__(
        self,
        keys: Optional[List[str]] = None,
        env_vars: Optional[List[str]] = None,
    ) -> None:
        self._lock = threading.Lock()
        self._env_vars = env_vars or ["LLM_API_KEYS", "LLM_API_KEY", "GEMINI_API_KEY"]
        self._keys: List[str] = []
        self._cooldowns: Dict[str, float] = {}
        self._current_index: int = 0

        if keys:
            self._keys = [k.strip() for k in keys if k and k.strip()]
        else:
            self._load_from_env()

    def _load_from_env(self) -> None:
        """Nạp danh sách keys từ các biến môi trường cấu hình."""
        _auto_load_env()
        found: List[str] = []
        for var_name in self._env_vars:
            val = os.getenv(var_name, "").strip()
            if not val:
                continue
            parts = re.split(r"[,;\n\r]+", val)
            for p in parts:
                cleaned = p.strip().strip("'\"")
                if cleaned and cleaned not in found:
                    found.append(cleaned)
        self._keys = found

    def reload(self) -> None:
        """Nạp lại danh sách key từ biến môi trường/file .env."""
        with self._lock:
            self._load_from_env()

    @property
    def total_keys(self) -> int:
        with self._lock:
            return len(self._keys)

    def has_keys(self) -> bool:
        with self._lock:
            return bool(self._keys)

    def get_current_key(self) -> str:
        """Lấy key đang sử dụng hiện tại."""
        with self._lock:
            if not self._keys:
                self._load_from_env()
            if not self._keys:
                raise ValueError("Chưa cấu hình API Key nào (cần đặt LLM_API_KEYS hoặc LLM_API_KEY trong file .env).")
            return self._keys[self._current_index % len(self._keys)]

    def rotate_on_quota_exceeded(self, failed_key: Optional[str] = None, cooldown_seconds: float = 60.0) -> str:
        """Đánh dấu key hiện tại chạm quota và đổi sang key kế tiếp chưa bị cooldown."""
        with self._lock:
            if not self._keys:
                raise ValueError("Chưa cấu hình API Key nào để xoay vòng.")

            target_key = failed_key or self._keys[self._current_index % len(self._keys)]
            self._cooldowns[target_key] = time.time() + cooldown_seconds

            now = time.time()
            n = len(self._keys)
            for i in range(1, n + 1):
                cand_idx = (self._current_index + i) % n
                cand_key = self._keys[cand_idx]
                if self._cooldowns.get(cand_key, 0.0) <= now:
                    self._current_index = cand_idx
                    return cand_key

            # Nếu tất cả các key đều đang trong thời gian cooldown, vẫn chuyển sang key kế tiếp
            self._current_index = (self._current_index + 1) % n
            return self._keys[self._current_index]

    def execute(
        self,
        call_fn: Callable[[str], Any],
        max_retries: Optional[int] = None,
        cooldown_seconds: float = 60.0,
    ) -> Any:
        """Thực thi hàm call_fn(api_key), tự động đổi key nếu gặp lỗi HTTP 429 hoặc hết quota."""
        total = self.total_keys or 1
        retries = max_retries if max_retries is not None else max(4, total * 2)
        last_error: Optional[Exception] = None

        for attempt in range(retries):
            current_key = self.get_current_key()
            try:
                return call_fn(current_key)
            except urllib.error.HTTPError as exc:
                err_text = exc.read().decode("utf-8", errors="ignore")
                is_quota = exc.code == 429 or (exc.code == 403 and ("quota" in err_text.lower() or "resource_exhausted" in err_text.lower()))
                if is_quota:
                    last_error = exc
                    self.rotate_on_quota_exceeded(current_key, cooldown_seconds=cooldown_seconds)
                    if attempt < retries - 1 and self.total_keys > 1:
                        time.sleep(1.0)
                        continue
                raise exc
            except Exception as exc:
                err_str = str(exc).lower()
                if "429" in err_str or "resource_exhausted" in err_str or "quota exceeded" in err_str:
                    last_error = exc
                    self.rotate_on_quota_exceeded(current_key, cooldown_seconds=cooldown_seconds)
                    if attempt < retries - 1 and self.total_keys > 1:
                        time.sleep(1.0)
                        continue
                raise exc

        if last_error:
            raise last_error
        raise RuntimeError(f"Tất cả {total} API key đều gặp lỗi hoặc hết quota.")


_GLOBAL_ROTATOR: Optional[KeyRotator] = None
_GLOBAL_LOCK = threading.Lock()


def get_global_rotator() -> KeyRotator:
    """Trả về Singleton instance dùng chung toàn hệ thống."""
    global _GLOBAL_ROTATOR
    with _GLOBAL_LOCK:
        if _GLOBAL_ROTATOR is None:
            _GLOBAL_ROTATOR = KeyRotator()
        return _GLOBAL_ROTATOR
