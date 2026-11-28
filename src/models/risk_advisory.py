from datetime import datetime

from sqlalchemy import JSON, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.database import Base
from src.database.types import UTCDateTime
from src.models.ai_asset import utcnow
from src.models.enums import RiskLevel


class AIRiskAdvisory(Base):
    """AI- or rules-generated advice. Never a human decision."""

    __tablename__ = "ai_risk_advisories"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("ai_assets.id"), index=True)
    source: Mapped[str] = mapped_column(String(20))  # "ollama" | "rules_fallback"
    generator: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str] = mapped_column(String(40))
    fallback_reason: Mapped[str | None] = mapped_column(String(40), default=None)
    summary: Mapped[str] = mapped_column(Text)
    risk_observations: Mapped[list[str]] = mapped_column(JSON)
    recommended_mitigations: Mapped[list[str]] = mapped_column(JSON)
    suggested_risk_level: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    asset_risk_level_at_generation: Mapped[RiskLevel] = mapped_column(Enum(RiskLevel))
    generated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow
    )
