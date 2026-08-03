
"""
Activities - the only place allowed to do "real" work (network calls, heavy
computation) once these are run through Temporal. Each function here is a
thin wrapper around an EXISTING, unchanged function from the rest of the
backend - Temporal sits around this logic, it doesn't replace it.

Nothing in this file talks to Temporal's server yet - @activity.defn just
marks these as "registerable" for a Worker later (Checkpoint 4). Right now
they're still plain, directly-callable Python functions.
"""

from temporalio import activity

from analytics import compute_analytics
from classifier import classify_or_raise
from schemas import ClassificationResult
from summary import generate_executive_summary


@activity.defn
def classify_activity(ticket_id: str, feedback: str) -> ClassificationResult:
    # Calls the RAISING version deliberately: classify()'s own catch-and-
    # fallback would hide every failure from Temporal, making a future
    # RetryPolicy meaningless. Here, a real exception propagates so Temporal
    # can retry transient failures; the WORKFLOW builds the fallback shape
    # once retries are exhausted (see workflows.py, added in Checkpoint 4).
    return classify_or_raise(ticket_id, feedback)


@activity.defn
def compute_analytics_activity(results: list[ClassificationResult]) -> dict:
    return compute_analytics(results)


@activity.defn
def generate_summary_activity(
    total_rows: int, processed: int, skipped: int, analytics: dict
) -> str:
    return generate_executive_summary(
        total_rows=total_rows, processed=processed, skipped=skipped, analytics=analytics
    )
