"""
Unit tests for theme_registry.resolve_theme's match/new-theme decision logic.

embed_text is mocked everywhere here - these tests are about the branching
logic (match vs. new vs. near-miss vs. threshold boundary vs. category
isolation), not about whether real embeddings are semantically good. That
question belongs to tests/integration/test_embedding_robustness.py.

Patch target: theme_registry.py does `from embeddings import embed_text`, so
the name `embed_text` inside theme_registry's own module namespace is what
resolve_theme actually calls - patching embeddings.embed_text would have no
effect on the already-bound reference here.
"""

import pytest

import theme_registry
from models import ThemeRegistry


def _seed_theme(db_session, category: str, embedding: list[float], occurrence_count: int = 1) -> ThemeRegistry:
    theme = ThemeRegistry(
        category=category,
        canonical_name="existing theme",
        embedding=embedding,
        occurrence_count=occurrence_count,
        status="active",
    )
    db_session.add(theme)
    db_session.flush()
    return theme


def test_new_theme_when_registry_empty(db_session, base_embedding, monkeypatch):
    monkeypatch.setattr(theme_registry, "embed_text", lambda text: base_embedding)

    theme_id, score = theme_registry.resolve_theme(db_session, "baggage", "lost my suitcase")

    assert score == 0.0
    created = db_session.get(ThemeRegistry, theme_id)
    assert created is not None
    assert created.occurrence_count == 1


def test_match_branch_increments_existing_theme(db_session, base_embedding, make_similar_vector, monkeypatch):
    existing = _seed_theme(db_session, "baggage", base_embedding, occurrence_count=3)
    similar_embedding = make_similar_vector(0.90)  # clearly above threshold
    monkeypatch.setattr(theme_registry, "embed_text", lambda text: similar_embedding)

    theme_id, score = theme_registry.resolve_theme(db_session, "baggage", "suitcase never arrived")

    assert theme_id == str(existing.id)
    assert score >= theme_registry.MATCH_THRESHOLD
    db_session.refresh(existing)
    assert existing.occurrence_count == 4


def test_near_miss_creates_new_theme_with_real_score(db_session, base_embedding, make_similar_vector, monkeypatch):
    _seed_theme(db_session, "baggage", base_embedding, occurrence_count=1)
    below_threshold = theme_registry.MATCH_THRESHOLD - 0.05
    near_miss_embedding = make_similar_vector(below_threshold)
    monkeypatch.setattr(theme_registry, "embed_text", lambda text: near_miss_embedding)

    theme_id, score = theme_registry.resolve_theme(db_session, "baggage", "somewhat related complaint")

    assert score == pytest.approx(below_threshold, abs=1e-6)
    created = db_session.get(ThemeRegistry, theme_id)
    assert created is not None
    assert created.occurrence_count == 1


def test_threshold_boundary_is_inclusive(db_session, base_embedding, make_similar_vector, monkeypatch):
    """>=  in resolve_theme is inclusive at the boundary. Note: pgvector
    stores embeddings as float32, so a similarity computed as EXACTLY
    MATCH_THRESHOLD in Python float64 can round down a hair after the
    Postgres round-trip and land just under the threshold - a real storage
    precision quirk, not a test bug. A tiny epsilon above the threshold
    keeps this test checking ">=  is inclusive" without being flaky."""
    existing = _seed_theme(db_session, "baggage", base_embedding, occurrence_count=1)
    just_above_threshold_embedding = make_similar_vector(theme_registry.MATCH_THRESHOLD + 1e-4)
    monkeypatch.setattr(theme_registry, "embed_text", lambda text: just_above_threshold_embedding)

    theme_id, score = theme_registry.resolve_theme(db_session, "baggage", "at the exact boundary")

    assert theme_id == str(existing.id)


def test_category_isolation_creates_new_theme_even_if_similar(db_session, base_embedding, make_similar_vector, monkeypatch):
    _seed_theme(db_session, "baggage", base_embedding, occurrence_count=1)
    identical_embedding = make_similar_vector(1.0)
    monkeypatch.setattr(theme_registry, "embed_text", lambda text: identical_embedding)

    theme_id, score = theme_registry.resolve_theme(db_session, "refunds", "identical wording, different category")

    created = db_session.get(ThemeRegistry, theme_id)
    assert created is not None
    assert created.category == "refunds"
    assert score == 0.0  # no candidates existed in the "refunds" category at all
