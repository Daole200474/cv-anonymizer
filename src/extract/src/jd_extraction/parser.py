"""JD normalization and validation for the extraction module."""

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
    "skills": 0.30,
    "tools": 0.25,
    "experience": 0.20,
    "projects": 0.10,
    "education_certifications": 0.10,
    "languages": 0.05,
}
LIST_FIELDS = ("skills", "tools", "education", "certifications", "languages", "project_domains")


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
    api_key: str | None = None
    model: str = "gemini-3.6-flash"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout: float = 120.0

    def parse(self, text: str) -> dict[str, Any]:
        prompt = (
            "You are a deterministic job-description extraction engine. Return ONLY one valid JSON object; "
            "never return Markdown or commentary.\n\n"
            "SCHEMA: schema_version, jd_id, title, role, must_have, nice_to_have, responsibilities, weights, scoring_rules, uncertain_fields, source.\n"
            "Each must_have/nice_to_have object contains exactly: skills, tools, min_years_experience, "
            "education, certifications, languages, project_domains. Omit categories not mentioned.\n\n"
            "RULES:\n"
            "- Extract only requirements explicitly supported by the JD. Do not invent a tool, degree, year, "
            "language, certificate, project, or role.\n"
            "- Required/Must have/Bắt buộc goes to must_have. Preferred/Nice to have/Lợi thế goes to nice_to_have.\n"
            "- tools contains named software, frameworks, databases, platforms, or standards such as Postman, "
            "Jira, Selenium, SQL, Git, or OWASP Top 10. Do not put laptop, salary, location, benefits, or personality in tools.\n"
            "- skills contains capabilities and methods. project_domains contains domains such as E-commerce, CRM, or ERP; "
            "do not invent named projects. education/certifications/languages are separate.\n"
            "- Extract an explicit number of years into min_years_experience. If the JD does not state years, use null; "
            "do not infer 0 from a junior title.\n"
            "- If title or role is inferred from context, keep the value but add an uncertain_fields entry with a reason.\n"
            "- Omit categories not mentioned instead of creating meaningless empty arrays. Preserve the source language.\n"
            "- weights must be exactly skills 0.30, tools 0.25, experience 0.20, projects 0.10, "
            "education_certifications 0.10, languages 0.05 unless a user-supplied override is provided.\n\n"
            f"JOB DESCRIPTION:\n{text}"
        )
        body = json.dumps({
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }).encode("utf-8")
        fallback_models = [
            item.strip() for item in (
                os.getenv("LLM_FALLBACK_MODELS") or "gemini-2.0-flash-lite,gemini-1.5-flash"
            ).split(",") if item.strip() and item.strip() != self.model
        ]
        data: dict[str, Any] | None = None
        last_error: Exception | None = None
        rotator = (
            KeyRotator([k.strip() for k in self.api_key.split(",") if k.strip()])
            if self.api_key
            else get_global_rotator()
        )
        attempts = max(int(os.getenv("LLM_RETRY_ATTEMPTS", "4")), rotator.total_keys)
        for model in [self.model, *fallback_models]:
            model_name = model.strip().lower()
            for attempt in range(attempts):
                active_key = rotator.get_current_key()
                request = urllib.request.Request(
                    f"{self.base_url.rstrip('/')}/models/{model_name}:generateContent?key={active_key}",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(request, timeout=self.timeout) as response:
                        data = json.loads(response.read().decode("utf-8"))
                    break
                except urllib.error.HTTPError as exc:
                    details = exc.read().decode("utf-8", errors="replace")[:1000]
                    last_error = JDValidationError(f"Gemini HTTP {exc.code}: {details}")
                    if exc.code == 429 or (exc.code == 403 and "quota" in details.lower()):
                        rotator.rotate_on_quota_exceeded(active_key)
                    elif exc.code not in {500, 503}:
                        raise last_error from exc
                    if attempt < attempts - 1:
                        time.sleep(min(8, 2 ** attempt))
                except (urllib.error.URLError, TimeoutError) as exc:
                    last_error = JDValidationError(f"Gemini request failed: {exc}")
                    if attempt < attempts - 1:
                        time.sleep(min(8, 2 ** attempt))
            if data is not None:
                break
        if data is None:
            raise last_error or JDValidationError("Gemini request failed")
        content = "\n".join(
            str(part.get("text", ""))
            for part in data["candidates"][0]["content"]["parts"]
        ).strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        try:
            value = json.loads(content)
        except json.JSONDecodeError:
            start, end = content.find("{"), content.rfind("}")
            if start < 0 or end <= start:
                raise
            value = json.loads(content[start : end + 1])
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


def _canonical_tool(value: str) -> str:
    aliases = {
        "jira software": "Jira",
        "jira tool": "Jira",
        "postman api": "Postman",
        "microsoft sql server": "SQL Server",
    }
    return aliases.get(value.casefold(), value)


def _bucket(value: Any) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    output = {
        field: _as_list(value.get(field))
        for field in LIST_FIELDS
        if value.get(field) not in (None, "", [])
    }
    if "tools" in output:
        output["tools"] = list(dict.fromkeys(_canonical_tool(item) for item in output["tools"]))
    if "projects" in value and "project_domains" not in output:
        domains = _as_list(value.get("projects"))
        if domains:
            output["project_domains"] = domains
    if "min_years_experience" in value:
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
        "schema_version": str(payload.get("schema_version") or "1.0"),
        "jd_id": str(payload.get("jd_id") or "jd-unnamed"),
        "title": str(payload.get("title") or "Untitled job"),
        "role": str(payload.get("role") or ""),
        "must_have": _bucket(payload.get("must_have")),
        "nice_to_have": _bucket(payload.get("nice_to_have")),
        "responsibilities": _as_list(payload.get("responsibilities")),
        "weights": normalized_weights,
        "scoring_rules": payload.get("scoring_rules") if isinstance(payload.get("scoring_rules"), dict) else {
            "must_have_mode": "soft",
            "experience_scoring": "proportional",
            "empty_group_rule": "exclude_and_renormalize",
            "matching": "case_insensitive_and_normalized",
            "evidence_source": "skills_and_responsibilities",
        },
        "uncertain_fields": payload.get("uncertain_fields") if isinstance(payload.get("uncertain_fields"), list) else [],
        "source": payload.get("source") if isinstance(payload.get("source"), dict) else {"type": "json", "parser": "manual"},
    }
    return output


def normalize_jd_json(payload: dict[str, Any]) -> dict[str, Any]:
    return validate_jd(payload)


def normalize_jd_text(text: str, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    if not text.strip():
        raise JDValidationError("JD text is empty")
    parsed = (parser or provider_from_environment()).parse(text)
    parsed["weights"] = weights or dict(DEFAULT_WEIGHTS)
    raw_source = parsed.get("source")
    if isinstance(raw_source, dict):
        source_details = dict(raw_source)
    elif raw_source in (None, ""):
        source_details = {}
    else:
        # Some providers return ``source`` as a label/string. Keep it as a
        # note instead of attempting ``dict(string)`` and crashing.
        source_details = {"note": str(raw_source)}
    source = {"type": "txt", "parser": "llm", "confidence": 0.0, **source_details}
    source.setdefault("weights_source", "override" if weights else "default")
    parsed["source"] = source
    return validate_jd(parsed)


def load_and_normalize(path: Path, *, parser: JDParser | None = None, weights: dict[str, float] | None = None) -> dict[str, Any]:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return normalize_jd_json(json.loads(text))
    return normalize_jd_text(text, parser=parser, weights=weights)
