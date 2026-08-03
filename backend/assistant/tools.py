"""
Tools for the Analyst Assistant Bot - plain, directly-callable Python
functions. No LLM/agent code here at all: each function takes real
arguments, runs a real DB query, and returns a real result. The
tool-calling agent (agent.py, built in a later step) is just what decides
WHEN to call these and WITH WHAT arguments - it never runs this logic
itself.

query_analytics is the first tool: filters feedback by the given
attributes (defaulting to the current rolling 7-day window if no dates are
given, same window the dashboard uses) and runs the EXISTING
analytics.compute_analytics() over the matched set - no new aggregation
logic, this just adds filtering in front of what already exists.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from analytics import compute_analytics
from embeddings import embed_text
from models import Feedback, ThemeRegistry
from reports import REPORT_WINDOW_DAYS, row_to_result
from theme_matcher import find_top_matches


def query_analytics(
    session: Session,
    category: str | None = None,
    sentiment: str | None = None,
    urgency: str | None = None,
    actionable: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    if date_to is None:
        date_to = datetime.now(timezone.utc)
    if date_from is None:
        date_from = date_to - timedelta(days=REPORT_WINDOW_DAYS)

    conditions = [Feedback.created_at >= date_from, Feedback.created_at <= date_to]
    if category is not None:
        conditions.append(Feedback.category == category)
    if sentiment is not None:
        conditions.append(Feedback.sentiment == sentiment)
    if urgency is not None:
        conditions.append(Feedback.urgency == urgency)
    if actionable is not None:
        conditions.append(Feedback.actionable == actionable)

    rows = session.execute(select(Feedback).where(*conditions)).scalars().all()
    results = [row_to_result(row) for row in rows]

    return compute_analytics(results)


def compare_periods(session: Session, period_days: int = 7) -> dict:
    """Compares the last `period_days` days against the `period_days` before
    that - e.g. period_days=7 answers "compare this week to last week".
    Both windows are computed fresh (not read from stored weekly_report
    snapshots), so this stays correct for whatever period is actually asked
    about rather than only whatever the daily schedule happened to store."""
    now = datetime.now(timezone.utc)
    recent_start = now - timedelta(days=period_days)
    previous_start = now - timedelta(days=2 * period_days)

    recent_rows = session.execute(
        select(Feedback).where(Feedback.created_at >= recent_start, Feedback.created_at <= now)
    ).scalars().all()
    previous_rows = session.execute(
        select(Feedback).where(
            Feedback.created_at >= previous_start, Feedback.created_at < recent_start
        )
    ).scalars().all()

    return {
        "recent_period": {
            "start": recent_start.isoformat(),
            "end": now.isoformat(),
            "analytics": compute_analytics([row_to_result(r) for r in recent_rows]),
        },
        "previous_period": {
            "start": previous_start.isoformat(),
            "end": recent_start.isoformat(),
            "analytics": compute_analytics([row_to_result(r) for r in previous_rows]),
        },
    }


def list_emerging_themes(
    session: Session,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> list[dict]:
    """Themes actually CREATED (first seen) in the window, ordered by how
    often they've occurred - answers "what's new/unusual" honestly, since
    it's reading theme_registry.created_at rather than guessing."""
    if date_to is None:
        date_to = datetime.now(timezone.utc)
    if date_from is None:
        date_from = date_to - timedelta(days=REPORT_WINDOW_DAYS)

    rows = session.execute(
        select(ThemeRegistry)
        .where(ThemeRegistry.created_at >= date_from, ThemeRegistry.created_at <= date_to)
        .order_by(ThemeRegistry.occurrence_count.desc())
    ).scalars().all()

    return [
        {
            "category": row.category,
            "theme": row.canonical_name,
            "occurrence_count": row.occurrence_count,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def filter_tickets(
    session: Session,
    category: str | None = None,
    sentiment: str | None = None,
    urgency: str | None = None,
    actionable: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 20,
) -> list[dict]:
    """Direct filtered ticket list - "show me all X tickets" - capped at
    `limit` so a broad question can't return an unbounded response."""
    if date_to is None:
        date_to = datetime.now(timezone.utc)
    if date_from is None:
        date_from = date_to - timedelta(days=REPORT_WINDOW_DAYS)

    conditions = [Feedback.created_at >= date_from, Feedback.created_at <= date_to]
    if category is not None:
        conditions.append(Feedback.category == category)
    if sentiment is not None:
        conditions.append(Feedback.sentiment == sentiment)
    if urgency is not None:
        conditions.append(Feedback.urgency == urgency)
    if actionable is not None:
        conditions.append(Feedback.actionable == actionable)

    rows = session.execute(
        select(Feedback).where(*conditions).order_by(Feedback.created_at.desc()).limit(limit)
    ).scalars().all()

    return [
        {
            "ticket_id": row.ticket_id,
            "category": row.category,
            "theme": row.theme,
            "sentiment": row.sentiment,
            "urgency": row.urgency,
            "actionable": row.actionable,
            "original_text": row.original_text,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


def get_ticket_by_id(session: Session, ticket_id: str) -> dict:
    """Exact lookup for "what does ticket X say" / "show me the original
    feedback for ticket 10" - none of the other tools can answer this, since
    they only filter by category/sentiment/urgency/date, never by the exact
    ticket_id itself."""
    row = session.execute(
        select(Feedback).where(Feedback.ticket_id == ticket_id)
    ).scalars().first()

    if row is None:
        return {"found": False, "ticket_id": ticket_id}

    return {
        "found": True,
        "ticket_id": row.ticket_id,
        "category": row.category,
        "theme": row.theme,
        "sentiment": row.sentiment,
        "sentiment_score": row.sentiment_score,
        "urgency": row.urgency,
        "actionable": row.actionable,
        "original_text": row.original_text,
        "created_at": row.created_at.isoformat(),
    }


def search_by_theme(
    session: Session,
    query: str,
    category: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit_themes: int = 3,
    limit_tickets_per_theme: int = 3,
) -> list[dict]:
    """Fuzzy "what are people saying about X" search. Searches the small
    theme_registry (never per-ticket embeddings - that wouldn't scale), then
    pulls real ticket text under each matched theme so the answer can quote
    actual customer language. No hard-coded similarity cutoff - returns the
    real top-N scores and lets the agent's grounding rules decide how to
    phrase a weak match, rather than an uncalibrated threshold guess."""
    if date_to is None:
        date_to = datetime.now(timezone.utc)
    if date_from is None:
        date_from = date_to - timedelta(days=REPORT_WINDOW_DAYS)

    embedding = embed_text(query)
    matches = find_top_matches(session, embedding, category=category, limit=limit_themes)

    results = []
    for theme, score in matches:
        rows = session.execute(
            select(Feedback)
            .where(
                Feedback.theme_id == theme.id,
                Feedback.created_at >= date_from,
                Feedback.created_at <= date_to,
            )
            .order_by(Feedback.created_at.desc())
            .limit(limit_tickets_per_theme)
        ).scalars().all()

        results.append(
            {
                "theme": theme.canonical_name,
                "category": theme.category,
                "similarity_score": round(score, 3),
                "occurrence_count": theme.occurrence_count,
                "sample_tickets": [
                    {"ticket_id": row.ticket_id, "original_text": row.original_text}
                    for row in rows
                ],
            }
        )

    return results


def search_by_keyword(
    session: Session,
    query: str,
    category: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 10,
) -> list[dict]:
    """Exact/lexical search via Postgres full-text search - for flight
    numbers, named entities, exact phrases. Searches original_text only
    (the only free-form field - category/theme/sentiment/urgency are
    already exact values, filtered directly by the other tools, never
    "searched"). Returns real tickets ranked by textual relevance
    (ts_rank), not semantic similarity - a different metric from
    search_by_theme's similarity_score."""
    if date_to is None:
        date_to = datetime.now(timezone.utc)
    if date_from is None:
        date_from = date_to - timedelta(days=REPORT_WINDOW_DAYS)

    tsquery = func.websearch_to_tsquery("english", query)
    rank = func.ts_rank(Feedback.search_vector, tsquery)

    conditions = [
        Feedback.search_vector.op("@@")(tsquery),
        Feedback.created_at >= date_from,
        Feedback.created_at <= date_to,
    ]
    if category is not None:
        conditions.append(Feedback.category == category)

    rows = session.execute(
        select(Feedback, rank.label("rank"))
        .where(*conditions)
        .order_by(rank.desc())
        .limit(limit)
    ).all()

    return [
        {
            "ticket_id": row.Feedback.ticket_id,
            "category": row.Feedback.category,
            "theme": row.Feedback.theme,
            "sentiment": row.Feedback.sentiment,
            "urgency": row.Feedback.urgency,
            "original_text": row.Feedback.original_text,
            "rank": round(row.rank, 4),
        }
        for row in rows
    ]
