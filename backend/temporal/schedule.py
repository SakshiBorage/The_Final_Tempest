"""
One-time setup: registers the daily Schedule that fires GenerateReportWorkflow
automatically. NOT run by the Worker or FastAPI on every startup - that would
try to recreate the schedule repeatedly. Run this once (safe to re-run: it's
idempotent, skips if a schedule with this ID already exists).

Run (from inside backend/): python -m temporal.schedule
"""

import asyncio
from datetime import timedelta

from temporalio.client import (
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleIntervalSpec,
    ScheduleSpec,
)

from temporal.client import get_client
from temporal.constants import REPORT_SCHEDULE_ID, TASK_QUEUE
from temporal.workflows import GenerateReportWorkflow


async def setup_schedule() -> None:
    client = await get_client()

    try:
        await client.create_schedule(
            REPORT_SCHEDULE_ID,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    GenerateReportWorkflow.run,
                    id="generate-report-scheduled",
                    task_queue=TASK_QUEUE,
                ),
                spec=ScheduleSpec(intervals=[ScheduleIntervalSpec(every=timedelta(days=1))]),
            ),
        )
        print(f"Schedule '{REPORT_SCHEDULE_ID}' created - runs daily.")
    except ScheduleAlreadyRunningError:
        print(f"Schedule '{REPORT_SCHEDULE_ID}' already exists - nothing to do.")


if __name__ == "__main__":
    asyncio.run(setup_schedule())
