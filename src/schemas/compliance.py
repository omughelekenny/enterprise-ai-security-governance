from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.models.enums import AssessmentStatus, RequirementScope


class FrameworkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    version: str
    publisher: str
    source_url: str
    notes: str | None
    requirement_count: int = 0


class RequirementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    framework_id: int
    ref: str
    title: str
    description: str
    scope: RequirementScope


class AssessmentWrite(BaseModel):
    """The approver's or analyst's name comes from the login, never from here."""

    model_config = ConfigDict(extra="forbid")

    requirement_id: int
    asset_id: int | None = None
    status: AssessmentStatus
    evidence: str = Field(min_length=10, max_length=2000)
    policy_id: int | None = None


class AssessmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    requirement_id: int
    asset_id: int | None
    status: AssessmentStatus
    evidence: str
    policy_id: int | None
    assessed_by: str
    decided_by: str | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CoverageNumbers(BaseModel):
    total: int
    met: int
    partially_met: int
    not_met: int
    not_applicable: int
    not_assessed: int
    percent_met: int


class SystemCoverage(CoverageNumbers):
    asset_id: int
    asset_name: str


class FrameworkCoverage(CoverageNumbers):
    code: str
    name: str
    version: str
    systems: list[SystemCoverage]
