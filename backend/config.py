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
# Recalibrated against tests/semantic/test_theme_matching_quality.py's real
# (cached, non-live) embedding scores across 5 categories, 3 paraphrases each:
# same-complaint scores ranged 0.537-0.767, different-complaint scores ranged
# 0.225-0.389 - a clean gap between them. 0.45 sits comfortably in that gap.
# The original 0.70 (from scripts/calibrate_threshold.py's one-off dry run)
# sat inside the same-complaint range itself, so 4 of 5 categories failed to
# converge paraphrases of the same complaint into one theme - re-run that
# test file after adding new paraphrase examples if this ever needs revisiting.
MATCH_THRESHOLD = float(os.environ.get("MATCH_THRESHOLD", "0.45"))

# CSV batch classification (ClassifyBatchWorkflow): how many feedback items go
# into ONE LLM prompt/response (batching, cuts API call count), and how many
# of those batch calls run concurrently (parallelism, cuts wall-clock time).
# Small batch size deliberately chosen to bound the "lost in the middle"
# quality risk of asking an LLM to classify several items in one response.
BATCH_SIZE = int(os.environ.get("CLASSIFICATION_BATCH_SIZE", "5"))
BATCH_CONCURRENCY = int(os.environ.get("CLASSIFICATION_BATCH_CONCURRENCY", "3"))
