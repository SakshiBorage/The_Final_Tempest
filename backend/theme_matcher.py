"""
Raw pgvector similarity query - given an embedding + category, find the
closest existing theme_registry entries.

pgvector's `<=>` operator (exposed here via .cosine_distance()) returns
COSINE DISTANCE, not similarity: 0 = identical, larger = less similar.
We convert to similarity (1 - distance) at the boundary so everything above
this module speaks in similarity scores (0..1, higher = more alike) -
matching how the reference plan and MATCH_THRESHOLD are phrased.
"""

from sqlalchemy.orm import Session

from models import ThemeRegistry


def find_top_matches(
    session: Session, embedding: list[float], category: str | None = None, limit: int = 3
) -> list[tuple[ThemeRegistry, float]]:
    distance = ThemeRegistry.embedding.cosine_distance(embedding)

    filters = [ThemeRegistry.status == "active"]
    if category is not None:
        filters.append(ThemeRegistry.category == category)

    rows = (
        session.query(ThemeRegistry, distance.label("distance"))
        .filter(*filters)
        .order_by(distance)
        .limit(limit)
        .all()
    )

    return [(theme, 1 - dist) for theme, dist in rows]
