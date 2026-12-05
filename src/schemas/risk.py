from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.models import RiskAssessmentStatus, RiskLevel


class RiskFactor(BaseModel):
    dimension: Literal["inherent", "governance", "compliance", "security"]
    code: str
    label: str
    points: int
    max_points: int
    detail: str


class AssetRiskProfile(BaseModel):
    asset_id: int
    asset_name: str
    department: str
    engine_version: str
    total_score: int
    inherent_score: int
    governance_score: int
    compliance_score: int
    computed_risk_level: RiskLevel
    human_risk_level: RiskLevel
    rating_drift: Literal["aligned", "under_rated", "over_rated"]
    latest_ai_risk_level: RiskLevel | None = None
    ai_alignment: Literal["aligned", "ai_higher", "ai_lower", "no_advisory"]
    factors: list[RiskFactor]
    notice: str = (
        "Calculated by deterministic rules for decision support only. "
        "A named human approver must approve any change to an AI system's risk rating."
    )


class PortfolioRiskSummary(BaseModel):
    engine_version: str
    total_assets: int
    average_score: float
    highest_score: int
    by_computed_level: dict[str, int]
    under_rated_count: int
    over_rated_count: int
    aligned_count: int
    pending_assessments: int
    profiles: list[AssetRiskProfile]


class RiskAssessmentCreate(BaseModel):
    proposed_risk_level: RiskLevel
    rationale: str = Field(min_length=10, max_length=2000)


class RiskAssessmentDecision(BaseModel):
    decision: Literal["accepted", "rejected"]
    notes: str = Field(min_length=10, max_length=2000)


class RiskAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    engine_version: str
    total_score: int
    inherent_score: int
    governance_score: int
    compliance_score: int
    computed_risk_level: RiskLevel
    previous_risk_level: RiskLevel
    proposed_risk_level: RiskLevel
    factors: list[RiskFactor]
    rationale: str
    assessed_by: str
    assessed_at: datetime
    status: RiskAssessmentStatus
    decided_by: str | None
    decided_at: datetime | None
    decision_notes: str | None
