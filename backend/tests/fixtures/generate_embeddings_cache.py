"""
One-time (or as-needed) script that computes real OpenAI embeddings for every
sentence in paraphrase_groups.py and caches them to embeddings_cache.json.

This is the ONLY place in the test suite that calls the real embedding API.
Run it manually whenever PARAPHRASE_GROUPS changes or the embedding model
changes - never as part of a normal pytest run.

Usage (from backend/):
    python3 -m tests.fixtures.generate_embeddings_cache
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # backend/ on sys.path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[3] / ".env")

from embeddings import embed_text  # noqa: E402
from tests.fixtures.paraphrase_groups import PARAPHRASE_GROUPS  # noqa: E402

CACHE_PATH = Path(__file__).parent / "embeddings_cache.json"


def all_sentences() -> set[str]:
    sentences = set()
    for group in PARAPHRASE_GROUPS:
        sentences.update(group["same"])
        sentences.add(group["different"])
    return sentences


def main() -> None:
    sentences = sorted(all_sentences())
    cache = {}
    for i, text in enumerate(sentences, start=1):
        print(f"[{i}/{len(sentences)}] embedding: {text[:60]}...")
        cache[text] = embed_text(text)

    CACHE_PATH.write_text(json.dumps(cache))
    print(f"Wrote {len(cache)} embeddings to {CACHE_PATH}")


if __name__ == "__main__":
    main()
