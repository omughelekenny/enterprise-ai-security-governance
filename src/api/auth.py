import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import bearer, get_current_user, require_roles
from src.core.audit import record_audit
from src.core.config import settings
from src.core.security import hash_password, hash_token, new_token, verify_password
from src.database.database import get_db
from src.models import AuditAction, AuthSession, User, UserRole
from src.models.ai_asset import utcnow
from src.schemas.auth import LoginRequest, TokenResponse, UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["Authentication"])
users_router = APIRouter(prefix="/users", tags=["User Administration"])

# Used when the username does not exist, so the answer takes about as long
# as a real check and gives nothing away.
DUMMY_HASH = hash_password("dummy-password-for-timing-only")

USERNAME_OK = re.compile(r"^[a-z0-9._-]{3,50}$")


def _typed_name(raw: str) -> str:
    """Only log what looks like a username. A mistyped password must never reach the log."""
    return raw if USERNAME_OK.fullmatch(raw) else "(invalid format)"


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    failed = HTTPException(status_code=401, detail="Invalid username or password")
    now = utcnow()
    user = db.scalar(select(User).where(User.username == payload.username))

    if user is None:
        verify_password(payload.password, DUMMY_HASH)
        record_audit(
            db, AuditAction.LOGIN_FAILED, "failure",
            username=_typed_name(payload.username), detail="unknown username",
        )
        db.commit()
        raise failed

    if user.locked_until is not None and user.locked_until > now:
        verify_password(payload.password, DUMMY_HASH)
        record_audit(
            db, AuditAction.LOGIN_FAILED, "failure", actor=user,
            detail="account is locked",
        )
        db.commit()
        raise failed

    password_ok = verify_password(payload.password, user.password_hash)
    if not password_ok or not user.is_active:
        detail = "inactive account" if password_ok else "wrong password"
        if not password_ok:
            user.failed_logins += 1
            if user.failed_logins >= settings.max_failed_logins:
                user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
                user.failed_logins = 0
                detail = "wrong password; account now locked"
        record_audit(db, AuditAction.LOGIN_FAILED, "failure", actor=user, detail=detail)
        db.commit()
        raise failed

    user.failed_logins = 0
    user.locked_until = None
    token = new_token()
    expires_at = now + timedelta(hours=settings.session_hours)
    db.add(
        AuthSession(user_id=user.id, token_hash=hash_token(token), expires_at=expires_at)
    )
    record_audit(db, AuditAction.LOGIN_SUCCESS, "success", actor=user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=token, expires_at=expires_at, user=user)


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hash_token(credentials.credentials)
        )
    )
    if session is not None:
        db.delete(session)
    record_audit(db, AuditAction.LOGOUT, "success", actor=user)
    db.commit()
    return {"detail": "Logged out"}


@users_router.post("", response_model=UserRead, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(status_code=409, detail="That username is already taken")
    user = User(
        username=payload.username,
        full_name=payload.full_name,
        role=payload.role,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()  # gives the new user an id before we log it
    record_audit(
        db, AuditAction.USER_CREATED, "success", actor=admin,
        target_type="user", target_id=user.id,
        detail=f"created {user.username} with role {user.role.value}",
    )
    db.commit()
    db.refresh(user)
    return user


@users_router.get("", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
):
    return list(db.scalars(select(User).order_by(User.id)))
