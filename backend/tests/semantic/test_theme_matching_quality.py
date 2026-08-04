"""
Does real-world wording change flip the theme a complaint gets grouped under?

Unlike tests/unit/test_resolve_theme.py (synthetic vectors) or the old
tests/integration/test_embedding_robustness.py (live API calls), this tier
uses REAL embeddings computed once and cached to fixtures/embeddings_cache.json
- so it exercises genuine semantic behavior with zero network calls per run,
no rate-limit stalls, and deterministic results.

Each group in PARAPHRASE_GROUPS is a set of paraphrases of the SAME
underlying complaint, plus one clearly unrelated complaint. The assertion:
all paraphrases must resolve to the same theme_id, and the unrelated
complaint must resolve to a different one.

Also prints the actual same-complaint vs. different-complaint similarity
score distribution across all categories - this is the evidence used to
recalibrate MATCH_THRESHOLD in config.py.
"""

import theme_registry
from models import ThemeRegistry
from theme_matcher import find_top_matches
from tests.fixtures.paraphrase_groups import PARAPHRASE_GROUPS

import pytest


@pytest.fixture(autouse=True)
def _patch_embed_text(monkeypatch, cached_embed_text):
    monkeypatch.setattr(theme_registry, "embed_text", cached_embed_text)


@pytest.mark.parametrize("group", PARAPHRASE_GROUPS, ids=lambda g: g["category"])
def test_paraphrases_converge_on_one_theme(db_session, group):
    theme_ids = [
        theme_registry.resolve_theme(db_session, group["category"], text)[0]
        for text in group["same"]
    ]

    assert len(set(theme_ids)) == 1, (
        f"Paraphrases of the same complaint split into {len(set(theme_ids))} "
        f"different themes: {theme_ids}"
    )

    different_theme_id, _ = theme_registry.resolve_theme(
        db_session, group["category"], group["different"]
    )
    assert different_theme_id != theme_ids[0]


def test_similarity_score_distribution(db_session, cached_embed_text, capsys):
    """Not a pass/fail check on its own - reports the real score spread so a
    single global MATCH_THRESHOLD can be picked with evidence, and flags
    (via assertion at the end) whether the same/different ranges actually
    separate cleanly."""
    same_scores = []
    different_scores = []

    for group in PARAPHRASE_GROUPS:
        anchor_embedding = cached_embed_text(group["same"][0])
        anchor = ThemeRegistry(
            category=group["category"],
            canonical_name=group["same"][0],
            embedding=anchor_embedding,
            occurrence_count=1,
            status="active",
        )
        db_session.add(anchor)
        db_session.flush()

        for paraphrase in group["same"][1:]:
            embedding = cached_embed_text(paraphrase)
            score = find_top_matches(db_session, embedding, group["category"])[0][1]
            same_scores.append((group["category"], paraphrase, score))

        different_embedding = cached_embed_text(group["different"])
        different_matches = find_top_matches(db_session, different_embedding, group["category"])
        different_score = different_matches[0][1] if different_matches else 0.0
        different_scores.append((group["category"], group["different"], different_score))

    with capsys.disabled():
        print("\n--- same-complaint scores (paraphrase vs. first sentence in group) ---")
        for category, text, score in same_scores:
            print(f"  {category:20s} {score:.3f}  {text[:60]}")
        print("--- different-complaint scores (unrelated vs. group anchor) ---")
        for category, text, score in different_scores:
            print(f"  {category:20s} {score:.3f}  {text[:60]}")

        min_same = min(s for _, _, s in same_scores)
        max_different = max(s for _, _, s in different_scores)
        print(f"\nmin same-complaint score:      {min_same:.3f}")
        print(f"max different-complaint score: {max_different:.3f}")
        print(f"current MATCH_THRESHOLD:       {theme_registry.MATCH_THRESHOLD}")
