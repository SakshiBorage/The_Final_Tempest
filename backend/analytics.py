"""
Analytics - pure Python aggregation over already-classified tickets.

No LLM calls here: every number is computed deterministically from the
ClassificationResult list produced by classifier.classify(), matching the
"model classifies, code counts" principle used throughout this project.
"""

from collections import Counter

from schemas import ClassificationResult

EMPTY_ANALYTICS = {
    "total_tickets": 0,
    "category_distribution": {},
    "theme_distribution": {},
    "sentiment_distribution": {},
    "urgency_distribution": {},
    "urgency_rollup_distribution": {},
    "actionable_count": 0,
    "high_urgency_count": 0,
    "avg_sentiment_score": 0.0,
    "positive_pct": 0.0,
    "neutral_pct": 0.0,
    "negative_pct": 0.0,
    "top_category": None,
    "top_theme": None,
    "top_theme_in_top_category": None,
}


def compute_analytics(results: list[ClassificationResult]) -> dict:
    if not results:
        return dict(EMPTY_ANALYTICS)

    total = len(results)

    category_counts = Counter(r.primary_category for r in results)
    theme_counts = Counter(r.primary_theme for r in results)
    sentiment_counts = Counter(r.sentiment.value for r in results)
    urgency_counts = Counter(r.urgency.value for r in results)

    # Rollup: primary issue urgency + every additional issue's urgency, so a
    # High-urgency secondary issue isn't invisible just because the primary
    # issue on that ticket was milder.
    urgency_rollup_counts = Counter(urgency_counts)
    for r in results:
        for issue in r.additional_issues:
            urgency_rollup_counts[issue.urgency.value] += 1

    # Ticket-level count: a ticket counts once as "high urgency" if EITHER its
    # primary issue or any additional issue is High - avoids double-counting a
    # single ticket, while still surfacing urgency hidden in additional_issues.
    high_urgency_count = sum(
        1
        for r in results
        if r.urgency.value == "High" or any(i.urgency.value == "High" for i in r.additional_issues)
    )

    actionable_count = sum(1 for r in results if r.actionable)
    avg_sentiment_score = sum(r.sentiment_score for r in results) / total

    top_category, _ = category_counts.most_common(1)[0]
    top_theme, _ = theme_counts.most_common(1)[0]

    # Distinct from top_theme (which is global, across all categories): this
    # scopes down to tickets inside the top category specifically, since a
    # category having the most tickets doesn't guarantee its own themes also
    # dominate the overall theme count (they could be split evenly across it).
    themes_in_top_category = Counter(
        r.primary_theme for r in results if r.primary_category == top_category
    )
    top_theme_in_top_category, _ = themes_in_top_category.most_common(1)[0]

    return {
        # Explicit, pre-computed total - without this, any consumer asking
        # "how many tickets total" (the assistant bot, specifically) would
        # have to sum a distribution's values itself to answer, which is
        # exactly the kind of arithmetic an LLM gets wrong inconsistently -
        # violating this module's whole "model classifies, code counts"
        # principle. Never make a number derivable only by summation.
        "total_tickets": total,
        # Sorted largest-first so any consumer (charts, tables, the
        # assistant bot) can read off "what's biggest" without re-sorting -
        # Counter's own dict() preserves first-seen order, not count order.
        "category_distribution": dict(category_counts.most_common()),
        "theme_distribution": dict(theme_counts.most_common()),
        "sentiment_distribution": dict(sentiment_counts),
        "urgency_distribution": dict(urgency_counts),
        "urgency_rollup_distribution": dict(urgency_rollup_counts),
        "actionable_count": actionable_count,
        "high_urgency_count": high_urgency_count,
        "avg_sentiment_score": round(avg_sentiment_score, 3),
        # Percentages use processed tickets as the denominator (skipped rows
        # never entered `results`, so they're already excluded here).
        "positive_pct": round(sentiment_counts.get("Positive", 0) / total * 100, 1),
        "neutral_pct": round(sentiment_counts.get("Neutral", 0) / total * 100, 1),
        "negative_pct": round(sentiment_counts.get("Negative", 0) / total * 100, 1),
        "top_category": top_category,
        "top_theme": top_theme,
        "top_theme_in_top_category": top_theme_in_top_category,
    }
