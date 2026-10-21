"""One-time model provisioning. Never call this from CV processing code."""
from __future__ import annotations

import hashlib
from pathlib import Path

from huggingface_hub import snapshot_download

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "vi": (
        "undertheseanlp/vietnamese-ner-v1.4.0a2",
        "a51e05fc09e1b1f0800dbad8ae84e86ad311debd",
        ["config.json", "pytorch_model.bin", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt"],
    ),
    "en": (
        "dslim/bert-base-NER",
        "d1a3e8f13f8c3566299d95fcfc9a8d2382a9affc",
        ["config.json", "model.safetensors", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt", "added_tokens.json"],
    ),
}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    for language, (repo_id, revision, allow_patterns) in MODELS.items():
        destination = PROJECT_ROOT / "models" / "ner" / language
        snapshot_download(repo_id=repo_id, revision=revision, local_dir=destination, allow_patterns=allow_patterns)
        # Manifest provides repeatable local inventory for security review; it contains no CV data.
        hashes = {
            str(path.relative_to(destination)).replace("\\", "/"): file_sha256(path)
            for path in destination.rglob("*")
            if path.is_file() and ".cache" not in path.parts and path.name != "SHA256SUMS.txt"
        }
        (destination / "SHA256SUMS.txt").write_text(
            "\n".join(f"{digest}  {name}" for name, digest in sorted(hashes.items())) + "\n",
            encoding="utf-8",
        )
        print(f"installed_model={language}")


if __name__ == "__main__":
    main()
