from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.enums import PolicyCategory, PolicyStatus, ResponsibilityType


class PolicyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=5, max_length=160)
    category: PolicyCategory
    body: str = Field(min_length=20)
    owner_role: str = Field(min_length=3, max_length=120)
    applies_to_all: bool = False
    review_due: date | None = None


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=5, max_length=160)
    category: PolicyCategory | None = None
    body: str | None = Field(default=None, min_length=20)
    owner_role: str | None = Field(default=None, min_length=3, max_length=120)
    applies_to_all: bool | None = None
    review_due: date | None = None


class PolicyAssetLinks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_ids: list[int] = Field(max_length=200)


class PolicyDecision(BaseModel):
    """Used to activate or retire. The approver's name comes from the login."""

    model_config = ConfigDict(extra="forbid")

    notes: str = Field(min_length=10)


class PolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    category: PolicyCategory
    version: int
    status: PolicyStatus
    body: str
    owner_role: str
    applies_to_all: bool
    review_due: date | None
    created_by: str
    decided_by: str | None
    decided_at: datetime | None
    decision_notes: str | None
    created_at: datetime
    updated_at: datetime
    asset_ids: list[int] = []


class ResponsibilityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    responsibility_type: ResponsibilityType
    assignee_name: str = Field(min_length=3, max_length=120)
    assignee_title: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    asset_id: int | None = None
    policy_id: int | None = None

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.asset_id is None) == (self.policy_id is None):
            raise ValueError("give exactly one of asset_id or policy_id")
        return self


class ResponsibilityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    responsibility_type: ResponsibilityType
    assignee_name: str
    assignee_title: str
    description: str | None
    asset_id: int | None
    policy_id: int | None
    assigned_by: str
    created_at: datetime


class NamedItem(BaseModel):
    id: int
    name: str


class OverduePolicy(BaseModel):
    id: int
    title: str
    review_due: date


class GovernanceGaps(BaseModel):
    assets_without_accountable: list[NamedItem]
    assets_without_active_policy: list[NamedItem]
    policies_overdue_review: list[OverduePolicy]
    active_policies: int
