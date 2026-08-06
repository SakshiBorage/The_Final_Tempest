"""
CSV batch classification.

Parsing/validation is unchanged, plain Python (no I/O, nothing to retry).
The actual classification of each row is now delegated to
ClassifyBatchWorkflow via Temporal (temporal/client.py) instead of an
in-process loop - the Worker process (temporal/worker.py) must be running
for this to make progress.

Uses the stdlib csv module (not pandas) since no other part of this project
needs a dataframe - keeps the dependency list minimal.
"""

import csv
import io
import uuid

from temporal.client import run_batch_workflow


class CsvValidationError(Exception):
    """File-level problem (missing column, empty file) - reject the whole upload."""


async def parse_and_classify(file_bytes: bytes) -> dict:
    # utf-8-sig strips a BOM if present (common in CSVs exported from Excel).
    text = file_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))

    if reader.fieldnames is None or "feedback" not in reader.fieldnames:
        raise CsvValidationError("CSV must contain a 'feedback' column")

    rows = list(reader)
    if not rows:
        raise CsvValidationError("CSV has no data rows")

    tickets: list[dict] = []
    skip_reasons: dict[str, int] = {}

    # Unique per upload - the CSV's own "id" column (or row position, as a
    # fallback) is only unique WITHIN one file. Re-uploading the same CSV, or
    # uploading two different CSVs that both start their "id" column at 1,
    # would otherwise collide: two totally different feedback rows ending up
    # with the identical ticket_id "1" in the Feedback table. Prefixing with
    # a fresh tag per upload keeps ticket_id globally unique while still
    # preserving the original CSV id as a readable suffix.
    batch_tag = uuid.uuid4().hex[:8]

    for index, row in enumerate(rows, start=1):
        feedback = (row.get("feedback") or "").strip()
        if not feedback:
            # Row-level problem -> skip and count (with reason), never reject
            # the whole upload for this.
            skip_reasons["empty_feedback"] = skip_reasons.get("empty_feedback", 0) + 1
            continue

        # Use the row's own id if it supplied one, otherwise fall back to row position.
        raw_id = (row.get("id") or "").strip() or str(index)
        ticket_id = f"{batch_tag}-{raw_id}"
        tickets.append({"ticket_id": ticket_id, "feedback": feedback})

    total_rows = len(rows)
    skipped = sum(skip_reasons.values())

    batch_result = await run_batch_workflow(tickets, total_rows, skipped)
    processed = len(batch_result["results"])

    return {
        "total_rows": total_rows,
        "processed": processed,
        "skipped": skipped,
        "skip_reasons": skip_reasons,
        # Success rate is the one metric that deliberately divides by total
        # uploaded rows, not processed rows - it measures upload survival.
        "processing_success_rate": round(processed / total_rows * 100, 1) if total_rows else 0.0,
        "results": batch_result["results"],
        "analytics": batch_result["analytics"],
        "executive_summary": batch_result["executive_summary"],
    }
