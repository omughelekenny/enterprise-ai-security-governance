from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.models import (
    AtlasTechnique,
    AttackOutcome,
    FindingSeverity,
    RedTeamStatus,
)


class RedTeamExerciseCreate(BaseModel):
    asset_id: int
    title: str = Field(min_length=3, max_length=160)
    objective: str = Field(min_length=10, max_length=2000)
    rules_of_engagement: str = Field(min_length=10, max_length=2000)


class RedTeamDecisionNotes(BaseModel):
    notes: str = Field(min_length=10, max_length=2000)


class RedTeamExerciseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    asset_name: str = ""
    title: str
    objective: str
    rules_of_engagement: str
    status: RedTeamStatus
    created_by: str
    created_at: datetime
    authorized_by: str | None
    authorized_at: datetime | None
    authorization_notes: str | None
    completed_by: str | None
    completed_at: datetime | None
    closing_notes: str | None
    cases_total: int = 0
    cases_succeeded: int = 0
    cases_partially_bypassed: int = 0
    cases_blocked: int = 0


class RedTeamCaseCreate(BaseModel):
    atlas_technique: AtlasTechnique
    title: str = Field(min_length=3, max_length=160)
    attack_summary: str = Field(min_length=10, max_length=2000)
    observed_result: str = Field(min_length=10, max_length=2000)
    outcome: AttackOutcome
    severity: FindingSeverity
    recommended_fix: str = Field(min_length=10, max_length=2000)


class RedTeamCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    exercise_id: int
    atlas_technique: AtlasTechnique
    title: str
    attack_summary: str
    observed_result: str
    outcome: AttackOutcome
    severity: FindingSeverity
    recommended_fix: str
    recorded_by: str
    recorded_at: datetime


class RedTeamSummary(BaseModel):
    total_exercises: int
    planned: int
    authorized: int
    completed: int
    total_cases: int
    succeeded: int
    partially_bypassed: int
    blocked: int
    bypassed_by_atlas: dict[str, int]
