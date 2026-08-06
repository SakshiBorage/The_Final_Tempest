"""
Shared pytest fixtures for the theme-discovery test suite.

Env vars must be set BEFORE any project module (config.py, db.py, models.py)
is imported for the first time, since config.py reads OPENAI_API_KEY and
DATABASE_URL at import time. conftest.py is always imported by pytest before
it collects any test module, so this is the right place to do it.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load the real .env first (non-destructively - load_dotenv never overrides
# an already-set env var), so a real OPENAI_API_KEY is available for the
# integration tier if one exists on the machine.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# Only fall back to a dummy key if there truly isn't one - this keeps unit
# tests importable on a machine with no .env at all, without silently
# breaking the integration tier when a real key IS present.
os.environ.setdefault("OPENAI_API_KEY", "sk-test-dummy-key")

# Point every test at a separate database, never the real feedback_app one.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://app:app@localhost:5433/feedback_app_test"
)

import json  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from db import Base, engine  # noqa: E402
from models import EMBEDDING_DIM  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    """Create all tables once against the test database."""
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def db_session():
    """One test = one transaction, always rolled back - tests never leak
    rows into each other or need manual cleanup."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def unit_vector(dim: int, index: int) -> list[float]:
    v = [0.0] * dim
    v[index] = 1.0
    return v


def vector_with_similarity(similarity: float, dim: int = EMBEDDING_DIM) -> list[float]:
    """Returns a unit vector whose cosine similarity to unit_vector(dim, 0)
    is exactly `similarity`. Lets tests construct fake embeddings with a
    known, exact similarity to a known "existing theme" embedding, without
    calling the real OpenAI API."""
    base = unit_vector(dim, 0)
    orthogonal = unit_vector(dim, 1)
    remainder = (1 - similarity**2) ** 0.5
    return [similarity * b + remainder * o for b, o in zip(base, orthogonal)]


@pytest.fixture
def base_embedding() -> list[float]:
    """The reference embedding other fixtures/tests build known similarities
    against - use with the make_similar_vector fixture."""
    return unit_vector(EMBEDDING_DIM, 0)


@pytest.fixture
def make_similar_vector():
    """Returns vector_with_similarity itself, so tests can do
    make_similar_vector(0.90) to get a fake embedding with an exact known
    cosine similarity to base_embedding - without needing a cross-directory
    `from conftest import ...` (fragile without tests/ being a package)."""
    return vector_with_similarity


@pytest.fixture(scope="session")
def cached_embed_text():
    """Returns a lookup function over real embeddings computed once via the
    real OpenAI API and cached to fixtures/embeddings_cache.json by
    tests/fixtures/generate_embeddings_cache.py. Lets tests exercise genuine
    semantic behavior with zero network calls at test-run time."""
    cache_path = Path(__file__).parent / "fixtures" / "embeddings_cache.json"
    cache = json.loads(cache_path.read_text())

    def lookup(text: str) -> list[float]:
        if text not in cache:
            raise KeyError(
                f"{text!r} not in embeddings_cache.json - regenerate it via "
                "`python3 -m tests.fixtures.generate_embeddings_cache` from backend/"
            )
        return cache[text]

    return lookup
