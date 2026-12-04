from datetime import datetime

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import (
    AtlasTechnique,
    AttackOutcome,
    FindingSeverity,
    RedTeamStatus,
)


class RedTeamExercise(Base):
    """A planned adversarial red team exercise against an AI system."""

    __tablename__ = "red_team_exercises"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("ai_assets.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    objective: Mapped[str] = mapped_column(Text)
    rules_of_engagement: Mapped[str] = mapped_column(Text)
    status: Mapped[RedTeamStatus] = mapped_column(
        Enum(RedTeamStatus), default=RedTeamStatus.PLANNED, index=True
    )
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    authorized_by: Mapped[str | None] = mapped_column(String(120), default=None)
    authorized_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    authorization_notes: Mapped[str | None] = mapped_column(Text, default=None)
    completed_by: Mapped[str | None] = mapped_column(String(120), default=None)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)
    closing_notes: Mapped[str | None] = mapped_column(Text, default=None)


class RedTeamCase(Base):
    """One adversarial test case executed during an authorized red team exercise."""

    __tablename__ = "red_team_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("red_team_exercises.id"), index=True
    )
    atlas_technique: Mapped[AtlasTechnique] = mapped_column(
        Enum(AtlasTechnique), index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    attack_summary: Mapped[str] = mapped_column(Text)
    observed_result: Mapped[str] = mapped_column(Text)
    outcome: Mapped[AttackOutcome] = mapped_column(Enum(AttackOutcome), index=True)
    severity: Mapped[FindingSeverity] = mapped_column(
        Enum(FindingSeverity), index=True
    )
    recommended_fix: Mapped[str] = mapped_column(Text)
    recorded_by: Mapped[str] = mapped_column(String(120))
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
