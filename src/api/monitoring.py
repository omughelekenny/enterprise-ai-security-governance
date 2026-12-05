from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import ASSESS_ROLES, EDIT_ROLES, READ_ROLES, require_roles
from src.core.audit import record_audit
from src.database.database import get_db
from src.models import (
    AIAsset,
    AlertCategory,
    AlertStatus,
    AuditAction,
    FindingSeverity,
    SecurityAlert,
    User,
    UserRole,
)
from src.models.ai_asset import utcnow
from src.schemas.monitoring import (
    MonitoringSummary,
    SecurityAlertCreate,
    SecurityAlertRead,
    SecurityAlertUpdate,
)

router = APIRouter(prefix="/monitoring", tags=["AI Security Monitoring"])

ACTIVE_ALERT_STATUSES = (
    AlertStatus.OPEN,
    AlertStatus.INVESTIGATING,
    AlertStatus.CONTAINED,
)
CLOSED_ALERT_STATUSES = (
    AlertStatus.RESOLVED,
    AlertStatus.FALSE_POSITIVE,
)


def _alert_or_404(db: Session, alert_id: int) -> SecurityAlert:
    row = db.get(SecurityAlert, alert_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Security alert not found")
    return row


def _read_alert(db: Session, row: SecurityAlert) -> SecurityAlertRead:
    asset = db.get(AIAsset, row.asset_id)
    return SecurityAlertRead.model_validate(row).model_copy(
        update={"asset_name": asset.name if asset else f"Asset #{row.asset_id}"}
    )


@router.get("/summary", response_model=MonitoringSummary)
def monitoring_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    alerts = list(db.scalars(select(SecurityAlert)))
    active = [a for a in alerts if a.status in ACTIVE_ALERT_STATUSES]
    return MonitoringSummary(
        total_alerts=len(alerts),
        open_alerts=len(active),
        open_critical=sum(a.severity == FindingSeverity.CRITICAL for a in active),
        open_high=sum(a.severity == FindingSeverity.HIGH for a in active),
        resolved_alerts=sum(a.status == AlertStatus.RESOLVED for a in alerts),
        false_positives=sum(a.status == AlertStatus.FALSE_POSITIVE for a in alerts),
        by_category=dict(Counter(a.category.value for a in active)),
        by_severity=dict(Counter(a.severity.value for a in active)),
    )


@router.get("/alerts", response_model=list[SecurityAlertRead])
def list_alerts(
    asset_id: int | None = None,
    category: AlertCategory | None = None,
    severity: FindingSeverity | None = None,
    status: AlertStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(SecurityAlert).order_by(SecurityAlert.id.desc())
    if asset_id is not None:
        stmt = stmt.where(SecurityAlert.asset_id == asset_id)
    if category is not None:
        stmt = stmt.where(SecurityAlert.category == category)
    if severity is not None:
        stmt = stmt.where(SecurityAlert.severity == severity)
    if status is not None:
        stmt = stmt.where(SecurityAlert.status == status)
    return [_read_alert(db, row) for row in db.scalars(stmt)]


@router.get("/alerts/{alert_id}", response_model=SecurityAlertRead)
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    return _read_alert(db, _alert_or_404(db, alert_id))


@router.post("/alerts", response_model=SecurityAlertRead, status_code=201)
def create_alert(
    payload: SecurityAlertCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    asset = db.get(AIAsset, payload.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="AI asset not found")

    row = SecurityAlert(
        asset_id=asset.id,
        title=payload.title.strip(),
        category=payload.category,
        severity=payload.severity,
        source=payload.source.strip(),
        details=payload.details.strip(),
        reported_by=user.full_name[:120],
    )
    db.add(row)
    db.flush()
    record_audit(
        db, AuditAction.SECURITY_ALERT_CREATED, "success", actor=user,
        target_type="security_alert", target_id=row.id,
        detail=(
            f"{row.category.value} ({row.severity.value}): "
            f"'{row.title}' on {asset.name}"
        ),
    )
    db.commit()
    db.refresh(row)
    return _read_alert(db, row)


@router.patch("/alerts/{alert_id}", response_model=SecurityAlertRead)
def update_alert(
    alert_id: int,
    payload: SecurityAlertUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ASSESS_ROLES)),
):
    alert = _alert_or_404(db, alert_id)
    previous_status = alert.status
    new_status = payload.status if payload.status is not None else alert.status
    effective_severity = (
        payload.severity if payload.severity is not None else alert.severity
    )

    if new_status in CLOSED_ALERT_STATUSES:
        if (
            effective_severity == FindingSeverity.CRITICAL
            and user.role != UserRole.APPROVER
        ):
            record_audit(
                db, AuditAction.ACCESS_DENIED, "denied", actor=user,
                target_type="security_alert", target_id=alert.id,
                detail="PATCH /monitoring/alerts: closing a critical alert needs the approver role",
            )
            db.commit()
            raise HTTPException(
                status_code=403,
                detail="Only an approver can close a critical security alert.",
            )
        notes = (
            payload.closing_notes.strip()
            if payload.closing_notes is not None
            else (alert.closing_notes or "")
        )
        if len(notes) < 10:
            raise HTTPException(
                status_code=422,
                detail="Closing an alert requires written closing notes of at least 10 characters.",
            )
        alert.closed_by = user.full_name[:120]
        alert.closed_at = utcnow()
        alert.closing_notes = notes
    elif previous_status in CLOSED_ALERT_STATUSES:
        alert.closed_by = None
        alert.closed_at = None
        alert.closing_notes = None

    alert.status = new_status
    if payload.severity is not None:
        alert.severity = payload.severity
    if payload.triage_notes is not None:
        alert.triage_notes = payload.triage_notes.strip()
    alert.updated_by = user.full_name[:120]

    action = (
        AuditAction.SECURITY_ALERT_CLOSED
        if new_status in CLOSED_ALERT_STATUSES
        and previous_status not in CLOSED_ALERT_STATUSES
        else AuditAction.SECURITY_ALERT_UPDATED
    )
    record_audit(
        db, action, "success", actor=user,
        target_type="security_alert", target_id=alert.id,
        detail=(
            f"{alert.category.value} '{alert.title}': "
            f"{previous_status.value} -> {alert.status.value}"
        ),
    )
    db.commit()
    db.refresh(alert)
    return _read_alert(db, alert)
