"""
Pydantic schema for a single ticket's classification result.

Validates the LLM's JSON response against the closed taxonomy (taxonomy.py) -
an invented category/theme, or a mismatched category<->theme pair, fails
validation rather than silently poisoning downstream data.
"""

from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator

from taxonomy import CATEGORIES, FALLBACK_CATEGORY, FALLBACK_THEME, THEMES_BY_CATEGORY


class Sentiment(str, Enum):
    POSITIVE = "Positive"
    NEUTRAL = "Neutral"
    NEGATIVE = "Negative"


class Urgency(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


def _check_category_theme(category: str, theme: str) -> None:
    if category not in THEMES_BY_CATEGORY:
        raise ValueError(f"Unknown category: {category!r}. Must be one of {CATEGORIES}")
    if theme not in THEMES_BY_CATEGORY[category]:
        raise ValueError(
            f"Theme {theme!r} does not belong to category {category!r}. "
            f"Allowed themes: {THEMES_BY_CATEGORY[category]}"
        )


class AdditionalIssue(BaseModel):
    category: str
    theme: str
    urgency: Urgency

    @model_validator(mode="after")
    def theme_belongs_to_category(self):
        _check_category_theme(self.category, self.theme)
        return self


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
        if v not in THEMES_BY_CATEGORY:
            raise ValueError(f"Unknown category: {v!r}. Must be one of {CATEGORIES}")
        return v

    @model_validator(mode="after")
    def theme_and_score_consistency(self):
        _check_category_theme(self.primary_category, self.primary_theme)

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
