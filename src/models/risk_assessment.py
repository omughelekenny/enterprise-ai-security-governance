from datetime import datetime

from sqlalchemy import Enum, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import RiskAssessmentStatus, RiskLevel


class RiskAssessment(Base):
    """A point-in-time risk score snapshot and proposed rating awaiting human sign-off."""

    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("ai_assets.id"), index=True)
    engine_version: Mapped[str] = mapped_column(String(40))
    total_score: Mapped[int] = mapped_column(Integer)
    inherent_score: Mapped[int] = mapped_column(Integer)
    governance_score: Mapped[int] = mapped_column(Integer)
    compliance_score: Mapped[int] = mapped_column(Integer)
    computed_risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    previous_risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    proposed_risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    factors: Mapped[list[dict]] = mapped_column(JSON)
    rationale: Mapped[str] = mapped_column(Text)
    assessed_by: Mapped[str] = mapped_column(String(120))
    assessed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    status: Mapped[RiskAssessmentStatus] = mapped_column(
        Enum(RiskAssessmentStatus),
        default=RiskAssessmentStatus.PENDING_REVIEW,
        index=True,
    )
    decided_by: Mapped[str | None] = mapped_column(String(120), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    decision_notes: Mapped[str | None] = mapped_column(Text, default=None)
