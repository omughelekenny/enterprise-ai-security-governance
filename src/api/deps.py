from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.security import hash_token
from src.database.database import get_db
from src.models import AuthSession, User, UserRole
from src.models.ai_asset import utcnow

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=401,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(credentials.credentials)
        )
    )
    if session is None or session.expires_at <= utcnow():
        raise unauthorized
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_roles(*allowed: UserRole):
    """Build a gate that only lets the listed roles through."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(
                status_code=403, detail="Your role is not allowed to do this"
            )
        return user

    return checker
