import logging
logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from ..models.schemas import HealthStatus
from ..models.enums import HealthState
from ..database import DbSession

from src.database import get_db

router = APIRouter()

@router.get("/dev_tools/health",
            response_model=HealthStatus,
            responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"description": "Database unavailable"}})
def health_check(db: DbSession) -> HealthStatus:
    """Check that the API is running and can reach the database.
    Runs a trivial query (`SELECT 1`). For development and monitoring, not
    part of the questionnaire API.
    """
    # Perform a simple database query to verify connectivity
    try:
        db.execute(select(1))
    except Exception:
        logger.exception("Health check failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable"
        )

    return HealthStatus(status=HealthState.OK)


