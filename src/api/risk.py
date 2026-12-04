from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import APPROVE_ROLES, EDIT_ROLES, READ_ROLES, require_roles
from src.core.audit import record_audit
from src.database.database import get_db
from src.models import (
    AIAsset,
    ApprovalStatus,
    AuditAction,
    RiskAssessment,
    RiskAssessmentStatus,
    User,
)
from src.models.ai_asset import utcnow
from src.risk_engine.scoring import evaluate_asset_risk, evaluate_portfolio_risk
from src.schemas.risk import (
    AssetRiskProfile,
    PortfolioRiskSummary,
    RiskAssessmentCreate,
    RiskAssessmentDecision,
    RiskAssessmentRead,
)

router = APIRouter(prefix="/risk", tags=["AI Risk Intelligence"])


def _asset_or_404(db: Session, asset_id: int) -> AIAsset:
    asset = db.get(AIAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="AI asset not found")
    return asset


def _refuse(db: Session, user: User, assessment: RiskAssessment, reason: str):
    """A rule blocked an approver. Record the refusal, then tell the caller."""
    record_audit(
        db, AuditAction.APPROVAL_REFUSED, "denied", actor=user,
        target_type="risk_assessment", target_id=assessment.id,
        detail=f"risk assessment decision refused: {reason}",
    )
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.get("/portfolio", response_model=PortfolioRiskSummary)
def portfolio_risk(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    return evaluate_portfolio_risk(db)


@router.get("/assets/{asset_id}", response_model=AssetRiskProfile)
def asset_risk(
    asset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    asset = _asset_or_404(db, asset_id)
    return evaluate_asset_risk(db, asset)


@router.get("/assessments", response_model=list[RiskAssessmentRead])
def list_assessments(
    asset_id: int | None = None,
    status: RiskAssessmentStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(RiskAssessment).order_by(RiskAssessment.id.desc())
    if asset_id is not None:
        stmt = stmt.where(RiskAssessment.asset_id == asset_id)
    if status is not None:
        stmt = stmt.where(RiskAssessment.status == status)
    return list(db.scalars(stmt))


@router.post(
    "/assets/{asset_id}/assessments",
    response_model=RiskAssessmentRead,
    status_code=201,
)
def create_risk_assessment(
    asset_id: int,
    payload: RiskAssessmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    asset = _asset_or_404(db, asset_id)
    pending = db.scalar(
        select(RiskAssessment).where(
            RiskAssessment.asset_id == asset.id,
            RiskAssessment.status == RiskAssessmentStatus.PENDING_REVIEW,
        )
    )
    if pending is not None:
        raise HTTPException(
            status_code=409,
            detail="This AI system already has a risk assessment waiting for review.",
        )

    profile = evaluate_asset_risk(db, asset)
    row = RiskAssessment(
        asset_id=asset.id,
        engine_version=profile.engine_version,
        total_score=profile.total_score,
        inherent_score=profile.inherent_score,
        governance_score=profile.governance_score,
        compliance_score=profile.compliance_score,
        computed_risk_level=profile.computed_risk_level,
        previous_risk_level=asset.risk_level,
        proposed_risk_level=payload.proposed_risk_level,
        factors=[f.model_dump() for f in profile.factors],
        rationale=payload.rationale,
        assessed_by=user.full_name[:120],
    )
    db.add(row)
    db.flush()
    record_audit(
        db, AuditAction.RISK_ASSESSMENT_CREATED, "success", actor=user,
        target_type="risk_assessment", target_id=row.id,
        detail=(
            f"{asset.name}: score={row.total_score}/100 ({row.computed_risk_level.value}); "
            f"proposed {row.previous_risk_level.value} -> {row.proposed_risk_level.value}"
        ),
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/assessments/{assessment_id}/decision", response_model=RiskAssessmentRead)
def decide_risk_assessment(
    assessment_id: int,
    payload: RiskAssessmentDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*APPROVE_ROLES)),
):
    row = db.get(RiskAssessment, assessment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Risk assessment not found")
    if row.status != RiskAssessmentStatus.PENDING_REVIEW:
        _refuse(
            db, user, row,
            "Only a pending risk assessment can be accepted or rejected.",
        )

    decision_status = RiskAssessmentStatus(payload.decision)
    row.status = decision_status
    row.decided_by = user.full_name[:120]  # from the login, never from the request
    row.decided_at = utcnow()
    row.decision_notes = payload.notes

    asset = db.get(AIAsset, row.asset_id)
    approval_reset = False
    if decision_status == RiskAssessmentStatus.ACCEPTED and asset is not None:
        risk_changed = asset.risk_level != row.proposed_risk_level
        asset.risk_level = row.proposed_risk_level
        approved_states = (
            ApprovalStatus.APPROVED,
            ApprovalStatus.CONDITIONALLY_APPROVED,
        )
        if risk_changed and asset.approval_status in approved_states:
            asset.approval_status = ApprovalStatus.PENDING_REVIEW
            asset.approved_by = None
            asset.approved_at = None
            asset.approval_notes = None
            approval_reset = True

    asset_label = asset.name if asset is not None else f"asset #{row.asset_id}"
    record_audit(
        db, AuditAction.RISK_ASSESSMENT_DECIDED, "success", actor=user,
        target_type="risk_assessment", target_id=row.id,
        detail=(
            f"{asset_label}: decision={decision_status.value}; "
            f"proposed={row.proposed_risk_level.value}; "
            f"approval reset: {approval_reset}"
        ),
    )
    db.commit()
    db.refresh(row)
    return row
