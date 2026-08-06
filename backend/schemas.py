"""
Pydantic schema for a single ticket's classification result.

Category stays a closed enum (validated against taxonomy.py) - it's not
going dynamic. Theme (Phase D onward) is now free-text, extracted by the
LLM rather than picked from a fixed per-category list - only sanity-checked
(non-empty, not absurdly long), not cross-validated against a fixed set.
Canonicalizing a raw theme against theme_registry happens later (Phase E),
outside this schema.
"""

from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

from taxonomy import CATEGORIES, FALLBACK_CATEGORY, FALLBACK_THEME


class Sentiment(str, Enum):
    POSITIVE = "Positive"
    NEUTRAL = "Neutral"
    NEGATIVE = "Negative"


class Urgency(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


def _check_category(category: str) -> None:
    if category not in CATEGORIES:
        raise ValueError(f"Unknown category: {category!r}. Must be one of {CATEGORIES}")


def _check_theme(theme: str) -> str:
    theme = theme.strip()
    if not theme:
        raise ValueError("theme must not be empty")
    if len(theme) > 80:
        raise ValueError(f"theme too long ({len(theme)} chars) - expected a short phrase")
    return theme


class AdditionalIssue(BaseModel):
    category: str
    theme: str
    urgency: Urgency

    @field_validator("category")
    @classmethod
    def category_must_be_known(cls, v: str) -> str:
        _check_category(v)
        return v

    @field_validator("theme")
    @classmethod
    def theme_is_sane(cls, v: str) -> str:
        return _check_theme(v)


class ClassificationResult(BaseModel):
    ticket_id: str
    primary_category: str
    primary_theme: str
    sentiment: Sentiment
    sentiment_score: float = Field(ge=-1.0, le=1.0)
    urgency: Urgency
    actionable: bool
    additional_issues: list[AdditionalIssue] = []

    @field_validator("primary_category")
    @classmethod
    def category_must_be_known(cls, v: str) -> str:
        _check_category(v)
        return v

    @field_validator("primary_theme")
    @classmethod
    def theme_is_sane(cls, v: str) -> str:
        return _check_theme(v)

    @model_validator(mode="after")
    def score_consistency(self):
        if self.sentiment == Sentiment.POSITIVE and self.sentiment_score <= 0.1:
            raise ValueError("sentiment=Positive requires sentiment_score > 0.1")
        if self.sentiment == Sentiment.NEGATIVE and self.sentiment_score >= -0.1:
            raise ValueError("sentiment=Negative requires sentiment_score < -0.1")
        if self.sentiment == Sentiment.NEUTRAL and not (-0.1 <= self.sentiment_score <= 0.1):
            raise ValueError("sentiment=Neutral requires sentiment_score in [-0.1, 0.1]")
        return self

    @classmethod
    def fallback(cls, ticket_id: str) -> "ClassificationResult":
        """The valid, safe shape emitted when classification cannot be recovered."""
        return cls(
            ticket_id=ticket_id,
            primary_category=FALLBACK_CATEGORY,
            primary_theme=FALLBACK_THEME,
            sentiment=Sentiment.NEUTRAL,
            sentiment_score=0.0,
            urgency=Urgency.LOW,
            actionable=False,
            additional_issues=[],
        )
