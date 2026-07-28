"""
Core classification service.

classify() never raises: an API error, a malformed response, or a schema
validation failure all fall back to ClassificationResult.fallback() instead of
crashing. Each failure is logged with what kind of failure it was, so it's
visible without stopping a run.
"""

import json

from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from config import LLM_MODEL, OPENAI_API_KEY
from prompts import build_classification_prompt
from schemas import ClassificationResult

client = OpenAI(api_key=OPENAI_API_KEY)


def classify(ticket_id: str, feedback: str) -> ClassificationResult:
    prompt = build_classification_prompt(feedback)

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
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
