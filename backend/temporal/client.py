"""
The Client side - how something starts a workflow execution. This is a
different role from the Worker: the Client submits work and (per our "keep
it synchronous" decision) waits for the result; the Worker is the separate
process that actually executes the workflow/activity code.

Called from csv_pipeline.py's parse_and_classify() on every POST
/classify/csv request.
"""

import uuid

from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from temporal.constants import REPORT_SCHEDULE_ID, TASK_QUEUE, TEMPORAL_ADDRESS
from temporal.workflows import ClassifyBatchWorkflow, GenerateReportWorkflow

# Connecting is itself an async network call - cache it instead of
# reconnecting on every request. A real request handler could see many
# uploads; there's no reason to pay that connection cost each time.
_client: Client | None = None


async def get_client() -> Client:
    global _client
    if _client is None:
        _client = await Client.connect(TEMPORAL_ADDRESS, data_converter=pydantic_data_converter)
    return _client


async def run_batch_workflow(tickets: list[dict], total_rows: int, skipped: int) -> dict:
    client = await get_client()

    workflow_id = f"classify-batch-{uuid.uuid4()}"

    # execute_workflow = start_workflow() + await its result - this is what
    # will keep POST /classify/csv's response shape identical to before: the
    # HTTP request blocks until the whole batch finishes.
    return await client.execute_workflow(
        ClassifyBatchWorkflow.run,
        args=[tickets, total_rows, skipped],
        id=workflow_id,
        task_queue=TASK_QUEUE,
    )


async def run_report_workflow_now() -> dict:
    """POST /analytics/generate-now - the same workflow the daily Schedule
    fires, started on demand. No file/CSV involved, so this doesn't
    reintroduce manual upload as an ingestion path."""
    client = await get_client()
    workflow_id = f"generate-report-manual-{uuid.uuid4()}"
    return await client.execute_workflow(
        GenerateReportWorkflow.run,
        id=workflow_id,
        task_queue=TASK_QUEUE,
    )


async def get_next_scheduled_run() -> str | None:
    """Best-effort - returns None if the Schedule hasn't been set up yet
    (see temporal/schedule.py) rather than raising."""
    client = await get_client()
    try:
        handle = client.get_schedule_handle(REPORT_SCHEDULE_ID)
        description = await handle.describe()
    except Exception:
        return None

    if not description.info.next_action_times:
        return None
    return description.info.next_action_times[0].isoformat()
