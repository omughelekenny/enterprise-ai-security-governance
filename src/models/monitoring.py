from datetime import datetime

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import AlertCategory, AlertStatus, FindingSeverity


class SecurityAlert(Base):
    """A runtime AI security monitoring alert for an AI system."""

    __tablename__ = "security_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("ai_assets.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[AlertCategory] = mapped_column(Enum(AlertCategory), index=True)
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity), index=True
    )
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus), default=AlertStatus.OPEN, index=True
    )
    source: Mapped[str] = mapped_column(String(120))
    details: Mapped[str] = mapped_column(Text)
    triage_notes: Mapped[str | None] = mapped_column(Text, default=None)
    reported_by: Mapped[str] = mapped_column(String(120))
    reported_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(120), default=None)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )
    closed_by: Mapped[str | None] = mapped_column(String(120), default=None)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    closing_notes: Mapped[str | None] = mapped_column(Text, default=None)
