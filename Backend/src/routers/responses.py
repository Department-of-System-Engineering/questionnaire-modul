import secrets
import uuid
from fastapi import APIRouter, HTTPException, Path, Query, status
from sqlalchemy import select, and_, func, update
from sqlalchemy.orm import Session
from typing import Annotated, Any

from ..auth import VerifiedApiKey
from ..models.schemas import StartResponseResult, StartResponseRequest, GroupResponses, ResponseStatus, Answers, Event, SubmitAnswersRequest
from ..models.enums import Occasion, Status
from ..models.response import Response
from ..models.questionnaire_versions import QuestionnaireVersion
from ..models.api_key import ApiKey
from ..models.response_event import ResponseEvent
from ..database import DbSession
from Validator.answer_validator import collect_answer_errors

router = APIRouter()

#region helpers

#GET /responses/{id}/answers.
#GET /responses
def _build_answers(
        questionnaire_response: Response,
        questionnaire_version: QuestionnaireVersion,
        api_key: ApiKey) -> Answers:
    """Build one `Answers` object, shared by `GET /responses/{id}/answers` and
    `GET /responses` so both return the same structure. The stored answers
    must already match the `Answer` schema.

    Args:
        questionnaire_response: The response row.
        questionnaire_version: The exact version the response belongs to.
        api_key: The API key row referenced by `questionnaire_response.api_key_id`.
    Returns:
        The validated `Answers` object.
    """
    return Answers.model_validate({
        "response_id": str(questionnaire_response.id),
        "questionnaire": {
            "id": questionnaire_version.questionnaire_id,
            "name": questionnaire_version.name,
            "version": questionnaire_version.version,
            "hash": questionnaire_version.hash,
        },
        "source": api_key.name,
        "participant_pseudonym": questionnaire_response.participant_pseudonym,
        "session_ref": questionnaire_response.session_ref,
        "group_ref": questionnaire_response.group_ref,                
        "status": questionnaire_response.status,
        "answers": questionnaire_response.answers
    })

#GET /responses/{id}
#POST /responses/{id}/abort
def _build_response_status(questionnaire_response: Response) -> ResponseStatus:
    """Build the `ResponseStatus` returned by the status and abort endpoints.

    Args:
        questionnaire_response: The response row.
    Returns:
        The response's id, status, start time and end time.
    """
    return ResponseStatus.model_validate({
        "response_id": str(questionnaire_response.id),
        "status": questionnaire_response.status,
        "started_at": questionnaire_response.started_at,
        "ended_at": questionnaire_response.ended_at,
    })

#GET /responses/{id}
#POST /responses/{id}/abort
#GET /responses/{id}/answers
#GET /responses/{id}/events
def _get_response_or_404(
        db: Session,
        response_id: str) -> Response:
    """Load a response by id, or raise 404. A malformed (non-UUID) id also
    gives 404, not FastAPI's 422.

    Args:
        db: Database session.
        response_id: The response_id from the URL path.
    Returns:
        The matching Response row.
    Raises:
        HTTPException: 404 if the id is malformed or no response has it.
    """
    try:
        response_uuid = uuid.UUID(response_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Response not found",
        )
    questionnaire_response = db.get(Response, response_uuid)
    if questionnaire_response is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Response not found",
        )
    return questionnaire_response

#POST /responses/{questionnaire_id}
def _find_questionnaire_version(
    db: Session,
    questionnaire_id: str,
    version: str | None,
) -> QuestionnaireVersion:
    """Find the requested version of a questionnaire, or its latest one.

    Args:
        db: Database session.
        questionnaire_id: The questionnaire's id.
        version: The requested version, or `None` for the latest uploaded one.
    Returns:
        The matching QuestionnaireVersion row.
    Raises:
        HTTPException: 404 if the questionnaire or the version does not exist.
    """
    stmt = select(QuestionnaireVersion).where(
        QuestionnaireVersion.questionnaire_id == questionnaire_id
    )
    if version:
        stmt = stmt.where(QuestionnaireVersion.version == version)
    questionnaire_version = db.scalars(stmt.order_by(QuestionnaireVersion.created_at.desc())).first()

    if questionnaire_version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Questionnaire or version not found",
        )
    return questionnaire_version

