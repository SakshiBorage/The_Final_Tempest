"""
Phase 1 / Step 3 - structured, schema-validated classification.

Goal: same core loop as Step 1 (feedback text in, one LLM call, classification
out), but the response is now validated against schema.ClassificationResult -
built on the real taxonomy (taxonomy.py) - before being trusted.
"""

import json
import os

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError

from schema import ClassificationResult
from taxonomy import THEMES_BY_CATEGORY

load_dotenv()

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")

SAMPLE_FEEDBACK = [
    "So happy my flight is again delayed by 4 hrs",
    "Great service, i missed my cinnecting flight bcz your flight landed late",
    "The seats were comfortable and the crew was super friendly, best flight in a while!",
]

TAXONOMY_TEXT = "\n".join(
    f'- "{category}": themes = {themes}' for category, themes in THEMES_BY_CATEGORY.items()
)

PROMPT_TEMPLATE = """You are classifying a single piece of airline customer feedback.

Note: feedback text may be sarcastic (e.g. praising words used to describe a bad
experience) - judge sentiment and urgency from the real situation described, not just
the surface tone of the words.

Categories and their allowed themes (pick exactly one category, then exactly one theme
that belongs to that category - never invent a category or theme):
{taxonomy}

Feedback: "{feedback}"

Return ONLY valid JSON, no markdown, no extra text, in this exact shape:
{{
  "primary_category": "<one of the categories above>",
  "primary_theme": "<one theme belonging to that category>",
  "sentiment": "Positive" | "Neutral" | "Negative",
  "sentiment_score": <float from -1.0 to 1.0, sign-consistent with sentiment>,
  "urgency": "Low" | "Medium" | "High",
  "actionable": true | false,
  "additional_issues": [
    {{"category": "<category>", "theme": "<theme>", "urgency": "Low" | "Medium" | "High"}}
  ]
}}

"additional_issues" should be an empty list if there is only one issue in the feedback.
"""


def classify(ticket_id: str, feedback: str) -> ClassificationResult:
    prompt = PROMPT_TEMPLATE.format(taxonomy=TAXONOMY_TEXT, feedback=feedback)

    response = client.chat.completions.create(
        model=MODEL,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.choices[0].message.content
    parsed = json.loads(raw)
    # ticket_id is assigned by us, not requested from the model.
    # No repair/fallback chain yet (that's Step 5) - validation errors surface as-is for now.
    return ClassificationResult(ticket_id=ticket_id, **parsed)


if __name__ == "__main__":
    for i, feedback in enumerate(SAMPLE_FEEDBACK, start=1):
        ticket_id = str(i)
        try:
            result = classify(ticket_id, feedback)
            print(f"Feedback: {feedback}")
            print(f"Result:   {result.model_dump_json(indent=2)}")
        except (json.JSONDecodeError, ValidationError) as e:
            print(f"Feedback: {feedback}")
            print(f"FAILED validation: {e}")
        print("-" * 60)
