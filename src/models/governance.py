from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import PolicyCategory, PolicyStatus, ResponsibilityType


class Policy(Base):
    """A written rule for AI. Only a named approver can make it active."""

    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    category: Mapped[PolicyCategory] = mapped_column(Enum(PolicyCategory))
    version: Mapped[int] = mapped_column(default=1)
    status: Mapped[PolicyStatus] = mapped_column(
        Enum(PolicyStatus), default=PolicyStatus.DRAFT, index=True
    )
    body: Mapped[str] = mapped_column(Text)
    owner_role: Mapped[str] = mapped_column(String(120))
    applies_to_all: Mapped[bool] = mapped_column(Boolean, default=False)
    review_due: Mapped[date | None] = mapped_column(Date, default=None)
    created_by: Mapped[str] = mapped_column(String(120))
    # Filled in by the approver's login when the policy is activated or retired.
    decided_by: Mapped[str | None] = mapped_column(String(120), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    decision_notes: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )


class PolicyAsset(Base):
    """Link table: this policy applies to this AI system."""

    __tablename__ = "policy_assets"

    policy_id: Mapped[int] = mapped_column(
        ForeignKey("policies.id"), primary_key=True
    )
    asset_id: Mapped[int] = mapped_column(
        ForeignKey("ai_assets.id"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Responsibility(Base):
    """One RACI assignment, attached to exactly one AI system or one policy."""

    __tablename__ = "responsibilities"
    __table_args__ = (
        CheckConstraint(
            "(asset_id IS NULL) != (policy_id IS NULL)",
            name="ck_responsibility_one_target",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    responsibility_type: Mapped[ResponsibilityType] = mapped_column(
        Enum(ResponsibilityType), index=True
    )
    assignee_name: Mapped[str] = mapped_column(String(120))
    assignee_title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    asset_id: Mapped[int | None] = mapped_column(
        ForeignKey("ai_assets.id"), index=True, default=None
    )
    policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("policies.id"), index=True, default=None
    )
    assigned_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
