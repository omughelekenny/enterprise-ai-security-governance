from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.models import AlertCategory, AlertStatus, FindingSeverity


class SecurityAlertCreate(BaseModel):
    asset_id: int
    title: str = Field(min_length=3, max_length=160)
    category: AlertCategory
    severity: FindingSeverity
    source: str = Field(min_length=2, max_length=120)
    details: str = Field(min_length=10, max_length=2000)


class SecurityAlertUpdate(BaseModel):
    status: AlertStatus | None = None
    severity: FindingSeverity | None = None
    triage_notes: str | None = Field(default=None, min_length=10, max_length=2000)
    closing_notes: str | None = Field(default=None, min_length=10, max_length=2000)


class SecurityAlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    asset_name: str = ""
    title: str
    category: AlertCategory
    severity: FindingSeverity
    status: AlertStatus
    source: str
    details: str
    triage_notes: str | None
    reported_by: str
    reported_at: datetime
    updated_by: str | None
    updated_at: datetime
    closed_by: str | None
    closed_at: datetime | None
    closing_notes: str | None


class MonitoringSummary(BaseModel):
    total_alerts: int
    open_alerts: int
    open_critical: int
    open_high: int
    resolved_alerts: int
    false_positives: int
    by_category: dict[str, int]
    by_severity: dict[str, int]
