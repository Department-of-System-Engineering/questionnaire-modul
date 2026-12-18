#region API imports
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from src.auth import verify_api_key
from src.routers import questionnaires, responses, dev_tools
#endregion

#region BASE_QUESTIONNAIRES imports
import hashlib
import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from Validator.questionnaire_validator import collect_validation_errors
from src.database import SessionLocal
from src.models.item import Item
from src.models.questionnaire_versions import QuestionnaireVersion
#endregion

#region base_questionnaires.json loading
# Reuse uvicorn's logger so INFO messages show up in the server output
logger = logging.getLogger("uvicorn.error")

_BASE_QUESTIONNAIRES_PATH = Path(__file__).resolve().parent.parent / "base_questionnaires.json"
_ITEM_COLUMN_KEYS = ("id", "type", "required")


def _ensure_unique_versions(questionnaires: list[dict[str, Any]]) -> None:
    """Raise ValueError if two questionnaires share the same id and version."""
    seen_questionnaire_keys: set[tuple[str, str]] = set()
    for questionnaire in questionnaires:
        questionnaire_key = (questionnaire["id"], questionnaire["version"])
        if questionnaire_key in seen_questionnaire_keys:
            raise ValueError(
                f"Questionnaire '{questionnaire_key[0]}' version '{questionnaire_key[1]}' "
                "is defined more than once"
            )
        seen_questionnaire_keys.add(questionnaire_key)


def _read_validated_questionnaires(questionnaires_path: Path) -> list[dict[str, Any]]:
    """Read the questionnaires JSON file and raise ValueError if it fails validation."""
    raw_text = questionnaires_path.read_text(encoding="utf-8-sig")
    validation_errors = collect_validation_errors(raw_text)
    if validation_errors:
        error_lines = "\n".join(
            f"  [{validation_error['pointer']}] {validation_error['message']}"
            for validation_error in validation_errors
        )
        raise ValueError(f"{questionnaires_path.name} is invalid:\n{error_lines}")

    questionnaires: list[dict[str, Any]] = json.loads(raw_text)["questionnaires"]
    _ensure_unique_versions(questionnaires)
    return questionnaires


def _hash_questionnaire(questionnaire: dict[str, Any]) -> str:
    """Return the SHA-256 hex digest of the questionnaire's canonical JSON form."""
    canonical_json = json.dumps(
        questionnaire, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _build_version_row(questionnaire: dict[str, Any]) -> QuestionnaireVersion:
    """Build the QuestionnaireVersion row holding the full questionnaire definition."""
    return QuestionnaireVersion(
        questionnaire_id=questionnaire["id"],
        version=questionnaire["version"],
        name=questionnaire["name"],
        hash=_hash_questionnaire(questionnaire),
        languages=questionnaire["languages"],
        definition=questionnaire,
    )


def _build_item_rows(questionnaire: dict[str, Any]) -> list[Item]:
    """Build one Item row per questionnaire item, numbered from 1 within its page."""
    return [
        Item(
            questionnaire_id=questionnaire["id"],
            version=questionnaire["version"],
            item_id=item["id"],
            page_id=page["id"],
            position=position,
            type=item["type"],
            required=item.get("required", False),
            definition={
                key: value for key, value in item.items() if key not in _ITEM_COLUMN_KEYS
            },
        )
        for page in questionnaire["pages"]
        for position, item in enumerate(page["items"], start=1)
    ]


def _read_stored_hashes(db: Session) -> dict[tuple[str, str], str]:
    """Return the stored hash of every questionnaire version, keyed by id and version."""
    rows = db.execute(
        select(
            QuestionnaireVersion.questionnaire_id,
            QuestionnaireVersion.version,
            QuestionnaireVersion.hash,
        )
    ).all()
    return {
        (questionnaire_id, version): stored_hash
        for questionnaire_id, version, stored_hash in rows
    }


def _select_new_questionnaires(
    questionnaires: list[dict[str, Any]],
    stored_hashes: dict[tuple[str, str], str],
) -> list[dict[str, Any]]:
    """Return the questionnaires not stored yet, raising if a stored version was edited."""
    new_questionnaires: list[dict[str, Any]] = []
    for questionnaire in questionnaires:
        questionnaire_key = (questionnaire["id"], questionnaire["version"])
        stored_hash = stored_hashes.get(questionnaire_key)
        if stored_hash is None:
            new_questionnaires.append(questionnaire)
        elif stored_hash != _hash_questionnaire(questionnaire):
            raise ValueError(
                f"Questionnaire '{questionnaire_key[0]}' version '{questionnaire_key[1]}' "
                "was changed after it was stored; bump its version instead of editing it"
            )
    return new_questionnaires


def load_base_questionnaires(db: Session, questionnaires_path: Path) -> int:
    """Validate the questionnaires JSON file and store the versions that are not in the database yet.

    Stored versions are never deleted or modified, so existing responses always keep the exact
    questionnaire they were filled in. Everything is inserted in a single transaction.

    Args:
        db: Database session used for the insert.
        questionnaires_path: Path of the JSON file with the top-level `questionnaires` list.
    Returns:
        The number of newly stored questionnaire versions.
    Raises:
        ValueError: If the file fails validation or changes an already stored version.
    """
    questionnaires = _read_validated_questionnaires(questionnaires_path)
    new_questionnaires = _select_new_questionnaires(questionnaires, _read_stored_hashes(db))
    version_rows = [_build_version_row(questionnaire) for questionnaire in new_questionnaires]
    item_rows = [
        item_row
        for questionnaire in new_questionnaires
        for item_row in _build_item_rows(questionnaire)
    ]

    try:
        db.add_all(version_rows)
        db.flush()
        db.add_all(item_rows)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    return len(version_rows)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the base questionnaires into the database before the API starts serving."""
    with SessionLocal() as db:
        stored_count = load_base_questionnaires(db, _BASE_QUESTIONNAIRES_PATH)
    logger.info("Stored %d new base questionnaire version(s)", stored_count)
    yield
#endregion

#region Application instance
app = FastAPI(title="Questionnaire Module API", version="1.0.0", lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(questionnaires.router, dependencies=[Depends(verify_api_key)], tags=["questionnaires"])
app.include_router(responses.router, dependencies=[Depends(verify_api_key)], tags=["responses"])

app.include_router(dev_tools.router, tags=["dev_tools"])
#endregion 