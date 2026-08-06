"""
Create-new-theme / match-existing-theme decision logic, on top of
theme_matcher.py's raw similarity query.
"""

from sqlalchemy.orm import Session

from config import MATCH_THRESHOLD
from embeddings import embed_text
from models import ThemeRegistry
from theme_matcher import find_top_matches


def resolve_theme(session: Session, category: str, raw_theme: str) -> tuple[str, float]:
    """Returns (theme_id, similarity_score). Commits the registry change
    (increment or new row) but NOT the caller's own transaction - session
    is passed in so this can participate in a larger unit of work."""

    embedding = embed_text(raw_theme)
    matches = find_top_matches(session, embedding, category)

    if matches and matches[0][1] >= MATCH_THRESHOLD:
        theme, score = matches[0]
        theme.occurrence_count += 1
        session.flush()
        return str(theme.id), score

    # No good match - register as new. Store the best near-miss score (if
    # any candidates existed at all) so theme_examples still shows what it
    # was closest to but didn't clear the bar.
    best_near_miss = matches[0][1] if matches else 0.0

    new_theme = ThemeRegistry(
        category=category,
        canonical_name=raw_theme,
        embedding=embedding,
        occurrence_count=1,
        status="active",
    )
    session.add(new_theme)
    session.flush()  # populates new_theme.id without committing
    return str(new_theme.id), best_near_miss
