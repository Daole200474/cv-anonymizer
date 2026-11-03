"""JD normalization and validation for the deterministic scoring pipeline."""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


DEFAULT_WEIGHTS = {
    "skills": 0.30,
    "tools": 0.25,
    "experience": 0.20,
    "projects": 0.10,
    "education_certifications": 0.10,
    "languages": 0.05,
}
LIST_FIELDS = ("skills", "tools", "projects", "education", "certifications", "languages")


class JDValidationError(ValueError):
    """Raised when a normalized JD cannot be used for scoring."""


class JDParserBlocked(RuntimeError):
    """Raised when LLM parsing was requested but no API key is available."""


class JDParser(Protocol):
    def parse(self, text: str) -> dict[str, Any]: ...


@dataclass
class MockJDParser:
    """Deterministic parser used by tests; it never invents a production result."""

    payload: dict[str, Any]

    def parse(self, text: str) -> dict[str, Any]:
        result = dict(self.payload)
        result["source"] = {"type": "txt", "parser": "mock", "confidence": 1.0}
        return result


@dataclass
class GeminiJDParser:
    api_key: str
    model: str = "gemini-3.6-flash"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout: float = 120.0

    def parse(self, text: str) -> dict[str, Any]:
        prompt = (
            "Convert this job description into the requested JSON schema. Return only valid JSON. "
            "Do not invent requirements. Put uncertain or ambiguous values in uncertain_fields. "
            "Keep lists empty when the JD does not state a requirement.\n\n"
            "SCHEMA: jd_id, title, role, must_have, nice_to_have, weights, uncertain_fields, source.\n"
            "must_have and nice_to_have contain skills, tools, min_years_experience, projects, "
            "education, certifications, languages. Use null when a scalar is unknown.\n\n"
            f"JOB DESCRIPTION:\n{text}"
        )
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/models/{self.model}:generateContent?key={self.api_key}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        content = "\n".join(
            str(part.get("text", ""))
            for part in data["candidates"][0]["content"]["parts"]
        ).strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        value = json.loads(content)
        if not isinstance(value, dict):
            raise JDValidationError("LLM response must be a JSON object")
        return value


def provider_from_environment() -> JDParser:
    key = os.getenv("LLM_API_KEY")
    if not key:
        raise JDParserBlocked("LLM_API_KEY is not set; provide JD JSON or configure the parser key")
    return GeminiJDParser(
        key,
        model=os.getenv("LLM_MODEL", "gemini-3.6-flash"),
        base_url=os.getenv("LLM_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
        timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "120")),
    )


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if not isinstance(value, list):
        raise JDValidationError("list fields must be arrays or strings")
    result = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("name") or item.get("value") or item.get("label")
        if item is not None and str(item).strip():
            result.append(str(item).strip())
    return list(dict.fromkeys(result))


def _bucket(value: Any) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    output = {field: _as_list(value.get(field)) for field in LIST_FIELDS}
    output["education_certifications"] = list(dict.fromkeys(output["education"] + output["certifications"]))
    years = value.get("min_years_experience")
    if years in (None, "", "unknown"):
        output["min_years_experience"] = None
    else:
        try:
            output["min_years_experience"] = float(years)
        except (TypeError, ValueError) as exc:
            raise JDValidationError("min_years_experience must be numeric or null") from exc
    return output


def validate_jd(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise JDValidationError("JD must be a JSON object")
    weights = payload.get("weights")
    if not isinstance(weights, dict) or set(weights) != set(DEFAULT_WEIGHTS):
        raise JDValidationError(f"weights must contain exactly: {', '.join(DEFAULT_WEIGHTS)}")
    normalized_weights = {}
    for key, value in weights.items():
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise JDValidationError(f"weight {key} must be numeric") from exc
        if number < 0:
            raise JDValidationError(f"weight {key} cannot be negative")
        normalized_weights[key] = number
    if abs(sum(normalized_weights.values()) - 1.0) > 1e-6:
        raise JDValidationError("weights must sum to 1.0")
    output = {
        "jd_id": str(payload.get("jd_id") or "jd-unnamed"),
        "title": str(payload.get("title") or "Untitled job"),
        "role": str(payload.get("role") or ""),
        "must_have": _bucket(payload.get("must_have")),
        "nice_to_have": _bucket(payload.get("nice_to_have")),
        "weights": normalized_weights,
        "uncertain_fields": payload.get("uncertain_fields") if isinstance(payload.get("uncertain_fields"), list) else [],
        "source": payload.get("source") if isinstance(payload.get("source"), dict) else {"type": "json", "parser": "manual", "confidence": 1.0},
    }
    return output


def normalize_jd_json(payload: dict[str, Any]) -> dict[str, Any]:
    return validate_jd(payload)


def normalize_jd_text(text: str, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    if not text.strip():
        raise JDValidationError("JD text is empty")
    parsed = (parser or provider_from_environment()).parse(text)
    parsed["weights"] = weights or dict(DEFAULT_WEIGHTS)
    source = dict(parsed.get("source") or {})
    source.setdefault("weights_source", "override" if weights else "default")
    parsed["source"] = source
    return validate_jd(parsed)


def load_and_normalize(path: Path, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return normalize_jd_json(json.loads(text))
    return normalize_jd_text(text, parser=parser, weights=weights)
