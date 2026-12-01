from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.database.database import get_db
from src.models import AuditAction, AuditLog, User, UserRole
from src.schemas.audit import AuditLogRead

router = APIRouter(prefix="/audit-log", tags=["Audit Log (admin only, read only)"])


@router.get("", response_model=list[AuditLogRead])
def read_audit_log(
    action: AuditAction | None = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.ADMIN)),
):
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if action:
        stmt = stmt.where(AuditLog.action == action.value)
    return list(db.scalars(stmt))
