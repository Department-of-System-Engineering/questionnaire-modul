from enum import StrEnum


class Status(StrEnum):
    """Progress state of a response."""
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABORTED = "aborted"


class Occasion(StrEnum):
    """When a questionnaire is filled in: before, after, or between cycles."""
    PRE = "pre"
    POST = "post"
    BETWEEN_CYCLES = "between_cycles"


class HealthState(StrEnum):
    """Overall state reported by the health check."""
    OK = "ok"