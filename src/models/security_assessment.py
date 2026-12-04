from datetime import datetime

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import (
    FindingSeverity,
    FindingStatus,
    OwaspLlmCategory,
    SecurityAssessmentStatus,
)


class SecurityAssessment(Base):
    """One hands-on security test run against an AI system."""

    __tablename__ = "security_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("ai_assets.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    scope: Mapped[str] = mapped_column(Text)
    status: Mapped[SecurityAssessmentStatus] = mapped_column(
        Enum(SecurityAssessmentStatus),
        default=SecurityAssessmentStatus.IN_PROGRESS,
        index=True,
    )
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    signed_off_by: Mapped[str | None] = mapped_column(String(120), default=None)
    signed_off_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    sign_off_notes: Mapped[str | None] = mapped_column(Text, default=None)


class SecurityFinding(Base):
    """A single OWASP LLM weakness recorded during a security assessment."""

    __tablename__ = "security_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(
        ForeignKey("security_assessments.id"), index=True
    )
    owasp_category: Mapped[OwaspLlmCategory] = mapped_column(
        Enum(OwaspLlmCategory), index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity), index=True
    )
    status: Mapped[FindingStatus] = mapped_column(
        Enum(FindingStatus), default=FindingStatus.OPEN, index=True
    )
    evidence: Mapped[str] = mapped_column(Text)
    remediation: Mapped[str] = mapped_column(Text)
    reported_by: Mapped[str] = mapped_column(String(120))
    reported_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_by: Mapped[str | None] = mapped_column(String(120), default=None)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow
    )
    decided_by: Mapped[str | None] = mapped_column(String(120), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    decision_notes: Mapped[str | None] = mapped_column(Text, default=None)
