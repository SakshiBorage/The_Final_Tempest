"""
The Worker process - a separate, long-running process from `uvicorn main:app`.

It connects to the Temporal Server (already running on this machine), registers
our Workflow and Activity definitions, and polls TASK_QUEUE for work to
execute. Nothing runs unless this process is running - if a workflow is
started from FastAPI but this Worker isn't up, the workflow just sits queued
with no progress.

Run (from inside backend/): python -m temporal.worker
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Worker

from temporal.activities import (
    classify_batch_activity,
    compute_analytics_activity,
    generate_summary_activity,
    get_feedback_in_window_activity,
    match_theme_activity,
    persist_feedback_activity,
    persist_report_activity,
)
from temporal.constants import TASK_QUEUE, TEMPORAL_ADDRESS
from temporal.workflows import ClassifyBatchWorkflow, GenerateReportWorkflow


async def main() -> None:
    client = await Client.connect(TEMPORAL_ADDRESS, data_converter=pydantic_data_converter)

    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[ClassifyBatchWorkflow, GenerateReportWorkflow],
        activities=[
            classify_batch_activity,
            compute_analytics_activity,
            generate_summary_activity,
            match_theme_activity,
            persist_feedback_activity,
            get_feedback_in_window_activity,
            persist_report_activity,
        ],
        # Our activities are synchronous (blocking OpenAI calls) - Temporal
        # needs an executor to run them in, since a sync def can't be
        # awaited directly the way an `async def` activity could.
        activity_executor=ThreadPoolExecutor(max_workers=10),
    )

    print(f"Worker started. Polling task queue '{TASK_QUEUE}' at {TEMPORAL_ADDRESS}...")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
