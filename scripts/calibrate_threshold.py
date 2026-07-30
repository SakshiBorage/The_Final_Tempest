"""
Phase F - dry-run threshold calibration.

Classifies each sample feedback item (real LLM call) and computes its top-3
theme_registry matches (real pgvector query) - but does NOT write anything:
no new themes registered, no occurrence_count increments, no theme_examples
rows. Purely for reviewing the score distribution before setting
MATCH_THRESHOLD for real.

Run from the project root: ./venv/bin/python scripts/calibrate_threshold.py
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from classifier import classify_or_raise  # noqa: E402
from db import SessionLocal  # noqa: E402
from embeddings import embed_text  # noqa: E402
from theme_matcher import find_top_matches  # noqa: E402

SAMPLE_CSV = Path(__file__).resolve().parent.parent / "sample_feedback.csv"


def run() -> None:
    with open(SAMPLE_CSV, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("feedback") or "").strip()]

    with SessionLocal() as session:
        for row in rows:
            feedback_text = row["feedback"].strip()
            ticket_id = row.get("id") or "?"

            result = classify_or_raise(ticket_id, feedback_text)
            embedding = embed_text(result.primary_theme)
            matches = find_top_matches(session, embedding, result.primary_category, limit=3)

            print(f"\nticket {ticket_id} [{result.primary_category}]")
            print(f"  raw_theme: {result.primary_theme!r}")
            for theme, score in matches:
                print(f"    -> {theme.canonical_name!r}: {score:.3f}")
        # No commit - read-only query, nothing was written anyway.


if __name__ == "__main__":
    run()
