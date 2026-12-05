"""Compatibility import for the JD extraction module.

JD parsing belongs to ``src/extract``. This facade keeps existing scoring and
UI imports working while scoring itself remains responsible only for matching
validated CV JSON with validated JD JSON.
"""

from __future__ import annotations

import sys
from pathlib import Path

_EXTRACT_SRC = Path(__file__).resolve().parents[1] / "extract" / "src"
if str(_EXTRACT_SRC) not in sys.path:
    sys.path.insert(0, str(_EXTRACT_SRC))

from jd_extraction import (  # noqa: E402,F401
    DEFAULT_WEIGHTS,
    active_criteria,
    equal_active_weights,
    GeminiJDParser,
    JDParser,
    JDParserBlocked,
    JDValidationError,
    MockJDParser,
    load_and_normalize,
    normalize_jd_json,
    normalize_jd_text,
    validate_jd,
    jd_is_publishable,
)

__all__ = [
    "DEFAULT_WEIGHTS",
    "active_criteria",
    "equal_active_weights",
    "GeminiJDParser",
    "JDParser",
    "JDParserBlocked",
    "JDValidationError",
    "MockJDParser",
    "load_and_normalize",
    "normalize_jd_json",
    "normalize_jd_text",
    "validate_jd",
    "jd_is_publishable",
]
