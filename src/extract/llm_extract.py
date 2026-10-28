"""Provider interface for per-section extraction with a safe offline mock."""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol


class LLMProvider(Protocol):
    def extract(self, section: str, text: str, baseline: dict[str, Any]) -> dict[str, Any]: ...


@dataclass
class MockProvider:
    """Deterministic provider used by tests and local runs without an API key."""
    def extract(self, section: str, text: str, baseline: dict[str, Any]) -> dict[str, Any]:
        return {section: baseline.get(section, [])}


@dataclass
class GeminiProvider:
    api_key: str
    model: str = "gemini-3.5-flash-lite"
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    def extract(self, section: str, text: str, baseline: dict[str, Any]) -> dict[str, Any]:
        prompt = (
            "Extract ONLY the requested CV section and return valid JSON. "
            "The input is anonymized; preserve placeholders such as [SCHOOL] and [ORGANIZATION]. "
            "Do not invent missing values. Keep schema v1.0 field names.\n"
            f"SECTION: {section}\nBASELINE: {json.dumps(baseline, ensure_ascii=False)}\nTEXT:\n{text}"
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
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))
        text_out = "\n".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"])
        if text_out.startswith("```"):
            text_out = text_out.split("\n", 1)[1].rsplit("```", 1)[0]
        value = json.loads(text_out)
        return value if isinstance(value, dict) else {section: baseline.get(section, [])}


def provider_from_environment() -> LLMProvider:
    if os.getenv("LLM_API_KEY"):
        return GeminiProvider(os.environ["LLM_API_KEY"], os.getenv("LLM_MODEL", "gemini-3.5-flash-lite"))
    return MockProvider()


def extract_by_sections(payload: dict[str, Any], sections: dict[str, str], provider: LLMProvider | None = None) -> dict[str, Any]:
    provider = provider or provider_from_environment()
    output = dict(payload)
    for section, text in sections.items():
        if not text.strip():
            continue
        patch = provider.extract(section, text, output)
        if section in patch:
            output[section] = patch[section]
    return output