#POST /responses/{questionnaire_id}
def _validate_start_request(
    start_request: StartResponseRequest,
    questionnaire_version: QuestionnaireVersion,
) -> None:
    """Check that a start request fits the questionnaire version it targets.

    Args:
        start_request: The request body sent by the client.
        questionnaire_version: The version the response will be started for.
    Raises:
        HTTPException: 400 if the language is not available, or if `occasion`
            is `between_cycles` and no `cycle_number` is given.
    """
    if start_request.language not in questionnaire_version.languages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Language '{start_request.language}' is not available",
        )
    if start_request.occasion == Occasion.BETWEEN_CYCLES and start_request.cycle_number is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="cycle_number is required for between_cycles",
        )

def _ensure_answers_valid(
    definition: dict[str, Any],
    answers: list[dict[str, Any]],
) -> None:
    """Raise 400 listing every problem if the answers do not fit the questionnaire definition.

    Args:
        definition: The questionnaire definition of the response's version.
        answers: The submitted answers as plain dicts.
    Raises:
        HTTPException: 400 with the list of pointer/message errors.
    """
    validation_errors = collect_answer_errors(definition, answers)
    if validation_errors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=validation_errors,
        )
#endregion

#region endpoints

_BAD_REQUEST = {status.HTTP_400_BAD_REQUEST: {"description": "Bad request"}}
_UNAUTHORIZED = {status.HTTP_401_UNAUTHORIZED: {"description": "Missing or invalid API key"}}
_RESPONSE_NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"description": "Response not found"}}

@router.post("/responses/{questionnaire_id}",
            status_code=status.HTTP_201_CREATED,
            responses={**_BAD_REQUEST, **_UNAUTHORIZED,
                        status.HTTP_404_NOT_FOUND: {"description": "Questionnaire not found"}
                    })
def submit_response(
    questionnaire_id: Annotated[str, Path(pattern=r"^[a-z0-9_]+$")],
    start_request: StartResponseRequest,
    db: DbSession,
    api_key: VerifiedApiKey,
) -> StartResponseResult:
    """Start a new response (status `in_progress`) for the questionnaire in the
    path and return its full definition. If no `version` is sent, the latest
    uploaded version is used, and the response is tied to that exact version.
    """
    questionnaire_version = _find_questionnaire_version(db, questionnaire_id, start_request.version)
    _validate_start_request(start_request, questionnaire_version)

    questionnaire_response = Response(
        questionnaire_id=questionnaire_version.questionnaire_id,
        version=questionnaire_version.version,
        participant_pseudonym=start_request.participant_pseudonym,
        session_ref=start_request.session_ref,
        group_ref=start_request.group_ref,
        language=start_request.language,
        occasion=start_request.occasion,
        cycle_number=start_request.cycle_number if start_request.occasion == Occasion.BETWEEN_CYCLES else None,
        seed=secrets.randbits(63),
        api_key_id=api_key.id,
    )
    db.add(questionnaire_response)
    db.commit()
    db.refresh(questionnaire_response)

    return StartResponseResult.model_validate({
        "response_id": str(questionnaire_response.id),
        "status": questionnaire_response.status,
        "questionnaire": questionnaire_version.definition,
    })


@router.get("/responses",
            responses={**_BAD_REQUEST, **_UNAUTHORIZED})
def get_responses(
    group_ref: Annotated[str, Query()],
    db: DbSession,
) -> GroupResponses:
    """Return all responses started with the given `group_ref`, in start-time
    order and whatever their status. Each item has the same structure as
    `GET /responses/{id}/answers`. An empty group returns an empty list.
    """
    stmt = (
        select(Response, QuestionnaireVersion, ApiKey)
        .join(
            QuestionnaireVersion,
            and_(
                QuestionnaireVersion.questionnaire_id == Response.questionnaire_id,
                QuestionnaireVersion.version == Response.version,
            ),
        )
        .join(ApiKey, ApiKey.id == Response.api_key_id)
        .where(Response.group_ref == group_ref)
        .order_by(Response.started_at)
    )

    rows = db.execute(stmt).all()

    return GroupResponses(
        group_ref=group_ref,
        responses=[
            _build_answers(questionnaire_response, questionnaire_version, api_key)
            for questionnaire_response, questionnaire_version, api_key in rows
        ],
    )


