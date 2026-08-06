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
from prompts import build_batch_classification_prompt, build_classification_prompt
from schemas import ClassificationResult

client = OpenAI(api_key=OPENAI_API_KEY)


def classify_batch_or_raise(items: list[dict]) -> list[ClassificationResult]:
    """items: [{"ticket_id": ..., "feedback": ...}, ...]. Classifies all of
    them in ONE LLM call (batching, fewer API calls) and reassembles results
    by ticket_id (not response order) - raises on anything malformed/
    incomplete, same principle as classify_or_raise, so Temporal's
    RetryPolicy has something real to retry."""
    prompt = build_batch_classification_prompt(items)

    response = client.chat.completions.create(
        model=LLM_MODEL,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.choices[0].message.content
    parsed_list = json.loads(raw)
    if not isinstance(parsed_list, list):
        raise ValueError("expected a JSON array for batch classification")

    by_ticket_id: dict[str, ClassificationResult] = {}
    for parsed in parsed_list:
        parsed = dict(parsed)
        ticket_id = parsed.pop("ticket_id")
        by_ticket_id[ticket_id] = ClassificationResult(ticket_id=ticket_id, **parsed)

    expected_ids = {item["ticket_id"] for item in items}
    if by_ticket_id.keys() != expected_ids:
        raise ValueError(
            f"batch response ticket_id mismatch: got {sorted(by_ticket_id.keys())}, "
            f"expected {sorted(expected_ids)}"
        )

    # Reassemble in the ORIGINAL input order, regardless of model output order.
    return [by_ticket_id[item["ticket_id"]] for item in items]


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
