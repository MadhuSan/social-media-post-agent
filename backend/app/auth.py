"""Require the sign-in session token on endpoints that act for a user."""

from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .db.database import get_db
from .services.sessions import resolve_session


_bearer = HTTPBearer(auto_error=False)


async def get_current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> UUID:
    info = (
        await resolve_session(db, credentials.credentials) if credentials else None
    )
    if info is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return info.user_id


async def require_same_user(
    user_id: UUID,
    current_user_id: UUID = Depends(get_current_user_id),
) -> None:
    """For routes with a {user_id} path parameter."""
    if user_id != current_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only access your own account.",
        )
