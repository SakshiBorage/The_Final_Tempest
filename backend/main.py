"""
FastAPI app - routing/request-response layer only. Classification logic lives
in classifier.py / csv_pipeline.py; this file just wires HTTP to it.

Run from inside backend/: uvicorn main:app --reload
"""

import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from classifier import classify
from csv_pipeline import CsvValidationError, parse_and_classify
from schemas import ClassificationResult

app = FastAPI(title="Feedback Classification API")

# The frontend is served as a separate static site (different origin/port), so
# the browser needs explicit CORS permission to call this API. Local dev only -
# tighten allow_origins before any real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


@app.post("/classify/csv")
async def classify_csv(file: UploadFile = File(...)) -> dict:
    contents = await file.read()
    try:
        return await parse_and_classify(contents)
    except CsvValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))
