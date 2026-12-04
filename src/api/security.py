from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import APPROVE_ROLES, ASSESS_ROLES, EDIT_ROLES, READ_ROLES, require_roles
from src.core.audit import record_audit
from src.database.database import get_db
from src.models import (
    AIAsset,
    AuditAction,
    FindingSeverity,
    FindingStatus,
    OwaspLlmCategory,
    SecurityAssessment,
    SecurityAssessmentStatus,
    SecurityFinding,
    User,
    UserRole,
)
from src.models.ai_asset import utcnow
from src.schemas.security import (
    SecurityAssessmentCreate,
    SecurityAssessmentRead,
    SecurityAssessmentSignOff,
    SecurityFindingCreate,
    SecurityFindingRead,
    SecurityFindingUpdate,
    SecuritySummary,
)

router = APIRouter(prefix="/security", tags=["AI Security Assessment (OWASP LLM)"])

ACTIVE_FINDING_STATUSES = (FindingStatus.OPEN, FindingStatus.IN_REMEDIATION)


def _assessment_or_404(db: Session, assessment_id: int) -> SecurityAssessment:
    row = db.get(SecurityAssessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Security assessment not found")
    return row


def _read_assessment(db: Session, row: SecurityAssessment) -> SecurityAssessmentRead:
    asset = db.get(AIAsset, row.asset_id)
    findings = list(
        db.scalars(
            select(SecurityFinding).where(SecurityFinding.assessment_id == row.id)
        )
    )
    open_items = [f for f in findings if f.status in ACTIVE_FINDING_STATUSES]
    open_crit = sum(f.severity == FindingSeverity.CRITICAL for f in open_items)
    return SecurityAssessmentRead.model_validate(row).model_copy(
        update={
            "asset_name": asset.name if asset else f"Asset #{row.asset_id}",
            "findings_total": len(findings),
            "open_findings": len(open_items),
            "open_critical": open_crit,
        }
    )


def _refuse(db: Session, user: User, assessment: SecurityAssessment, reason: str):
    """A rule blocked an approver. Record the refusal, then tell the caller."""
    record_audit(
        db, AuditAction.APPROVAL_REFUSED, "denied", actor=user,
        target_type="security_assessment", target_id=assessment.id,
        detail=f"security sign-off refused: {reason}",
    )
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.get("/summary", response_model=SecuritySummary)
def security_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    assessments = list(db.scalars(select(SecurityAssessment)))
    findings = list(db.scalars(select(SecurityFinding)))
    open_items = [f for f in findings if f.status in ACTIVE_FINDING_STATUSES]
    return SecuritySummary(
        total_assessments=len(assessments),
        in_progress=sum(a.status == SecurityAssessmentStatus.IN_PROGRESS for a in assessments),
        signed_off=sum(a.status == SecurityAssessmentStatus.SIGNED_OFF for a in assessments),
        total_findings=len(findings),
        open_findings=len(open_items),
        open_critical=sum(f.severity == FindingSeverity.CRITICAL for f in open_items),
        open_high=sum(f.severity == FindingSeverity.HIGH for f in open_items),
        by_severity=dict(Counter(f.severity.value for f in open_items)),
        by_owasp_category=dict(Counter(f.owasp_category.value for f in open_items)),
    )


@router.get("/assessments", response_model=list[SecurityAssessmentRead])
def list_assessments(
    asset_id: int | None = None,
    status: SecurityAssessmentStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(SecurityAssessment).order_by(SecurityAssessment.id.desc())
    if asset_id is not None:
        stmt = stmt.where(SecurityAssessment.asset_id == asset_id)
    if status is not None:
        stmt = stmt.where(SecurityAssessment.status == status)
    return [_read_assessment(db, row) for row in db.scalars(stmt)]


@router.post("/assessments", response_model=SecurityAssessmentRead, status_code=201)
def create_assessment(
    payload: SecurityAssessmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    asset = db.get(AIAsset, payload.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="AI asset not found")

    row = SecurityAssessment(
        asset_id=asset.id,
        title=payload.title.strip(),
        scope=payload.scope.strip(),
        created_by=user.full_name[:120],
    )
    db.add(row)
    db.flush()
    record_audit(
        db, AuditAction.SECURITY_ASSESSMENT_CREATED, "success", actor=user,
        target_type="security_assessment", target_id=row.id,
        detail=f"started '{row.title}' on {asset.name}",
    )
    db.commit()
    db.refresh(row)
    return _read_assessment(db, row)


@router.get("/assessments/{assessment_id}", response_model=SecurityAssessmentRead)
def get_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    return _read_assessment(db, _assessment_or_404(db, assessment_id))


@router.post("/assessments/{assessment_id}/sign-off", response_model=SecurityAssessmentRead)
def sign_off_assessment(
    assessment_id: int,
    payload: SecurityAssessmentSignOff,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*APPROVE_ROLES)),
):
    row = _assessment_or_404(db, assessment_id)
    if row.status != SecurityAssessmentStatus.IN_PROGRESS:
        _refuse(db, user, row, "This security assessment is already signed off.")

    open_critical = list(
        db.scalars(
            select(SecurityFinding).where(
                SecurityFinding.assessment_id == row.id,
                SecurityFinding.severity == FindingSeverity.CRITICAL,
                SecurityFinding.status.in_(ACTIVE_FINDING_STATUSES),
            )
        )
    )
    if open_critical:
        _refuse(
            db, user, row,
            "Cannot sign off while critical findings remain open or in remediation. "
            "Resolve them or record formal risk acceptance first.",
        )

    row.status = SecurityAssessmentStatus.SIGNED_OFF
    row.signed_off_by = user.full_name[:120]  # from the login, never from the request
    row.signed_off_at = utcnow()
    row.sign_off_notes = payload.notes.strip()
    record_audit(
        db, AuditAction.SECURITY_ASSESSMENT_SIGNED_OFF, "success", actor=user,
        target_type="security_assessment", target_id=row.id,
        detail=f"signed off '{row.title}'",
    )
    db.commit()
    db.refresh(row)
    return _read_assessment(db, row)


@router.get("/findings", response_model=list[SecurityFindingRead])
def list_findings(
    assessment_id: int | None = None,
    asset_id: int | None = None,
    owasp_category: OwaspLlmCategory | None = None,
    severity: FindingSeverity | None = None,
    status: FindingStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(SecurityFinding).order_by(SecurityFinding.id.desc())
    if asset_id is not None:
        stmt = stmt.join(
            SecurityAssessment,
            SecurityAssessment.id == SecurityFinding.assessment_id,
        ).where(SecurityAssessment.asset_id == asset_id)
    if assessment_id is not None:
        stmt = stmt.where(SecurityFinding.assessment_id == assessment_id)
    if owasp_category is not None:
        stmt = stmt.where(SecurityFinding.owasp_category == owasp_category)
    if severity is not None:
        stmt = stmt.where(SecurityFinding.severity == severity)
    if status is not None:
        stmt = stmt.where(SecurityFinding.status == status)
    return list(db.scalars(stmt))


@router.post(
    "/assessments/{assessment_id}/findings",
    response_model=SecurityFindingRead,
    status_code=201,
)
def add_finding(
    assessment_id: int,
    payload: SecurityFindingCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    assessment = _assessment_or_404(db, assessment_id)
    if assessment.status == SecurityAssessmentStatus.SIGNED_OFF:
        raise HTTPException(
            status_code=409,
            detail="Cannot add findings to a signed-off assessment. Start a new assessment instead.",
        )

    finding = SecurityFinding(
        assessment_id=assessment.id,
        owasp_category=payload.owasp_category,
        title=payload.title.strip(),
        severity=payload.severity,
        evidence=payload.evidence.strip(),
        remediation=payload.remediation.strip(),
        reported_by=user.full_name[:120],
    )
    db.add(finding)
    db.flush()
    record_audit(
        db, AuditAction.SECURITY_FINDING_CREATED, "success", actor=user,
        target_type="security_finding", target_id=finding.id,
        detail=(
            f"{finding.owasp_category.value} ({finding.severity.value}): "
            f"'{finding.title}' in assessment #{assessment.id}"
        ),
    )
    db.commit()
    db.refresh(finding)
    return finding


@router.patch("/findings/{finding_id}", response_model=SecurityFindingRead)
def update_finding(
    finding_id: int,
    payload: SecurityFindingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ASSESS_ROLES)),
):
    finding = db.get(SecurityFinding, finding_id)
    if finding is None:
        raise HTTPException(status_code=404, detail="Security finding not found")

    assessment = _assessment_or_404(db, finding.assessment_id)
    if assessment.status == SecurityAssessmentStatus.SIGNED_OFF:
        raise HTTPException(
            status_code=409,
            detail="Findings in a signed-off assessment cannot be changed.",
        )

    previous_status = finding.status
    new_status = payload.status if payload.status is not None else finding.status

    if new_status == FindingStatus.ACCEPTED_RISK:
        if user.role != UserRole.APPROVER:
            record_audit(
                db, AuditAction.ACCESS_DENIED, "denied", actor=user,
                target_type="security_finding", target_id=finding.id,
                detail="PATCH /security/findings: marking accepted_risk needs the approver role",
            )
            db.commit()
            raise HTTPException(
                status_code=403,
                detail="Only an approver can mark a finding as accepted risk.",
            )
        notes = (
            payload.decision_notes.strip()
            if payload.decision_notes is not None
            else (finding.decision_notes or "")
        )
        if len(notes) < 10:
            raise HTTPException(
                status_code=422,
                detail="Accepting risk requires written notes of at least 10 characters.",
            )
        finding.decided_by = user.full_name[:120]
        finding.decided_at = utcnow()
        finding.decision_notes = notes
    elif previous_status == FindingStatus.ACCEPTED_RISK:
        finding.decided_by = None
        finding.decided_at = None
        finding.decision_notes = None

    finding.status = new_status
    if payload.severity is not None:
        finding.severity = payload.severity
    if payload.evidence is not None:
        finding.evidence = payload.evidence.strip()
    if payload.remediation is not None:
        finding.remediation = payload.remediation.strip()
    finding.updated_by = user.full_name[:120]

    record_audit(
        db, AuditAction.SECURITY_FINDING_UPDATED, "success", actor=user,
        target_type="security_finding", target_id=finding.id,
        detail=(
            f"{finding.owasp_category.value} '{finding.title}': "
            f"{previous_status.value} -> {finding.status.value}"
        ),
    )
    db.commit()
    db.refresh(finding)
    return finding