@router.get("/responses/{id}",
            responses={**_UNAUTHORIZED, **_RESPONSE_NOT_FOUND})
def get_response_by_id(
    id: str,
    db: DbSession,
) -> ResponseStatus:
    """Return the status of a response with its start and end time (`ended_at`
    is `null` while it is running). A malformed id also gives 404.
    """
    questionnaire_response = _get_response_or_404(db, id)
    return _build_response_status(questionnaire_response)


@router.get("/responses/{id}/answers",
            responses={**_UNAUTHORIZED, **_RESPONSE_NOT_FOUND})
def get_answers(
    id: str,
    db: DbSession,
) -> Answers:
    """Return the answers given so far in a response, with the exact
    questionnaire version that was filled in and the name of the API key that
    started it (`source`). A running response may have no answers yet.
    """
    questionnaire_response = _get_response_or_404(db, id)
    questionnaire_version = db.get(QuestionnaireVersion, (questionnaire_response.questionnaire_id, questionnaire_response.version))
    api_key = db.get(ApiKey, questionnaire_response.api_key_id)

    return _build_answers(questionnaire_response, questionnaire_version, api_key)


@router.post("/responses/{id}/abort",
            responses={**_UNAUTHORIZED, **_RESPONSE_NOT_FOUND,
                        status.HTTP_409_CONFLICT: {"description": "Response already completed or aborted"}
                    })
def abort_response(
    id: str,
    db: DbSession,
) -> ResponseStatus:
    """Abort a running response: set its status to `aborted` and record the end
    time. Answers already given are kept. Only `in_progress` responses can be
    aborted; completed or already aborted ones are never modified.
    """
    questionnaire_response = _get_response_or_404(db, id)

    result = db.execute(
        update(Response)
        .where(Response.id == questionnaire_response.id, Response.status == Status.IN_PROGRESS)
        .values(status=Status.ABORTED, ended_at=func.now())
    )
    db.commit()
    db.refresh(questionnaire_response)

    if result.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Response is already {questionnaire_response.status}",
        )
    return _build_response_status(questionnaire_response)


@router.get("/responses/{id}/events",
            responses={**_UNAUTHORIZED, **_RESPONSE_NOT_FOUND})
def get_events(
    id: str,
    db: DbSession,
) -> list[Event]:
    """Return the events of a response, sorted by UTC time with the monotonic
    clock as tiebreaker.
    """
    questionnaire_response = _get_response_or_404(db, id)

    events = db.scalars(
        select(ResponseEvent)
        .where(ResponseEvent.response_id == questionnaire_response.id)
        .order_by(ResponseEvent.t_utc_ns, ResponseEvent.t_mono_ns)
        ).all()

    return [Event.model_validate(event, from_attributes=True) for event in events]


@router.put("/responses/{id}/answers",
            responses={**_BAD_REQUEST, **_UNAUTHORIZED, **_RESPONSE_NOT_FOUND,
                        status.HTTP_409_CONFLICT: {"description": "Response already completed or aborted"}
                    })
def update_answers(
    id: str,
    answers_request: SubmitAnswersRequest,
    db: DbSession,
) -> ResponseStatus:
    """Replace the answers of a running response with the submitted ones, after
    checking them against the questionnaire version the response belongs to.
    Only `in_progress` responses can be updated; others are never modified.
    """
    questionnaire_response = _get_response_or_404(db, id)
    questionnaire_version = db.get(
        QuestionnaireVersion,
        (questionnaire_response.questionnaire_id, questionnaire_response.version),
    )
    answers = [answer.model_dump(mode="json") for answer in answers_request.answers]
    _ensure_answers_valid(questionnaire_version.definition, answers)

    result = db.execute(
        update(Response)
        .where(Response.id == questionnaire_response.id, Response.status == Status.IN_PROGRESS)
        .values(answers=answers)
    )
    db.commit()
    db.refresh(questionnaire_response)

    if result.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Response is already {questionnaire_response.status}",
        )
    return _build_response_status(questionnaire_response)

#endregion
#TODO: Add endpoint to submit a response as completed, with final answers.