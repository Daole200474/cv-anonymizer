from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest

from src.scoring import semantic


@pytest.fixture(autouse=True)
def reset_matcher(monkeypatch):
    monkeypatch.setattr(semantic, "_DEFAULT_MATCHER", None)
    for name in (
        "SCORING_DISABLE_SEMANTIC", "SCORING_MODEL_LOCAL_ONLY", "SCORING_SEMANTIC_THREADS",
        "SCORING_SEMANTIC_BATCH_SIZE", "SCORING_VECTOR_CACHE_SIZE",
    ):
        monkeypatch.delenv(name, raising=False)


def test_container_limits_cache_and_reuses_one_model_for_concurrent_calls(monkeypatch, tmp_path):
    loads, batches = [], []

    class FakeEmbedding:
        def __init__(self, **kwargs):
            loads.append(kwargs)

        def embed(self, texts, batch_size):
            batches.append(batch_size)
            return [np.array([3.0, 4.0]) for _ in texts]

    monkeypatch.setitem(sys.modules, "fastembed", SimpleNamespace(TextEmbedding=FakeEmbedding))
    monkeypatch.setenv("SCORING_MODEL_LOCAL_ONLY", "1")
    monkeypatch.setenv("SCORING_SEMANTIC_BATCH_SIZE", "8")
    monkeypatch.setenv("SCORING_VECTOR_CACHE_SIZE", "2")
    matcher = semantic.FastEmbedSemanticMatcher(cache_dir=tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        scores = list(pool.map(lambda _: matcher.similarity("kiểm thử", "software testing"), range(8)))
    assert scores == pytest.approx([1.0] * 8)
    assert len(loads) == 1
    assert loads[0]["local_files_only"] is True
    assert loads[0]["threads"] == 1
    assert loads[0]["providers"] == ["CPUExecutionProvider"]
    assert set(batches) == {8}
    matcher.warm(["third", "fourth", "fifth"])
    assert len(matcher._vectors) == 2
    assert list(matcher._vectors) == ["fourth", "fifth"]


@pytest.mark.parametrize("failure", ["missing_dependency", "load_failure", "disabled"])
def test_required_semantic_rejects_unavailable_backend(monkeypatch, failure):
    def broken_model(**kwargs):
        raise OSError("missing cached model")

    if failure == "missing_dependency":
        monkeypatch.setitem(sys.modules, "fastembed", None)
    else:
        monkeypatch.setitem(sys.modules, "fastembed", SimpleNamespace(TextEmbedding=broken_model))
    if failure == "disabled":
        monkeypatch.setenv("SCORING_DISABLE_SEMANTIC", "1")
    with pytest.raises(RuntimeError, match="SEMANTIC_MODEL_UNAVAILABLE"):
        semantic.require_semantic_matcher()
    # Optional/local mode retains the existing fallback behavior.
    assert semantic.get_default_semantic_matcher().similarity("a", "b") is None


def test_required_semantic_checks_inference_not_only_import(monkeypatch):
    matcher = SimpleNamespace(available=True, similarity=lambda *_: None)
    monkeypatch.setattr(semantic, "get_default_semantic_matcher", lambda: matcher)
    with pytest.raises(RuntimeError, match="SEMANTIC_MODEL_UNAVAILABLE"):
        semantic.require_semantic_matcher()


def test_model_preparation_downloads_without_loading_inference_session(monkeypatch, tmp_path):
    from src.scoring import prepare_model

    calls = []
    monkeypatch.setitem(sys.modules, "fastembed", SimpleNamespace(TextEmbedding=lambda **kw: calls.append(kw)))
    monkeypatch.setenv("SCORING_MODEL_CACHE_DIR", str(tmp_path))
    prepare_model.main()
    assert calls[0]["lazy_load"] is True
    assert calls[0]["local_files_only"] is False
