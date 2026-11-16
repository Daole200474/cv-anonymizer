"""Canonical job-description normalization and validation."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from src.common.key_rotator import KeyRotator, get_global_rotator

DEFAULT_WEIGHTS = {
    "skills": 0.30, "tools": 0.25, "experience": 0.20,
    "projects": 0.10, "education_certifications": 0.10, "languages": 0.05,
}
CRITERIA = {"skills", "tools", "experience", "projects", "education", "certifications", "languages"}
PRIORITIES = {"required", "preferred"}
TOP_LEVEL = {
    "jd_id", "job_profile", "requirements", "responsibilities", "weights",
    "scoring_policy", "uncertain_fields", "source",
}
TOOL_ALIASES = {
    "jira software": "Jira", "jira tool": "Jira", "postman api": "Postman",
    "microsoft sql server": "SQL Server",
}


class JDValidationError(ValueError):
    """Raised when a normalized JD cannot be used for scoring."""


class JDParserBlocked(RuntimeError):
    """Raised when LLM parsing was requested but no API key is available."""


class JDParser(Protocol):
    def parse(self, text: str) -> dict[str, Any]: ...


@dataclass
class MockJDParser:
    payload: dict[str, Any]

    def parse(self, text: str) -> dict[str, Any]:
        result = dict(self.payload)
        result["source"] = {"type": "txt", "parser": "mock", "confidence": 1.0}
        return result


def _text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _number(value: Any, *, field: str) -> float | None:
    if value in (None, "", "unknown"):
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise JDValidationError(f"{field} must be numeric or null") from exc


def _canonical_tool(value: str) -> str:
    return TOOL_ALIASES.get(value.casefold(), value)


def _requirement(raw: Any, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise JDValidationError("each requirement must be an object")
    criterion, priority = _text(raw.get("criterion")), _text(raw.get("priority"))
    if criterion not in CRITERIA:
        raise JDValidationError(f"requirement {index} has an invalid criterion")
    if priority not in PRIORITIES:
        raise JDValidationError(f"requirement {index} priority must be required or preferred")
    name = _text(raw.get("name"))
    canonical_name = _text(raw.get("canonical_name")) or name
    language, domain = _text(raw.get("language")), _text(raw.get("domain"))
    degree, major = _text(raw.get("degree")), _text(raw.get("major"))
    minimum_years = _number(raw.get("minimum_years"), field="minimum_years")
    minimum_score = _number(raw.get("minimum_score"), field="minimum_score")
    if criterion in {"skills", "tools", "certifications"} and not name:
        raise JDValidationError(f"requirement {index} needs name")
    if criterion == "projects" and not (domain or name):
        raise JDValidationError(f"requirement {index} needs domain or name")
    if criterion == "experience" and minimum_years is None:
        raise JDValidationError(f"requirement {index} needs minimum_years")
    if criterion == "languages" and not language:
        raise JDValidationError(f"requirement {index} needs language")
    if criterion == "education" and not (degree or major or name):
        raise JDValidationError(f"requirement {index} needs degree, major or name")
    if criterion == "tools" and canonical_name:
        canonical_name = _canonical_tool(canonical_name)
    return {
        "id": _text(raw.get("id")) or f"requirement-{index}",
        "criterion": criterion, "priority": priority,
        "name": name, "canonical_name": canonical_name,
        "minimum_years": minimum_years, "domain": domain,
        "language": language, "minimum_cefr": _text(raw.get("minimum_cefr")),
        "score_type": _text(raw.get("score_type")), "minimum_score": minimum_score,
        "degree": degree, "major": major,
    }


def _policy(value: Any) -> dict[str, Any]:
    raw = value if isinstance(value, dict) else {}
    required = _number(raw.get("required_multiplier", 1.0), field="required_multiplier")
    preferred = _number(raw.get("preferred_multiplier", 0.5), field="preferred_multiplier")
    if required is None or preferred is None or required <= 0 or preferred < 0:
        raise JDValidationError("priority multipliers are invalid")
    return {
        "required_multiplier": required, "preferred_multiplier": preferred,
        "experience_mode": _text(raw.get("experience_mode")) or "proportional",
        "empty_criterion_rule": _text(raw.get("empty_criterion_rule")) or "exclude_and_renormalize",
        "match_mode": _text(raw.get("match_mode")) or "case_insensitive_and_normalized",
    }


def validate_jd(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate exactly one canonical JD contract; legacy JD JSON is rejected."""
    if not isinstance(payload, dict):
        raise JDValidationError("JD must be a JSON object")
    missing, extra = TOP_LEVEL - set(payload), set(payload) - TOP_LEVEL
    if missing:
        raise JDValidationError(f"missing_top_level={','.join(sorted(missing))}")
    if extra:
        raise JDValidationError(f"unexpected_top_level={','.join(sorted(extra))}")
    profile = payload.get("job_profile")
    if not isinstance(profile, dict) or not _text(profile.get("title")):
        raise JDValidationError("job_profile.title is required")
    if not isinstance(payload.get("requirements"), list):
        raise JDValidationError("requirements must be an array")
    requirements = [_requirement(item, index) for index, item in enumerate(payload["requirements"], start=1)]
    if len({item["id"] for item in requirements}) != len(requirements):
        raise JDValidationError("requirement ids must be unique")
    weights = payload.get("weights")
    if not isinstance(weights, dict) or set(weights) != set(DEFAULT_WEIGHTS):
        raise JDValidationError(f"weights must contain exactly: {', '.join(DEFAULT_WEIGHTS)}")
    normalized_weights = {key: _number(value, field=f"weight {key}") for key, value in weights.items()}
    if any(value is None or value < 0 for value in normalized_weights.values()):
        raise JDValidationError("weights must be non-negative")
    if abs(sum(normalized_weights.values()) - 1.0) > 1e-6:
        raise JDValidationError("weights must sum to 1.0")
    if not isinstance(payload.get("responsibilities"), list):
        raise JDValidationError("responsibilities must be an array")
    if not isinstance(payload.get("uncertain_fields"), list):
        raise JDValidationError("uncertain_fields must be an array")
    if not isinstance(payload.get("source"), dict):
        raise JDValidationError("source must be an object")
    return {
        "jd_id": _text(payload.get("jd_id")) or "jd-unnamed",
        "job_profile": {
            "title": _text(profile.get("title")), "role": _text(profile.get("role")),
            "target_level": _text(profile.get("target_level")),
        },
        "requirements": requirements,
        "responsibilities": [text for text in (_text(item) for item in payload["responsibilities"]) if text],
        "weights": normalized_weights, "scoring_policy": _policy(payload.get("scoring_policy")),
        "uncertain_fields": [item for item in payload["uncertain_fields"] if isinstance(item, dict)],
        "source": payload["source"],
    }


