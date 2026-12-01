import asyncio

import pytest

from src.scoring import semantic
from src.ui import app as ui


def test_aws_startup_fails_before_accepting_requests_when_model_unavailable(monkeypatch):
    monkeypatch.setenv("SCORING_REQUIRE_SEMANTIC", "1")

    def unavailable():
        raise RuntimeError("SEMANTIC_MODEL_UNAVAILABLE")

    monkeypatch.setattr(semantic, "require_semantic_matcher", unavailable)

    async def start():
        async with ui.lifespan(ui.app):
            pytest.fail("Application must not start with missing required semantic model")

    with pytest.raises(RuntimeError, match="SEMANTIC_MODEL_UNAVAILABLE"):
        asyncio.run(start())
