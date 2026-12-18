from typing import Annotated, Any, Literal
from datetime import datetime
from pydantic import BaseModel, StringConstraints

from .enums import HealthState, Occasion, Status

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$")]
Text = dict[str, str]  # {"en": "...", "hu": "..."}

class QuestionnaireVersion(BaseModel):
    """A questionnaire version and the languages it is available in."""
    version: str
    languages: list[str]

class QuestionnaireItem(BaseModel):
    """A questionnaire with its name and available versions."""
    id: Identifier
    name: Text
    versions: list[QuestionnaireVersion]

class QuestionnaireList(BaseModel):
    """Response body listing all available questionnaires."""
    questionnaires: list[QuestionnaireItem]

class StartResponseRequest(BaseModel):
    """Request body for starting a new questionnaire response."""
    version: str | None = None
    participant_pseudonym: str
    session_ref: str | None = None
    group_ref: str | None = None
    language: str
    occasion: Occasion
    cycle_number: int | None = None

class StartResponseResult(BaseModel):
    """Result of starting a response, with the URL where it is displayed."""
    response_id: str
    status: Status
    questionnaire: dict[str, Any]

class ResponseStatus(BaseModel):
    """Current status and timing of a response."""
    response_id: str
    status: Status
    started_at: datetime
    ended_at: datetime | None = None

class QuestionnaireRef(BaseModel):
    """Reference to an exact questionnaire version, including its hash."""
    id: Identifier
    name: Text
    version: str
    hash: str

AnswerType = Literal[
    "likert", "matrix", "semantic_differential", "slider", "vas", "pictorial",
    "single_choice", "multi_choice", "dropdown", "numeric", "text_short",
    "text_long", "datetime", "ranking", "pairwise",
]

class Answer(BaseModel):
    """A participant's answer to one item, with timing and change data."""
    item: str
    type: AnswerType
    value: Any | None          # shape depends on type, null if skipped
    skipped: bool
    first_answer_ms: int | None = None
    last_answer_ms: int | None = None
    changes: int | None = None

class Answers(BaseModel):
    """All answers of one response, with its questionnaire and participant info."""
    response_id: str
    questionnaire: QuestionnaireRef
    source: str                # name of the API key that started it
    participant_pseudonym: str
    session_ref: str | None = None
    group_ref: str | None = None
    status: Status
    answers: list[Answer]

class GroupResponses(BaseModel):
    """All responses belonging to one group."""
    group_ref: str
    responses: list[Answers]

EventType = Literal[
    "questionnaire_start", "page_shown", "item_answered",
    "page_submitted", "questionnaire_end", "questionnaire_aborted"
]

class Event(BaseModel):
    """A timestamped event recorded during a response."""
    t_utc_ns: int
    t_mono_ns: int
    type: EventType
    payload: dict[str, Any]

class HealthStatus(BaseModel):
    """Result of the health check."""
    status: HealthState

class SubmitAnswersRequest(BaseModel):
    """Request body for submitting answers to a questionnaire."""
    answers: list[Answer]