from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.api.deps import ASSESS_ROLES, READ_ROLES, require_roles
from src.core.audit import record_audit
from src.database.database import get_db
from src.models import (
    AIAsset,
    AssessmentStatus,
    AuditAction,
    ComplianceAssessment,
    ComplianceFramework,
    FrameworkRequirement,
    Policy,
    PolicyStatus,
    RequirementScope,
    User,
    UserRole,
)
from src.models.ai_asset import utcnow
from src.schemas.compliance import (
    AssessmentRead,
    AssessmentWrite,
    FrameworkCoverage,
    FrameworkRead,
    RequirementRead,
    SystemCoverage,
)

router = APIRouter(prefix="/compliance", tags=["Compliance Mapping (self-assessment)"])

# Claiming a requirement is met (or does not apply) is a decision for an approver.
SIGN_OFF_STATUSES = {AssessmentStatus.MET, AssessmentStatus.NOT_APPLICABLE}


def _refuse(db: Session, user: User, requirement_id: int, reason: str):
    """A rule blocked an approver. Record the refusal, then tell the caller."""
    record_audit(
        db, AuditAction.APPROVAL_REFUSED, "denied", actor=user,
        target_type="requirement", target_id=requirement_id,
        detail=f"assessment refused: {reason}",
    )
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


def _tally(statuses: list[AssessmentStatus], total: int) -> dict:
    counts = {status: 0 for status in AssessmentStatus}
    for status in statuses:
        counts[status] += 1
    not_applicable = counts[AssessmentStatus.NOT_APPLICABLE]
    applicable = total - not_applicable
    met = counts[AssessmentStatus.MET]
    return dict(
        total=total,
        met=met,
        partially_met=counts[AssessmentStatus.PARTIALLY_MET],
        not_met=counts[AssessmentStatus.NOT_MET],
        not_applicable=not_applicable,
        not_assessed=max(total - len(statuses), 0),
        percent_met=round(100 * met / applicable) if applicable > 0 else 0,
    )


