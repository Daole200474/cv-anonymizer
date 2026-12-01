"""Local deterministic multilingual Bi-Encoder backend for semantic CV-JD matching.

This module never calls an external LLM API to score candidates. When ``fastembed``
is installed locally, it encodes normalized requirement/evidence phrases into L2-normalised
vectors using a frozen multilingual ONNX Bi-Encoder and computes exact cosine similarity.
When the optional semantic dependency is absent (for example in lightweight CI jobs) or
``SCORING_DISABLE_SEMANTIC=1`` is set, matching degrades gracefully to ``NullSemanticMatcher``.
"""

from __future__ import annotations

import os
from collections import OrderedDict
from pathlib import Path
from threading import RLock
from typing import Iterable, Protocol

import numpy as np

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

DEFAULT_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_SEMANTIC_THRESHOLD = 0.72
_MAX_VECTOR_CACHE = 32768
_CLAUSE_SPLIT_RE = None


def _positive_env_int(name: str, default: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _clean(text: str) -> str:
    return " ".join(str(text or "").casefold().strip().split())


def candidate_spans(text: str) -> list[str]:
    """Break multi-clause CV bullets into syntactic clauses so key skills are not diluted."""
    import re

    global _CLAUSE_SPLIT_RE
    if _CLAUSE_SPLIT_RE is None:
        _CLAUSE_SPLIT_RE = re.compile(
            r"\s*(?:,|;|/|\band\b|\bvà\b|\bto\b|\bfor\b|\bđể\b|\bnhằm\b)\s*",
            re.UNICODE,
        )
    normed = _clean(text)
    if not normed:
        return []
    words = normed.split()
    if len(words) > 60:
        words = words[:60]
        normed = " ".join(words)
    if len(words) <= 5:
        return [normed]
    spans = [normed]
    seen = {normed}
    for part in _CLAUSE_SPLIT_RE.split(normed):
        part = _clean(part)
        if 3 <= len(part.split()) <= 25 and part not in seen:
            spans.append(part)
            seen.add(part)
            if len(spans) >= 5:
                break
    return spans


class SemanticMatcher(Protocol):
    """Protocol for deterministic phrase-pair similarity providers."""

    @property
    def available(self) -> bool: ...

    @property
    def backend_name(self) -> str: ...

    def warm(self, texts: Iterable[str]) -> None: ...

    def similarity(self, left: str, right: str) -> float | None: ...


class NullSemanticMatcher:
    """No-op fallback used when optional semantic dependencies are disabled or absent."""

    available = False
    backend_name = "disabled"

    def warm(self, texts: Iterable[str]) -> None:
        return None

    def similarity(self, left: str, right: str) -> float | None:
        return None


class MappingSemanticMatcher:
    """Deterministic test double driven by explicit phrase-pair similarity scores."""

    available = True
    backend_name = "mapping-mock"

    def __init__(self, pairs: dict[tuple[str, str], float]) -> None:
        self._pairs: dict[tuple[str, str], float] = {}
        for (left, right), score in pairs.items():
            norm_left, norm_right = _clean(left), _clean(right)
            self._pairs[(norm_left, norm_right)] = float(score)
            self._pairs[(norm_right, norm_left)] = float(score)

    def warm(self, texts: Iterable[str]) -> None:
        return None

    def similarity(self, left: str, right: str) -> float | None:
        norm_left, norm_right = _clean(left), _clean(right)
        if not norm_left or not norm_right:
            return None
        if norm_left == norm_right:
            return 1.0
        return self._pairs.get((norm_left, norm_right), 0.0)


class FastEmbedSemanticMatcher:
    """Frozen ONNX multilingual Bi-Encoder with bounded in-memory vector caching."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL_NAME,
        cache_dir: str | Path | None = None,
    ) -> None:
        self.model_name = model_name
        env_cache = os.environ.get("SCORING_MODEL_CACHE_DIR")
        resolved_cache = Path(cache_dir or env_cache or (Path.home() / ".cache" / "cv-anonymizer" / "fastembed"))
        self._cache_dir = str(resolved_cache)
        self._batch_size = _positive_env_int("SCORING_SEMANTIC_BATCH_SIZE", 128)
        self._cache_size = _positive_env_int("SCORING_VECTOR_CACHE_SIZE", _MAX_VECTOR_CACHE)
        self._threads = _positive_env_int("SCORING_SEMANTIC_THREADS", 1)
        self._local_files_only = os.environ.get("SCORING_MODEL_LOCAL_ONLY", "").lower() in {"1", "true", "yes"}
        # One ONNX session and one inference batch at a time per process.
        self._lock = RLock()
        self._model = None
        self._load_failed = False
        self._vectors: OrderedDict[str, np.ndarray] = OrderedDict()

    @property
    def available(self) -> bool:
        return self._ensure_model() is not None

    @property
    def backend_name(self) -> str:
        return f"fastembed:{self.model_name}" if not self._load_failed else "unavailable"

    def _ensure_model(self):
        with self._lock:
            return self._load_model()

    def _load_model(self):
        if self._load_failed:
            return None
        if self._model is not None:
            return self._model
        try:
            from fastembed import TextEmbedding

            Path(self._cache_dir).mkdir(parents=True, exist_ok=True)
            self._model = TextEmbedding(
                model_name=self.model_name,
                cache_dir=self._cache_dir,
                threads=self._threads,
                providers=["CPUExecutionProvider"],
                local_files_only=self._local_files_only,
                enable_cpu_mem_arena=False,
            )
        except Exception:  # noqa: BLE001 - graceful degradation when offline without cached weights
            self._load_failed = True
            self._model = None
        return self._model

    def _store_vector(self, key: str, raw_vec: np.ndarray) -> np.ndarray:
        vec = np.asarray(raw_vec, dtype=np.float32)
        norm = float(np.linalg.norm(vec))
        unit = vec / norm if norm > 0.0 else vec
        self._vectors[key] = unit
        self._vectors.move_to_end(key)
        while len(self._vectors) > self._cache_size:
            self._vectors.popitem(last=False)
        return unit

    def warm(self, texts: Iterable[str]) -> None:
        """Batch-encode uncached phrases once per CV/JD scoring call."""
        with self._lock:
            self._warm(texts)

    def _warm(self, texts: Iterable[str]) -> None:
        cleaned = []
        seen: set[str] = set()
        for item in texts:
            normed = _clean(item)
            if normed and normed not in self._vectors and normed not in seen:
                cleaned.append(normed)
                seen.add(normed)
        if not cleaned:
            return
        model = self._ensure_model()
        if model is None:
            return
        for text, raw_vec in zip(cleaned, model.embed(cleaned, batch_size=self._batch_size)):
            self._store_vector(text, raw_vec)

    def _get_vector(self, text: str) -> np.ndarray | None:
        normed = _clean(text)
        if not normed:
            return None
        cached = self._vectors.get(normed)
        if cached is not None:
            self._vectors.move_to_end(normed)
            return cached
        self.warm([normed])
        return self._vectors.get(normed)

    def similarity(self, left: str, right: str) -> float | None:
        with self._lock:
            vec_left = self._get_vector(left)
            vec_right = self._get_vector(right)
            if vec_left is None or vec_right is None:
                return None
            return float(np.clip(np.dot(vec_left, vec_right), -1.0, 1.0))


_DEFAULT_MATCHER: SemanticMatcher | None = None
_DEFAULT_MATCHER_LOCK = RLock()


def get_default_semantic_matcher() -> SemanticMatcher:
    """Return process-wide singleton semantic matcher, respecting env flags."""
    with _DEFAULT_MATCHER_LOCK:
        return _get_default_semantic_matcher()


def _get_default_semantic_matcher() -> SemanticMatcher:
    global _DEFAULT_MATCHER
    if os.environ.get("SCORING_DISABLE_SEMANTIC", "").strip().lower() in {"1", "true", "yes"}:
        return NullSemanticMatcher()
    if _DEFAULT_MATCHER is not None:
        return _DEFAULT_MATCHER
    try:
        import fastembed  # noqa: F401
    except ImportError:
        _DEFAULT_MATCHER = NullSemanticMatcher()
        return _DEFAULT_MATCHER
    model_name = os.environ.get("SCORING_SEMANTIC_MODEL", DEFAULT_MODEL_NAME).strip() or DEFAULT_MODEL_NAME
    _DEFAULT_MATCHER = FastEmbedSemanticMatcher(model_name=model_name)
    return _DEFAULT_MATCHER


def require_semantic_matcher() -> SemanticMatcher:
    """Check real inference at startup without any CV/JD or outbound API call."""
    matcher = get_default_semantic_matcher()
    similarity = matcher.similarity("semantic readiness check", "semantic readiness check") if matcher.available else None
    if similarity is None or not np.isfinite(similarity):
        raise RuntimeError("SEMANTIC_MODEL_UNAVAILABLE: check fastembed, model cache and semantic configuration")
    return matcher
