"""
Phase C - one-time registry seeding.

For every theme currently hardcoded in taxonomy.py, generate its embedding
and insert it into theme_registry with occurrence_count = 0. Safe to re-run:
skips any (category, canonical_name) pair that's already seeded.

Run from the project root: ./venv/bin/python scripts/seed_themes.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from db import SessionLocal  # noqa: E402
from embeddings import embed_text  # noqa: E402
from models import ThemeRegistry  # noqa: E402
from taxonomy import THEMES_BY_CATEGORY  # noqa: E402


def seed() -> None:
    with SessionLocal() as session:
        existing = {
            (row.category, row.canonical_name)
            for row in session.query(ThemeRegistry.category, ThemeRegistry.canonical_name)
        }

        inserted = 0
        skipped = 0
        for category, themes in THEMES_BY_CATEGORY.items():
            for theme_name in themes:
                if (category, theme_name) in existing:
                    skipped += 1
                    continue

                embedding = embed_text(theme_name)
                session.add(
                    ThemeRegistry(
                        category=category,
                        canonical_name=theme_name,
                        embedding=embedding,
                        occurrence_count=0,
                        status="active",
                    )
                )
                inserted += 1
                print(f"seeded: [{category}] {theme_name}")

        session.commit()
        print(f"\nDone. Inserted {inserted}, skipped {skipped} (already present).")


if __name__ == "__main__":
    seed()
