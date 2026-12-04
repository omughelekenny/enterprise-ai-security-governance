from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.models import (
    FindingSeverity,
    FindingStatus,
    OwaspLlmCategory,
    SecurityAssessmentStatus,
)


class SecurityAssessmentCreate(BaseModel):
    asset_id: int
    title: str = Field(min_length=3, max_length=160)
    scope: str = Field(min_length=10, max_length=2000)


class SecurityAssessmentSignOff(BaseModel):
    notes: str = Field(min_length=10, max_length=2000)


class SecurityAssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    asset_name: str = ""
    title: str
    scope: str
    status: SecurityAssessmentStatus
    created_by: str
    created_at: datetime
    signed_off_by: str | None
    signed_off_at: datetime | None
    sign_off_notes: str | None
    findings_total: int = 0
    open_findings: int = 0
    open_critical: int = 0


class SecurityFindingCreate(BaseModel):
    owasp_category: OwaspLlmCategory
    title: str = Field(min_length=3, max_length=160)
    severity: FindingSeverity
    evidence: str = Field(min_length=10, max_length=2000)
    remediation: str = Field(min_length=10, max_length=2000)


class SecurityFindingUpdate(BaseModel):
    status: FindingStatus | None = None
    severity: FindingSeverity | None = None
    evidence: str | None = Field(default=None, min_length=10, max_length=2000)
    remediation: str | None = Field(default=None, min_length=10, max_length=2000)
    decision_notes: str | None = Field(default=None, min_length=10, max_length=2000)


class SecurityFindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    assessment_id: int
    owasp_category: OwaspLlmCategory
    title: str
    severity: FindingSeverity
    status: FindingStatus
    evidence: str
    remediation: str
    reported_by: str
    reported_at: datetime
    updated_by: str | None
    updated_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    decision_notes: str | None


class SecuritySummary(BaseModel):
    total_assessments: int
    in_progress: int
    signed_off: int
    total_findings: int
    open_findings: int
    open_critical: int
    open_high: int
    by_severity: dict[str, int]
    by_owasp_category: dict[str, int]
