from datetime import datetime, timezone

from sqlalchemy import Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.enums import (
    ApprovalStatus,
    DataSensitivity,
    LifecycleStage,
    RiskLevel,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AIAsset(Base):
    __tablename__ = "ai_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    business_purpose: Mapped[str] = mapped_column(Text)
    department: Mapped[str] = mapped_column(String(80), index=True)
    owner_name: Mapped[str] = mapped_column(String(120))
    owner_email: Mapped[str] = mapped_column(String(160))
    model_name: Mapped[str] = mapped_column(String(120))
    model_provider: Mapped[str] = mapped_column(String(80))
    deployment_environment: Mapped[str] = mapped_column(String(40))
    data_sensitivity: Mapped[DataSensitivity] = mapped_column(
        Enum(DataSensitivity), default=DataSensitivity.INTERNAL
    )
    risk_level: Mapped[RiskLevel] = mapped_column(
        Enum(RiskLevel), default=RiskLevel.MEDIUM
    )
    lifecycle_stage: Mapped[LifecycleStage] = mapped_column(
        Enum(LifecycleStage), default=LifecycleStage.PROPOSED
    )
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus), default=ApprovalStatus.PENDING_REVIEW
    )
    approved_by: Mapped[str | None] = mapped_column(String(120), default=None)
    approved_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), default=None
    )
    approval_notes: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )
