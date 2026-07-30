"""
Core classification service.

classify_or_raise() does the real work and RAISES on any failure (API error,
malformed JSON, schema validation) - this is what the future Temporal
activity will call, so Temporal's own RetryPolicy has something real to
retry.

classify() wraps it and never raises (catches everything, falls back to
ClassificationResult.fallback()) - this is what the direct, non-Temporal
POST /classify endpoint still uses, unchanged from before.
"""

import json

from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from config import LLM_MODEL, OPENAI_API_KEY
from prompts import build_classification_prompt
from schemas import ClassificationResult

client = OpenAI(api_key=OPENAI_API_KEY)


def classify_or_raise(ticket_id: str, feedback: str) -> ClassificationResult:
    prompt = build_classification_prompt(feedback)

    # OpenAIError, json.JSONDecodeError, and ValidationError all propagate
    # to the caller here - on purpose, so Temporal can retry transient ones.
    response = client.chat.completions.create(
        model=LLM_MODEL,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.choices[0].message.content
    parsed = json.loads(raw)
    # ticket_id is assigned by us, not requested from the model.
    return ClassificationResult(ticket_id=ticket_id, **parsed)


def classify(ticket_id: str, feedback: str) -> ClassificationResult:
    try:
        return classify_or_raise(ticket_id, feedback)
    except OpenAIError as e:
        print(f"[ticket {ticket_id}] API call failed ({type(e).__name__}): {e}")
        return ClassificationResult.fallback(ticket_id)
    except json.JSONDecodeError as e:
        print(f"[ticket {ticket_id}] model returned malformed JSON: {e}")
        return ClassificationResult.fallback(ticket_id)
    except ValidationError as e:
        print(f"[ticket {ticket_id}] schema validation failed: {e}")
        return ClassificationResult.fallback(ticket_id)
