"""
CSV batch classification.

Sequential on purpose for now: one classify() call per row, in order. Real
concurrency is deferred to the planned Temporal workflow (parent workflow +
per-ticket child workflows) rather than hand-rolled here as a throwaway
interim step - see project notes on Temporal adoption.

Uses the stdlib csv module (not pandas) since no other part of this project
needs a dataframe - keeps the dependency list minimal.
"""

import csv
import io

from classifier import classify
from schemas import ClassificationResult


class CsvValidationError(Exception):
    """File-level problem (missing column, empty file) - reject the whole upload."""


def parse_and_classify(file_bytes: bytes) -> dict:
    # utf-8-sig strips a BOM if present (common in CSVs exported from Excel).
    text = file_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))

    if reader.fieldnames is None or "feedback" not in reader.fieldnames:
        raise CsvValidationError("CSV must contain a 'feedback' column")

    rows = list(reader)
    if not rows:
        raise CsvValidationError("CSV has no data rows")

    results: list[ClassificationResult] = []
    skipped = 0

    for index, row in enumerate(rows, start=1):
        feedback = (row.get("feedback") or "").strip()
        if not feedback:
            # Row-level problem -> skip and count, never reject the whole upload for this.
            skipped += 1
            continue

        # Use the row's own id if it supplied one, otherwise fall back to row position.
        ticket_id = (row.get("id") or "").strip() or str(index)
        results.append(classify(ticket_id, feedback))

    return {
        "total_rows": len(rows),
        "processed": len(results),
        "skipped": skipped,
        "results": results,
    }
