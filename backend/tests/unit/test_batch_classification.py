"""
Unit tests for classifier.classify_batch_or_raise - the batched-classification
path used by ClassifyBatchWorkflow to cut LLM API call count during CSV
ingestion (several tickets classified in one prompt/response).

The real OpenAI call is mocked everywhere here - these tests are about the
reassembly/validation logic (matching results back to ticket_id regardless of
response order, and raising on malformed/incomplete responses), not about
real classification quality.
"""

import json
from types import SimpleNamespace

import pytest

import classifier

ITEMS = [
    {"ticket_id": "t1", "feedback": "The app crashes every time I check in."},
    {"ticket_id": "t2", "feedback": "My bag never arrived at the destination."},
]


def _fake_response(payload) -> SimpleNamespace:
    """Mimics the shape classify_batch_or_raise reads:
    response.choices[0].message.content == a JSON string."""
    message = SimpleNamespace(content=json.dumps(payload))
    choice = SimpleNamespace(message=message)
    return SimpleNamespace(choices=[choice])


def _valid_item(ticket_id: str) -> dict:
    return {
        "ticket_id": ticket_id,
        "primary_category": "technical_platform",
        "primary_theme": "App Crash",
        "sentiment": "Negative",
        "sentiment_score": -0.7,
        "urgency": "High",
        "actionable": True,
        "additional_issues": [],
    }


def test_reassembles_shuffled_response_by_ticket_id(monkeypatch):
    # Response intentionally returns t2 BEFORE t1 - the reverse of input
    # order - to prove reassembly uses ticket_id, not response position.
    payload = [_valid_item("t2"), _valid_item("t1")]
    monkeypatch.setattr(
        classifier.client.chat.completions, "create", lambda **kwargs: _fake_response(payload)
    )

    results = classifier.classify_batch_or_raise(ITEMS)

    assert [r.ticket_id for r in results] == ["t1", "t2"]


def test_missing_ticket_id_raises(monkeypatch):
    # Only t1 comes back - t2 is missing entirely.
    payload = [_valid_item("t1")]
    monkeypatch.setattr(
        classifier.client.chat.completions, "create", lambda **kwargs: _fake_response(payload)
    )

    with pytest.raises(ValueError, match="ticket_id mismatch"):
        classifier.classify_batch_or_raise(ITEMS)


def test_non_array_response_raises(monkeypatch):
    # Model returned a single object instead of an array.
    payload = _valid_item("t1")
    monkeypatch.setattr(
        classifier.client.chat.completions, "create", lambda **kwargs: _fake_response(payload)
    )

    with pytest.raises(ValueError, match="expected a JSON array"):
        classifier.classify_batch_or_raise(ITEMS)
