from datetime import datetime

from sqlalchemy import String, Text, event
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow


class AuditLogImmutable(Exception):
    """Raised when code tries to change or delete an audit row."""


class AuditLog(Base):
    """Append-only record of who did what. Never store passwords or tokens here."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, index=True
    )
    action: Mapped[str] = mapped_column(String(40), index=True)
    outcome: Mapped[str] = mapped_column(String(20))  # success | failure | denied
    actor_user_id: Mapped[int | None] = mapped_column(default=None)
    actor_username: Mapped[str | None] = mapped_column(String(50), default=None)
    actor_role: Mapped[str | None] = mapped_column(String(20), default=None)
    target_type: Mapped[str | None] = mapped_column(String(40), default=None)
    target_id: Mapped[int | None] = mapped_column(default=None)
    detail: Mapped[str | None] = mapped_column(Text, default=None)


@event.listens_for(AuditLog, "before_update")
def _refuse_update(mapper, connection, target):
    raise AuditLogImmutable("Audit log rows cannot be changed")


@event.listens_for(AuditLog, "before_delete")
def _refuse_delete(mapper, connection, target):
    raise AuditLogImmutable("Audit log rows cannot be deleted")
