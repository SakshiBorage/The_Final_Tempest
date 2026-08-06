"""
SQLAlchemy table definitions.

Feedback is the persisted version of a ClassificationResult (schemas.py).
`theme` (plain string, set in Phase A) stays as-is for now - it's the raw
value the LLM/enum produced. `theme_id` (added in Phase B) is nullable
because nothing populates it yet - that starts in Phase E once the matching
service exists.

ThemeRegistry + ThemeExample are the dynamic theme registry (Phase B onward).
Embedding dimension is 1536, matching OpenAI's text-embedding-3-small - if
the embedding model ever changes, this column size must change with it.
"""

import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Boolean, Computed, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from db import Base

EMBEDDING_DIM = 1536


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)

    # Groups all rows from the same CSV upload - set to the Temporal
    # workflow id, which is already unique per upload (see temporal/client.py).
    # Nullable: single-item submissions via POST /classify have no batch.
    csv_batch_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)

    ticket_id: Mapped[str] = mapped_column(String)
    original_text: Mapped[str] = mapped_column(String)

    # Postgres maintains this automatically from original_text on every
    # insert/update - nothing in application code ever sets it. Backs
    # assistant.tools.search_by_keyword's exact/lexical text search.
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('english', original_text)", persisted=True),
        nullable=True,
    )

    category: Mapped[str] = mapped_column(String, index=True)
    theme: Mapped[str] = mapped_column(String, index=True)
    theme_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("theme_registry.id"), nullable=True, index=True
    )
    sentiment: Mapped[str] = mapped_column(String)
    sentiment_score: Mapped[float] = mapped_column(Float)
    urgency: Mapped[str] = mapped_column(String)
    actionable: Mapped[bool] = mapped_column(Boolean)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class ThemeRegistry(Base):
    __tablename__ = "theme_registry"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    category: Mapped[str] = mapped_column(String, index=True)
    canonical_name: Mapped[str] = mapped_column(String)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    occurrence_count: Mapped[int] = mapped_column(Integer, default=0)
    # 'active' or 'archived' (Phase I) - soft-delete only, never hard-deleted.
    status: Mapped[str] = mapped_column(String, default="active")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ThemeExample(Base):
    """Audit trail: why a given piece of raw feedback text got grouped
    under a given theme."""

    __tablename__ = "theme_examples"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    theme_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("theme_registry.id"), index=True)
    feedback_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("feedback.id"))
    raw_phrase: Mapped[str] = mapped_column(String)
    similarity_score: Mapped[float] = mapped_column(Float)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class WeeklyReport(Base):
    """One stored snapshot per report generation - the dashboard reads the
    latest row here instead of ever recomputing analytics/summary live."""

    __tablename__ = "weekly_report"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    analytics_json: Mapped[dict] = mapped_column(JSON)
    executive_summary: Mapped[str] = mapped_column(String)

    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
