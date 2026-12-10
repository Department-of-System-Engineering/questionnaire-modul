from typing import Annotated

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy import select

from src.database import DbSession
from src.models.api_key import ApiKey

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

def verify_api_key(
        api_key_hash: Annotated[str | None, Security(_api_key_header)],
        db: DbSession,
    ) -> ApiKey:
    """Check the `X-API-KEY` header and return the matching active API key row.
    Used as a dependency, so the endpoint never runs if this raises. The header
    value is compared directly with the stored `key_hash`.

    Args:
        api_key_hash: Value of the `X-API-KEY` header (injected).
        db: Database session (injected).
    Returns:
        The active ApiKey row that matches the header.
    Raises:
        HTTPException: 401 if the header is missing or no active key matches it.
    """
    if not api_key_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is missing",
        )
    api_key = db.scalar(
        select(ApiKey).where(
            ApiKey.key_hash == api_key_hash,
            ApiKey.active.is_(True),
        )
    )
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    return api_key


VerifiedApiKey = Annotated[ApiKey, Depends(verify_api_key)]
