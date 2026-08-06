"""
Full clean-slate reset, used after test/dev runs to get back to a
reproducible starting point: Phase C's 57 seeded themes at occurrence_count
0, nothing in feedback/theme_examples/weekly_report.

Run from the project root: ./venv/bin/python scripts/reset_demo_data.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from db import SessionLocal  # noqa: E402
from models import Feedback, ThemeExample, ThemeRegistry, WeeklyReport  # noqa: E402
from taxonomy import THEMES_BY_CATEGORY  # noqa: E402


def reset() -> None:
    seeded_pairs = {
        (category, theme_name)
        for category, themes in THEMES_BY_CATEGORY.items()
        for theme_name in themes
    }

    with SessionLocal() as session:
        deleted_examples = session.query(ThemeExample).delete()
        deleted_feedback = session.query(Feedback).delete()
        # A stored WeeklyReport snapshot is frozen numbers computed BEFORE
        # this reset - leaving it behind would make the dashboard's KPIs/
        # charts (read from this stale snapshot) mismatch the live-requeried
        # Feedback Explorer table (which reflects the now-empty/reset data),
        # looking like the UI is broken even though the reset itself worked.
        deleted_reports = session.query(WeeklyReport).delete()

        all_themes = session.query(ThemeRegistry).all()
        removed_test_themes = 0
        reset_count = 0
        for theme in all_themes:
            if (theme.category, theme.canonical_name) not in seeded_pairs:
                session.delete(theme)
                removed_test_themes += 1
            else:
                theme.occurrence_count = 0
                reset_count += 1

        session.commit()

        print(f"Deleted {deleted_examples} theme_examples rows.")
        print(f"Deleted {deleted_feedback} feedback rows.")
        print(f"Deleted {deleted_reports} weekly_report row(s).")
        print(f"Removed {removed_test_themes} test-only theme(s) from theme_registry.")
        print(f"Reset occurrence_count to 0 for {reset_count} seeded theme(s).")
        print(
            "Note: no report exists now until you click 'Generate Now' or the "
            "daily Schedule fires - the dashboard will show the empty state "
            "until then, by design."
        )


if __name__ == "__main__":
    reset()
