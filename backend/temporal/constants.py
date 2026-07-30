"""Shared between the Worker (which polls this queue) and the Client (which
submits work to it, added in a later checkpoint) - must match on both sides
or nothing gets picked up."""

TASK_QUEUE = "feedback-classification-queue"
TEMPORAL_ADDRESS = "localhost:7233"