@dataclass
class GeminiJDParser:
    api_key: str | None = None
    model: str = "gemini-2.0-flash"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout: float = 120.0

    def parse(self, text: str) -> dict[str, Any]:
        prompt = (
            "Return one JSON object with exactly: jd_id, job_profile, requirements, "
            "responsibilities, weights, scoring_policy, uncertain_fields, source. "
            "Each requirement has criterion (skills|tools|experience|projects|education|"
            "certifications|languages), priority (required|preferred), name, canonical_name, "
            "minimum_years, domain, language, minimum_cefr, score_type, minimum_score, degree "
            "and major. Extract only explicit requirements. Create one requirement for every "
            "skill, tool, language, certificate and project domain. Do not infer from a title "
            "or include salary, location, benefits, personality or contact data. JSON only.\n\n"
            f"JOB DESCRIPTION:\n{text}"
        )
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }).encode("utf-8")
        rotator = KeyRotator([key.strip() for key in self.api_key.split(",") if key.strip()]) if self.api_key else get_global_rotator()
        attempts = max(int(os.getenv("LLM_RETRY_ATTEMPTS", "4")), rotator.total_keys)
        models = [self.model, *[item.strip() for item in (os.getenv("LLM_FALLBACK_MODELS") or "gemini-2.0-flash-lite,gemini-1.5-flash").split(",") if item.strip() and item.strip() != self.model]]
        data: dict[str, Any] | None = None
        last_error: Exception | None = None
        for model in models:
            for attempt in range(attempts):
                key = rotator.get_current_key()
                request = urllib.request.Request(f"{self.base_url.rstrip('/')}/models/{model.strip().lower()}:generateContent?key={key}", data=body, headers={"Content-Type": "application/json"}, method="POST")
                try:
                    with urllib.request.urlopen(request, timeout=self.timeout) as response:
                        data = json.loads(response.read().decode("utf-8"))
                    break
                except urllib.error.HTTPError as exc:
                    details = exc.read().decode("utf-8", errors="replace")[:1000]
                    last_error = JDValidationError(f"Gemini HTTP {exc.code}: {details}")
                    if exc.code == 429 or (exc.code == 403 and "quota" in details.lower()):
                        rotator.rotate_on_quota_exceeded(key)
                    elif exc.code not in {500, 503}:
                        raise last_error from exc
                except (urllib.error.URLError, TimeoutError) as exc:
                    last_error = JDValidationError(f"Gemini request failed: {exc}")
                if attempt < attempts - 1:
                    time.sleep(min(8, 2 ** attempt))
            if data is not None:
                break
        if data is None:
            raise last_error or JDValidationError("Gemini request failed")
        content = "\n".join(str(part.get("text", "")) for part in data["candidates"][0]["content"]["parts"]).strip()
        try:
            value = json.loads(content)
        except json.JSONDecodeError:
            start, end = content.find("{"), content.rfind("}")
            if start < 0 or end <= start:
                raise
            value = json.loads(content[start:end + 1])
        if not isinstance(value, dict):
            raise JDValidationError("LLM response must be a JSON object")
        return value


def provider_from_environment() -> JDParser:
    rotator = get_global_rotator()
    if not rotator.has_keys():
        raise JDParserBlocked("LLM_API_KEY is not set; provide JD JSON or configure the parser key in .env")
    return GeminiJDParser(
        rotator.get_current_key(),
        model=os.getenv("LLM_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-2.0-flash",
        base_url=os.getenv("LLM_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
        timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
    )


def normalize_jd_json(payload: dict[str, Any]) -> dict[str, Any]:
    return validate_jd(payload)


def normalize_jd_text(text: str, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    if not text.strip():
        raise JDValidationError("JD text is empty")
    parsed = (parser or provider_from_environment()).parse(text)
    parsed["weights"] = weights or dict(DEFAULT_WEIGHTS)
    source = parsed.get("source")
    parsed["source"] = source if isinstance(source, dict) else {"note": str(source or "")}
    parsed["source"].setdefault("type", "txt")
    parsed["source"].setdefault("parser", "llm")
    parsed["source"].setdefault("confidence", 0.0)
    parsed["source"].setdefault("weights_source", "override" if weights else "default")
    return validate_jd(parsed)


def load_and_normalize(path: Path, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return normalize_jd_json(json.loads(text))
    return normalize_jd_text(text, parser=parser, weights=weights)
