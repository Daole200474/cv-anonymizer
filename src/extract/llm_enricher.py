"""Optional Gemini enrichment for the deterministic extraction result."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any


def _json_from_text(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("LLM response must be a JSON object")
    return value


def enrich_payload(payload: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Ask Gemini to improve fields while preserving the existing JSON contract."""
    api_key = os.getenv("LLM_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set")
    model = os.getenv("LLM_MODEL", "gemini-3.6-flash")
    fallback_models = [
        item.strip()
        for item in os.getenv("LLM_FALLBACK_MODELS", "gemini-3.7-flash,gemini-3.8-flash").split(",")
        if item.strip() and item.strip() != model
    ]
    prompt = (
        "Extract structured information from this anonymized CV. Return ONLY valid JSON. "
        "Preserve the exact top-level keys and field types of the baseline JSON. "
        "Do not invent values; use null, empty arrays, or 'Not specified' when absent. "
        "Keep placeholders such as [SCHOOL], [NAME], and [ORGANIZATION].\n\n"
        f"BASELINE JSON:\n{json.dumps(payload, ensure_ascii=False)}\n\n"
        f"CV TEXT:\n{source_text}"
    )
    body = json.dumps({
        "systemInstruction": {
            "parts": [{"text": "You are a careful CV information extraction engine."}]
        },
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
        },
    }).encode("utf-8")
    base_url = os.getenv(
        "LLM_GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
    ).rstrip("/")
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "300"))
    last_error: Exception | None = None
    response_data: dict[str, Any] | None = None
    for candidate_model in [model, *fallback_models]:
        request = urllib.request.Request(
            f"{base_url}/models/{candidate_model}:generateContent?key={api_key}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    response_data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                details = exc.read().decode("utf-8", errors="replace")[:1000]
                last_error = RuntimeError(f"Gemini HTTP {exc.code}: {details}")
                if exc.code not in {429, 500, 503}:
                    raise last_error from exc
                if attempt < 2:
                    time.sleep(2 ** attempt)
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = RuntimeError(
                    f"Gemini request timed out/failed after {timeout:g}s: {exc}"
                )
                if attempt < 2:
                    time.sleep(2 ** attempt)
        if response_data is not None:
            break
    if response_data is None:
        raise last_error or RuntimeError("Gemini request failed")
    parts = response_data["candidates"][0]["content"]["parts"]
    content = "\n".join(str(part.get("text", "")) for part in parts)
    enriched = _json_from_text(content)
    if enriched.get("document_id") != payload.get("document_id"):
        enriched["document_id"] = payload.get("document_id")
    enriched["extracted_at"] = payload.get("extracted_at")
    return enriched
