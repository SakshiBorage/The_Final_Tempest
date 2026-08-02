"""
The Workflow - durable orchestration logic. Must be deterministic and
replayable: it may only call Activities (real work), never talk to OpenAI
directly, never use real wall-clock time/randomness itself.

`imports_passed_through()` below tells Temporal's sandbox "these imports
touch non-deterministic things (env vars, an OpenAI client) at import time,
but we're only using them for their function/type REFERENCES here, not
executing their bodies inside the workflow" - it's what lets a workflow file
safely reference activity functions.

ClassifyBatchWorkflow processes tickets ONE AT A TIME, IN ORDER - a plain
sequential loop, same behavior as today's Python for-loop. No child
workflows, no concurrency - that's deliberately out of scope for this pass.
"""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from reports import REPORT_WINDOW_DAYS
    from schemas import ClassificationResult
    from temporal import activities


@workflow.defn
class ClassifyBatchWorkflow:
    @workflow.run
    async def run(self, tickets: list[dict], total_rows: int, skipped: int) -> dict:
        results: list[ClassificationResult] = []
        csv_batch_id = workflow.info().workflow_id  # already unique per upload

        for ticket in tickets:  # SEQUENTIAL - one at a time, in order
            try:
                result = await workflow.execute_activity(
                    activities.classify_activity,
                    args=[ticket["ticket_id"], ticket["feedback"]],
                    start_to_close_timeout=timedelta(seconds=30),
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
            except Exception as e:
                # Retries (if any applied) are exhausted, or the failure was
                # non-retryable. Same safe shape classifier.py's classify()
                # would have returned - just decided here instead, after
                # Temporal actually tried to recover the transient case.
                workflow.logger.warning(
                    f"ticket {ticket['ticket_id']} classification failed: {e}"
                )
                result = ClassificationResult.fallback(ticket["ticket_id"])
            results.append(result)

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
