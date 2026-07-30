"""Environment/config loading - the one place other modules read env vars from."""

import os

from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")

# App's own Postgres (feedback + theme registry data) - separate from
# Temporal's internal Postgres, see docker-compose.yml.
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://app:app@localhost:5433/feedback_app"
)

# Cosine similarity above which a raw_theme is considered a match to an
# existing theme_registry entry, rather than registered as new.
#
# Calibrated (Phase F) against scripts/calibrate_threshold.py's dry run over
# sample_feedback.csv: confirmed-different-issue cases topped out at 0.637,
# confirmed-same-issue cases started at 0.710 - 0.70 sits in that gap.
# Known limitation: at least one true-match case scored far below this gap
# (0.454, an embedding-quality miss, not a threshold problem) - re-review if
# a larger/real dataset later shows this threshold needs adjustment.
MATCH_THRESHOLD = float(os.environ.get("MATCH_THRESHOLD", "0.70"))
