"""Download public scoring model files while building the deployment image."""

from __future__ import annotations

import os

from .semantic import DEFAULT_MODEL_NAME


def main() -> None:
    from fastembed import TextEmbedding

    # lazy_load downloads weights without allocating an ONNX inference session.
    TextEmbedding(
        model_name=os.environ.get("SCORING_SEMANTIC_MODEL", DEFAULT_MODEL_NAME),
        cache_dir=os.environ["SCORING_MODEL_CACHE_DIR"],
        lazy_load=True,
        local_files_only=False,
    )
    print("Public semantic model cached for deployment")


if __name__ == "__main__":
    main()
