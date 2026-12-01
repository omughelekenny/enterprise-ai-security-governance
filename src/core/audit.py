from sqlalchemy.orm import Session

from src.models import AuditAction, AuditLog, User


def record_audit(
    db: Session,
    action: AuditAction,
    outcome: str,
    *,
    actor: User | None = None,
    username: str | None = None,
    target_type: str | None = None,
    target_id: int | None = None,
    detail: str | None = None,
) -> None:
    """Add one row to the audit log. The caller commits.

    If there is no logged-in user (for example a failed login), pass the
    username that was typed so the attempt is still visible.
    """
    db.add(
        AuditLog(
            action=action.value,
            outcome=outcome,
            actor_user_id=actor.id if actor else None,
            actor_username=(actor.username if actor else (username or ""))[:50] or None,
            actor_role=actor.role.value if actor else None,
            target_type=target_type,
            target_id=target_id,
            detail=detail[:500] if detail else None,
        )
    )
