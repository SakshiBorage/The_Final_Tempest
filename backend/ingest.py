"""
Real-time, single-item ingestion: classify + resolve theme + persist, all in
one synchronous call. This is what POST /classify uses - a single submission
doesn't need Temporal's batch-retry machinery the way a CSV of hundreds of
rows does, so this stays a plain function call, same as classify() already
was before this feature existed.
"""

from classifier import classify
from db import SessionLocal
from models import Feedback, ThemeExample
from schemas import ClassificationResult
from theme_registry import resolve_theme


def classify_and_persist(ticket_id: str, feedback_text: str) -> ClassificationResult:
    result = classify(ticket_id, feedback_text)

    with SessionLocal() as session:
        theme_id, similarity_score = resolve_theme(
            session, result.primary_category, result.primary_theme
        )

        row = Feedback(
            csv_batch_id=None,  # single-item submission, not part of a CSV batch
            ticket_id=result.ticket_id,
            original_text=feedback_text,
            category=result.primary_category,
            theme=result.primary_theme,
            theme_id=theme_id,
            sentiment=result.sentiment.value,
            sentiment_score=result.sentiment_score,
            urgency=result.urgency.value,
            actionable=result.actionable,
        )
        session.add(row)
        session.flush()

        session.add(
            ThemeExample(
                theme_id=theme_id,
                feedback_id=row.id,
                raw_phrase=result.primary_theme,
                similarity_score=similarity_score,
            )
        )
        session.commit()

    return result
