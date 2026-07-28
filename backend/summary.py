"""
Executive summary generation - the one LLM call that narrates PRE-COMPUTED
numbers (from analytics.py) into prose. The model never computes a number
here; it only phrases numbers Python already calculated - same
"LLM classifies/phrases, Python computes" principle used for classification.

Reuses the same OpenAI client as classifier.py rather than creating a second one.
"""

from openai import OpenAIError

from classifier import client
from config import LLM_MODEL
from prompts import build_summary_prompt


def generate_executive_summary(total_rows: int, processed: int, skipped: int, analytics: dict) -> str:
    if processed == 0:
        return "No feedback was successfully processed, so no summary can be generated."

    facts = {
        "total_rows": total_rows,
        "processed": processed,
        "skipped": skipped,
        **analytics,
    }

    prompt = build_summary_prompt(facts)

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
    except OpenAIError as e:
        print(f"executive summary generation failed ({type(e).__name__}): {e}")
        return "Summary unavailable due to a temporary error generating it."

    return response.choices[0].message.content.strip()
