from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.models.enums import (
    ApprovalStatus,
    DataSensitivity,
    LifecycleStage,
    RiskLevel,
)

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
DeploymentEnvironment = Literal[
    "on-premises", "private-cloud", "public-cloud", "hybrid"
]


class AIAssetBase(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid")

    name: str = Field(min_length=3, max_length=120)
    business_purpose: str = Field(min_length=10)
    department: str = Field(min_length=2, max_length=80)
    owner_name: str = Field(min_length=2, max_length=120)
    owner_email: str = Field(pattern=EMAIL_PATTERN, max_length=160)
    model_name: str = Field(min_length=2, max_length=120)
    model_provider: str = Field(min_length=2, max_length=80)
    deployment_environment: DeploymentEnvironment
    data_sensitivity: DataSensitivity = DataSensitivity.INTERNAL
    risk_level: RiskLevel = RiskLevel.MEDIUM
    lifecycle_stage: LifecycleStage = LifecycleStage.PROPOSED


class AIAssetCreate(AIAssetBase):
    pass


class AIAssetUpdate(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), extra="forbid")

    name: str | None = Field(default=None, min_length=3, max_length=120)
    business_purpose: str | None = Field(default=None, min_length=10)
    department: str | None = Field(default=None, min_length=2, max_length=80)
    owner_name: str | None = Field(default=None, min_length=2, max_length=120)
    owner_email: str | None = Field(default=None, pattern=EMAIL_PATTERN, max_length=160)
    model_name: str | None = Field(default=None, min_length=2, max_length=120)
    model_provider: str | None = Field(default=None, min_length=2, max_length=80)
    deployment_environment: DeploymentEnvironment | None = None
    data_sensitivity: DataSensitivity | None = None
    risk_level: RiskLevel | None = None
    lifecycle_stage: LifecycleStage | None = None


class AIAssetRead(AIAssetBase):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    id: int
    approval_status: ApprovalStatus
    approved_by: str | None
    approved_at: datetime | None
    approval_notes: str | None
    created_at: datetime
    updated_at: datetime


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ApprovalStatus
    approved_by: str = Field(min_length=3, max_length=120)
    notes: str = Field(min_length=10)

    @field_validator("decision")
    @classmethod
    def must_be_a_real_decision(cls, value: ApprovalStatus) -> ApprovalStatus:
        if value == ApprovalStatus.PENDING_REVIEW:
            raise ValueError(
                "decision must be approved, conditionally_approved or rejected"
            )
        return value


class AssetSummary(BaseModel):
    total: int
    by_risk_level: dict[str, int]
    by_approval_status: dict[str, int]
    by_department: dict[str, int]
