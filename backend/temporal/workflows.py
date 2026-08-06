"""
The Workflow - durable orchestration logic. Must be deterministic and
replayable: it may only call Activities (real work), never talk to OpenAI
directly, never use real wall-clock time/randomness itself.

`imports_passed_through()` below tells Temporal's sandbox "these imports
touch non-deterministic things (env vars, an OpenAI client) at import time,
but we're only using them for their function/type REFERENCES here, not
executing their bodies inside the workflow" - it's what lets a workflow file
safely reference activity functions.

ClassifyBatchWorkflow's CLASSIFICATION step is batched (several tickets per
LLM call, via classify_batch_activity) and run in concurrent "waves" (several
batch calls in flight at once, via asyncio.gather over workflow.execute_activity
futures - Temporal's documented, deterministic/replayable way to run
activities concurrently from workflow code). Theme matching and persistence
stay sequential, per-ticket, after classification completes - resolve_theme
reads-then-writes theme_registry, and running it concurrently risks a
duplicate-theme race condition for tickets resolving to the same new theme,
which is a separate concern not solved here.
"""

import asyncio
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from config import BATCH_CONCURRENCY, BATCH_SIZE
    from reports import REPORT_WINDOW_DAYS
    from schemas import ClassificationResult
    from temporal import activities


def _chunk(items: list, size: int) -> list[list]:
    return [items[i : i + size] for i in range(0, len(items), size)]


@workflow.defn
class ClassifyBatchWorkflow:
    @workflow.run
    async def run(self, tickets: list[dict], total_rows: int, skipped: int) -> dict:
        results: list[ClassificationResult] = []
        csv_batch_id = workflow.info().workflow_id  # already unique per upload

        # Classification: batched (BATCH_SIZE tickets per LLM call) + waves of
        # BATCH_CONCURRENCY batch calls in flight at once. A failed/malformed
        # batch falls back for its whole batch, not just one ticket - the
        # cost of batching, bounded by keeping BATCH_SIZE small.
        batches = _chunk(tickets, BATCH_SIZE)
        for wave_start in range(0, len(batches), BATCH_CONCURRENCY):
            wave = batches[wave_start : wave_start + BATCH_CONCURRENCY]
            futures = [
                workflow.execute_activity(
                    activities.classify_batch_activity,
                    args=[batch],
                    start_to_close_timeout=timedelta(seconds=60),
                    retry_policy=RetryPolicy(
                        maximum_attempts=3,
                        initial_interval=timedelta(seconds=1),
                        backoff_coefficient=2.0,
                        # An auth error will never succeed on retry - fail
                        # fast into the fallback below instead of burning
                        # attempts.
                        non_retryable_error_types=["AuthenticationError"],
                    ),
                )
                for batch in wave
            ]
            outcomes = await asyncio.gather(*futures, return_exceptions=True)
            for batch, outcome in zip(wave, outcomes):
                if isinstance(outcome, BaseException):
                    workflow.logger.warning(
                        f"batch classification failed for tickets "
                        f"{[t['ticket_id'] for t in batch]}: {outcome}"
                    )
                    results.extend(ClassificationResult.fallback(t["ticket_id"]) for t in batch)
                else:
                    results.extend(outcome)

        # Theme matching + persistence: sequential, per-ticket, unchanged -
        # see module docstring for why this isn't also parallelized.
        for ticket, result in zip(tickets, results):
            match = await workflow.execute_activity(
                activities.match_theme_activity,
                args=[result.primary_category, result.primary_theme],
                start_to_close_timeout=timedelta(seconds=30),
            )

            await workflow.execute_activity(
                activities.persist_feedback_activity,
                args=[
                    csv_batch_id,
                    ticket["feedback"],
                    result,
                    match["theme_id"],
                    match["similarity_score"],
                ],
                start_to_close_timeout=timedelta(seconds=30),
            )

        analytics = await workflow.execute_activity(
            activities.compute_analytics_activity,
            args=[results],
            start_to_close_timeout=timedelta(seconds=30),
        )

        executive_summary = await workflow.execute_activity(
            activities.generate_summary_activity,
            args=[total_rows, len(results), skipped, analytics],
            start_to_close_timeout=timedelta(seconds=30),
        )

        return {
            "results": results,
            "analytics": analytics,
            "executive_summary": executive_summary,
        }


@workflow.defn
class GenerateReportWorkflow:
    """Fired by a daily Temporal Schedule (or on-demand via
    POST /analytics/generate-now) - computes a rolling REPORT_WINDOW_DAYS
    analytics/summary snapshot over already-classified feedback and stores
    it. Does no classification itself - that already happened in real time
    via POST /classify (see ingest.py)."""

    @workflow.run
    async def run(self) -> dict:
        # workflow.now() is Temporal's deterministic clock - using real
        # datetime.now() here would break replay.
        window_end = workflow.now()
        window_start = window_end - timedelta(days=REPORT_WINDOW_DAYS)

        results = await workflow.execute_activity(
            activities.get_feedback_in_window_activity,
            args=[window_end],
            start_to_close_timeout=timedelta(seconds=30),
        )

        analytics = await workflow.execute_activity(
            activities.compute_analytics_activity,
            args=[results],
            start_to_close_timeout=timedelta(seconds=30),
        )

        executive_summary = await workflow.execute_activity(
            activities.generate_summary_activity,
            args=[len(results), len(results), 0, analytics],
            start_to_close_timeout=timedelta(seconds=30),
        )

        return await workflow.execute_activity(
            activities.persist_report_activity,
            args=[window_start, window_end, analytics, executive_summary],
            start_to_close_timeout=timedelta(seconds=30),
        )
