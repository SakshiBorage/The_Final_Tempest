"""
Query logic for report generation and the dashboard read path. Both
GenerateReportWorkflow (writes) and GET /analytics/latest (reads) go through
here rather than hand-writing SQLAlchemy queries in two places.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Feedback, WeeklyReport
from schemas import ClassificationResult

REPORT_WINDOW_DAYS = 7


def row_to_result(row: Feedback) -> ClassificationResult:
    return ClassificationResult(
        ticket_id=row.ticket_id,
        primary_category=row.category,
        primary_theme=row.theme,
        sentiment=row.sentiment,
        sentiment_score=row.sentiment_score,
        urgency=row.urgency,
        actionable=row.actionable,
        additional_issues=[],  # not persisted per-row today - headline metrics only
    )


def get_feedback_between(
    session: Session, window_start: datetime, window_end: datetime
) -> list[ClassificationResult]:
    rows = session.execute(
        select(Feedback).where(
            Feedback.created_at >= window_start, Feedback.created_at <= window_end
        )
    ).scalars().all()

    return [row_to_result(row) for row in rows]


def get_feedback_in_window(session: Session, now: datetime) -> list[ClassificationResult]:
    """Rolling window ending 'now' - not a fixed calendar week."""
    return get_feedback_between(session, now - timedelta(days=REPORT_WINDOW_DAYS), now)


def get_latest_report(session: Session) -> WeeklyReport | None:
    return session.execute(
        select(WeeklyReport).order_by(WeeklyReport.generated_at.desc()).limit(1)
    ).scalar_one_or_none()


def save_report(
    session: Session,
    window_start: datetime,
    window_end: datetime,
    analytics_json: dict,
    executive_summary: str,
) -> WeeklyReport:
    report = WeeklyReport(
        window_start=window_start,
        window_end=window_end,
        analytics_json=analytics_json,
        executive_summary=executive_summary,
        generated_at=datetime.now(timezone.utc),
    )
    session.add(report)
    session.commit()
    session.refresh(report)
    return report