# ---------------------------------------------------------------------------
# Reference data (read only: loaded by the seed script)
# ---------------------------------------------------------------------------
@router.get("/frameworks", response_model=list[FrameworkRead])
def list_frameworks(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    counts = dict(
        db.execute(
            select(FrameworkRequirement.framework_id, func.count()).group_by(
                FrameworkRequirement.framework_id
            )
        ).all()
    )
    result = []
    for framework in db.scalars(select(ComplianceFramework).order_by(ComplianceFramework.id)):
        item = FrameworkRead.model_validate(framework)
        result.append(item.model_copy(update={"requirement_count": counts.get(framework.id, 0)}))
    return result


@router.get("/frameworks/{code}/requirements", response_model=list[RequirementRead])
def list_requirements(
    code: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    framework = db.scalar(
        select(ComplianceFramework).where(ComplianceFramework.code == code)
    )
    if framework is None:
        raise HTTPException(status_code=404, detail="Framework not found")
    stmt = (
        select(FrameworkRequirement)
        .where(FrameworkRequirement.framework_id == framework.id)
        .order_by(FrameworkRequirement.id)
    )
    return list(db.scalars(stmt))


# ---------------------------------------------------------------------------
# Assessments
# ---------------------------------------------------------------------------
@router.get("/assessments", response_model=list[AssessmentRead])
def list_assessments(
    framework: str | None = None,
    asset_id: int | None = None,
    requirement_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(ComplianceAssessment).order_by(ComplianceAssessment.id)
    if framework:
        stmt = (
            stmt.join(
                FrameworkRequirement,
                FrameworkRequirement.id == ComplianceAssessment.requirement_id,
            )
            .join(
                ComplianceFramework,
                ComplianceFramework.id == FrameworkRequirement.framework_id,
            )
            .where(ComplianceFramework.code == framework)
        )
    if asset_id is not None:
        stmt = stmt.where(ComplianceAssessment.asset_id == asset_id)
    if requirement_id is not None:
        stmt = stmt.where(ComplianceAssessment.requirement_id == requirement_id)
    return list(db.scalars(stmt))


@router.put("/assessments", response_model=AssessmentRead)
def record_assessment(
    payload: AssessmentWrite,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ASSESS_ROLES)),
):
    signing_off = payload.status in SIGN_OFF_STATUSES
    if signing_off and user.role != UserRole.APPROVER:
        record_audit(
            db, AuditAction.ACCESS_DENIED, "denied", actor=user,
            target_type="requirement", target_id=payload.requirement_id,
            detail=f"PUT /compliance/assessments: setting '{payload.status.value}' needs the approver role",
        )
        db.commit()
        raise HTTPException(
            status_code=403,
            detail="Only an approver can mark a requirement met or not applicable.",
        )

    requirement = db.get(FrameworkRequirement, payload.requirement_id)
    if requirement is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    framework = db.get(ComplianceFramework, requirement.framework_id)

    if requirement.scope == RequirementScope.SYSTEM and payload.asset_id is None:
        raise HTTPException(
            status_code=422,
            detail="This requirement is assessed on each AI system, so asset_id is required.",
        )
    if requirement.scope == RequirementScope.ORGANISATION and payload.asset_id is not None:
        raise HTTPException(
            status_code=422,
            detail="This requirement is assessed once for the whole bank, so leave asset_id empty.",
        )

    asset = None
    if payload.asset_id is not None:
        asset = db.get(AIAsset, payload.asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail="AI asset not found")

    if payload.policy_id is not None:
        policy = db.get(Policy, payload.policy_id)
        if policy is None:
            raise HTTPException(status_code=404, detail="Policy not found")
        if payload.status == AssessmentStatus.MET and policy.status != PolicyStatus.ACTIVE:
            _refuse(
                db, user, requirement.id,
                "Only an active policy can be evidence that a requirement is met.",
            )

    row = db.scalar(
        select(ComplianceAssessment).where(
            ComplianceAssessment.requirement_id == requirement.id,
            ComplianceAssessment.asset_id == payload.asset_id,
        )
    )
    previous = row.status if row is not None else None
    # An analyst's write replaces a signed-off status, which clears the sign-off.
    reset = previous in SIGN_OFF_STATUSES and not signing_off

    if row is None:
        row = ComplianceAssessment(
            requirement_id=requirement.id,
            asset_id=payload.asset_id,
            status=payload.status,
            evidence=payload.evidence,
            policy_id=payload.policy_id,
            assessed_by=user.full_name[:120],
        )
        db.add(row)
        response.status_code = 201
    else:
        row.status = payload.status
        row.evidence = payload.evidence
        row.policy_id = payload.policy_id
        row.assessed_by = user.full_name[:120]

    if signing_off:
        row.decided_by = user.full_name[:120]  # from the login, never from the request
        row.decided_at = utcnow()
    else:
        row.decided_by = None
        row.decided_at = None

    db.flush()
    target = asset.name if asset is not None else "whole bank"
    record_audit(
        db,
        AuditAction.ASSESSMENT_SIGNED_OFF if signing_off else AuditAction.ASSESSMENT_RECORDED,
        "success", actor=user,
        target_type="assessment", target_id=row.id,
        detail=(
            f"{framework.code} {requirement.ref} on {target}: "
            f"{previous.value if previous else 'new'} -> {payload.status.value}; "
            f"sign-off reset: {reset}"
        ),
    )
    db.commit()
    db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Coverage (plain counting, no AI)
# ---------------------------------------------------------------------------
@router.get("/coverage", response_model=list[FrameworkCoverage])
def coverage(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    frameworks = list(db.scalars(select(ComplianceFramework).order_by(ComplianceFramework.id)))
    requirements = list(db.scalars(select(FrameworkRequirement)))
    assessments = list(db.scalars(select(ComplianceAssessment)))
    assets = list(db.scalars(select(AIAsset).order_by(AIAsset.id)))

    result = []
    for framework in frameworks:
        mine = [r for r in requirements if r.framework_id == framework.id]
        org_ids = {r.id for r in mine if r.scope == RequirementScope.ORGANISATION}
        sys_ids = {r.id for r in mine if r.scope == RequirementScope.SYSTEM}

        all_statuses = [
            a.status for a in assessments
            if a.requirement_id in org_ids and a.asset_id is None
        ]
        systems = []
        for asset in assets:
            statuses = [
                a.status for a in assessments
                if a.requirement_id in sys_ids and a.asset_id == asset.id
            ]
            all_statuses += statuses
            systems.append(
                SystemCoverage(
                    asset_id=asset.id, asset_name=asset.name,
                    **_tally(statuses, len(sys_ids)),
                )
            )
        total = len(org_ids) + len(sys_ids) * len(assets)
        result.append(
            FrameworkCoverage(
                code=framework.code, name=framework.name, version=framework.version,
                systems=systems, **_tally(all_statuses, total),
            )
        )
    return result
