"""
FastAPI app - routing/request-response layer only. Classification logic lives
in backend.classifier; this file just wires HTTP to it.

Run from the repo root: uvicorn backend.main:app --reload
"""

import uuid

from fastapi import FastAPI
from pydantic import BaseModel

from classifier import classify
from schemas import ClassificationResult

app = FastAPI(title="Feedback Classification API")


class ClassifyRequest(BaseModel):
    feedback: str
    ticket_id: str | None = None


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/classify", response_model=ClassificationResult)
def classify_feedback(request: ClassifyRequest) -> ClassificationResult:
    ticket_id = request.ticket_id or str(uuid.uuid4())
    return classify(ticket_id, request.feedback)
