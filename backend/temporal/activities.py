
"""
Activities - the only place allowed to do "real" work (network calls, heavy
computation) once these are run through Temporal. Each function here is a
thin wrapper around an EXISTING, unchanged function from the rest of the
backend - Temporal sits around this logic, it doesn't replace it.

Nothing in this file talks to Temporal's server yet - @activity.defn just
marks these as "registerable" for a Worker later (Checkpoint 4). Right now
they're still plain, directly-callable Python functions.
"""

from datetime import datetime

from temporalio import activity

from analytics import compute_analytics
from classifier import classify_or_raise
from db import SessionLocal
from models import Feedback, ThemeExample
from reports import get_feedback_in_window, save_report
from schemas import ClassificationResult
from summary import generate_executive_summary
from theme_registry import resolve_theme


@activity.defn
def classify_activity(ticket_id: str, feedback: str) -> ClassificationResult:
    # Calls the RAISING version deliberately: classify()'s own catch-and-
    # fallback would hide every failure from Temporal, making a future
    # RetryPolicy meaningless. Here, a real exception propagates so Temporal
    # can retry transient failures; the WORKFLOW builds the fallback shape
    # once retries are exhausted (see workflows.py, added in Checkpoint 4).
    return classify_or_raise(ticket_id, feedback)


@activity.defn
def match_theme_activity(category: str, raw_theme: str) -> dict:
    with SessionLocal() as session:
        theme_id, similarity_score = resolve_theme(session, category, raw_theme)
        session.commit()
    return {"theme_id": theme_id, "similarity_score": similarity_score}


@activity.defn
def persist_feedback_activity(
    csv_batch_id: str,
    original_text: str,
    result: ClassificationResult,
    theme_id: str,
    similarity_score: float,
) -> None:
    # DB writes are real I/O, same principle as the OpenAI call above -
    # belongs in an Activity, not in workflow code. Both rows written in one
    # transaction: the ThemeExample audit row needs feedback.id, which only
    # exists after the Feedback insert is flushed.
    with SessionLocal() as session:
        row = Feedback(
            csv_batch_id=csv_batch_id,
            ticket_id=result.ticket_id,
            original_text=original_text,
            category=result.primary_category,
            theme=result.primary_theme,
            theme_id=theme_id,
            sentiment=result.sentiment.value,
            sentiment_score=result.sentiment_score,
            urgency=result.urgency.value,
            actionable=result.actionable,
        )
        session.add(row)
        session.flush()  # populates row.id without committing

        session.add(
            ThemeExample(
                theme_id=theme_id,
                feedback_id=row.id,
                raw_phrase=result.primary_theme,
                similarity_score=similarity_score,
            )
        )
        session.commit()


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


@activity.defn
def get_feedback_in_window_activity(window_end: datetime) -> list[ClassificationResult]:
    # `window_end` comes from the WORKFLOW's deterministic clock (workflow.now()),
    # not this activity's own wall-clock time - keeps the workflow replayable.
    with SessionLocal() as session:
        return get_feedback_in_window(session, window_end)


@activity.defn
def persist_report_activity(
    window_start: datetime, window_end: datetime, analytics: dict, executive_summary: str
) -> dict:
    with SessionLocal() as session:
        report = save_report(session, window_start, window_end, analytics, executive_summary)
        return {
            "id": str(report.id),
            "window_start": report.window_start,
            "window_end": report.window_end,
            "generated_at": report.generated_at,
        }
