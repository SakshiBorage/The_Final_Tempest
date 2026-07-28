"""
Phase 1 / Step 5 - robustness.

classify() never raises: an API error, a malformed response, or a schema
validation failure all fall back to ClassificationResult.fallback() instead of
crashing. Each failure is logged with what kind of failure it was, so it's
visible without stopping the run.
"""

import json
import os

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from prompts import build_classification_prompt
from schema import ClassificationResult

load_dotenv()

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")

SAMPLE_FEEDBACK = [
    "So happy my flight is again delayed by 4 hrs",
    "Great service, i missed my cinnecting flight bcz your flight landed late",
    "The seats were comfortable and the crew was super friendly, best flight in a while!",
]


def classify(ticket_id: str, feedback: str) -> ClassificationResult:
    prompt = build_classification_prompt(feedback)

    try:
        response = client.chat.completions.create(
            model=MODEL,
            temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
    except OpenAIError as e:
        print(f"[ticket {ticket_id}] API call failed ({type(e).__name__}): {e}")
        return ClassificationResult.fallback(ticket_id)

    raw = response.choices[0].message.content

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[ticket {ticket_id}] model returned malformed JSON: {e}")
        return ClassificationResult.fallback(ticket_id)

    try:
        # ticket_id is assigned by us, not requested from the model.
        return ClassificationResult(ticket_id=ticket_id, **parsed)
    except ValidationError as e:
        print(f"[ticket {ticket_id}] schema validation failed: {e}")
        return ClassificationResult.fallback(ticket_id)


if __name__ == "__main__":
    for i, feedback in enumerate(SAMPLE_FEEDBACK, start=1):
        result = classify(str(i), feedback)
        print(f"Feedback: {feedback}")
        print(f"Result:   {result.model_dump_json(indent=2)}")
        print("-" * 60)
