from typing import Any

from fastapi import APIRouter, status
from sqlalchemy import select

from ..database import DbSession
from ..models.questionnaire_versions import QuestionnaireVersion
from ..models.schemas import QuestionnaireList
#from src.auth import get_api_key

router = APIRouter()

@router.get("/questionnaires",
            responses={status.HTTP_401_UNAUTHORIZED: {"description": "Missing or invalid API key"}})
def get_questionnaires(db: DbSession) -> QuestionnaireList:
    """Return all available questionnaires, each once, with its uploaded
    versions (oldest to newest) and their languages. The questionnaire's name
    is taken from its latest version.
    """
    questionnaire_versions = db.scalars(
        select(QuestionnaireVersion).order_by(
            QuestionnaireVersion.questionnaire_id,
            QuestionnaireVersion.created_at
        )
    ).all()

    questionnaires_by_id: dict[str, dict[str, Any]] = {}
    for questionnaire_version in questionnaire_versions:
        questionnaire = questionnaires_by_id.setdefault(
            questionnaire_version.questionnaire_id,
            {
                "id": questionnaire_version.questionnaire_id,
                "name": questionnaire_version.name,
                "versions": [],
            }
        )
        questionnaire["name"] = questionnaire_version.name
        questionnaire["versions"].append({
            "version": questionnaire_version.version,
            "languages": list(questionnaire_version.languages)
        })

    return QuestionnaireList.model_validate({"questionnaires": list(questionnaires_by_id.values())})