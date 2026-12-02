from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.api.deps import APPROVE_ROLES, EDIT_ROLES, READ_ROLES, require_roles
from src.core.audit import record_audit
from src.database.database import get_db
from src.models import (
    AIAsset,
    AuditAction,
    Policy,
    PolicyAsset,
    PolicyCategory,
    PolicyStatus,
    Responsibility,
    ResponsibilityType,
    User,
)
from src.models.ai_asset import utcnow
from src.schemas.governance import (
    GovernanceGaps,
    NamedItem,
    OverduePolicy,
    PolicyAssetLinks,
    PolicyCreate,
    PolicyDecision,
    PolicyRead,
    PolicyUpdate,
    ResponsibilityCreate,
    ResponsibilityRead,
)

policies_router = APIRouter(prefix="/policies", tags=["AI Governance: Policies"])
responsibilities_router = APIRouter(
    prefix="/responsibilities", tags=["AI Governance: Responsibilities"]
)
governance_router = APIRouter(prefix="/governance", tags=["AI Governance: Gaps"])

# Changing any of these on an active policy cancels its approval.
MATERIAL_POLICY_FIELDS = {"body", "category", "applies_to_all"}


def _policy_or_404(db: Session, policy_id: int) -> Policy:
    policy = db.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return policy


def _linked_ids(db: Session, policy_id: int) -> list[int]:
    stmt = select(PolicyAsset.asset_id).where(PolicyAsset.policy_id == policy_id)
    return sorted(db.scalars(stmt))


def _read(db: Session, policy: Policy) -> PolicyRead:
    return PolicyRead.model_validate(policy).model_copy(
        update={"asset_ids": _linked_ids(db, policy.id)}
    )


def _refuse(db: Session, user: User, policy: Policy, action: str, reason: str):
    """A rule blocked an approver. Record the refusal, then tell the caller."""
    record_audit(
        db, AuditAction.APPROVAL_REFUSED, "denied", actor=user,
        target_type="policy", target_id=policy.id,
        detail=f"{action} refused: {reason}",
    )
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


def _reset_to_draft(policy: Policy) -> None:
    policy.status = PolicyStatus.DRAFT
    policy.version += 1
    policy.decided_by = None
    policy.decided_at = None
    policy.decision_notes = None


# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------
@policies_router.get("", response_model=list[PolicyRead])
def list_policies(
    status: PolicyStatus | None = None,
    category: PolicyCategory | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(Policy).order_by(Policy.id)
    if status:
        stmt = stmt.where(Policy.status == status)
    if category:
        stmt = stmt.where(Policy.category == category)
    return [_read(db, p) for p in db.scalars(stmt)]


@policies_router.post("", response_model=PolicyRead, status_code=201)
def create_policy(
    payload: PolicyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    if db.scalar(select(Policy).where(Policy.title == payload.title)):
        raise HTTPException(status_code=409, detail="A policy with this title exists")
    policy = Policy(**payload.model_dump(), created_by=user.full_name[:120])
    db.add(policy)
    db.flush()
    record_audit(
        db, AuditAction.POLICY_CREATED, "success", actor=user,
        target_type="policy", target_id=policy.id,
        detail=f"created draft '{policy.title}'",
    )
    db.commit()
    db.refresh(policy)
    return _read(db, policy)


@policies_router.get("/{policy_id}", response_model=PolicyRead)
def get_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    return _read(db, _policy_or_404(db, policy_id))


@policies_router.patch("/{policy_id}", response_model=PolicyRead)
def update_policy(
    policy_id: int,
    payload: PolicyUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    policy = _policy_or_404(db, policy_id)
    if policy.status == PolicyStatus.RETIRED:
        raise HTTPException(
            status_code=409,
            detail="Retired policies cannot be edited. Write a new policy instead.",
        )
    changes = {
        k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None
    }

    new_title = changes.get("title")
    if new_title and new_title != policy.title:
        if db.scalar(select(Policy).where(Policy.title == new_title)):
            raise HTTPException(status_code=409, detail="A policy with this title exists")

    material = False
    for field, value in changes.items():
        if field in MATERIAL_POLICY_FIELDS and getattr(policy, field) != value:
            material = True
        setattr(policy, field, value)

    reset = material and policy.status == PolicyStatus.ACTIVE
    if reset:
        _reset_to_draft(policy)

    record_audit(
        db, AuditAction.POLICY_UPDATED, "success", actor=user,
        target_type="policy", target_id=policy.id,
        detail=(
            f"changed fields: {', '.join(sorted(changes)) or 'none'}; "
            f"approval reset: {reset}"
        ),
    )
    db.commit()
    db.refresh(policy)
    return _read(db, policy)


@policies_router.put("/{policy_id}/assets", response_model=PolicyRead)
def set_policy_assets(
    policy_id: int,
    payload: PolicyAssetLinks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    policy = _policy_or_404(db, policy_id)
    if policy.status == PolicyStatus.RETIRED:
        raise HTTPException(
            status_code=409,
            detail="Retired policies cannot be edited. Write a new policy instead.",
        )
    wanted = set(payload.asset_ids)
    found = (
        set(db.scalars(select(AIAsset.id).where(AIAsset.id.in_(wanted))))
        if wanted
        else set()
    )
    missing = wanted - found
    if missing:
        raise HTTPException(
            status_code=404, detail=f"AI asset not found: {sorted(missing)}"
        )

    current = set(_linked_ids(db, policy.id))
    if wanted != current:
        db.execute(delete(PolicyAsset).where(PolicyAsset.policy_id == policy.id))
        for asset_id in sorted(wanted):
            db.add(PolicyAsset(policy_id=policy.id, asset_id=asset_id))
        reset = policy.status == PolicyStatus.ACTIVE
        if reset:
            _reset_to_draft(policy)
        record_audit(
            db, AuditAction.POLICY_UPDATED, "success", actor=user,
            target_type="policy", target_id=policy.id,
            detail=f"covered systems changed to {sorted(wanted)}; approval reset: {reset}",
        )
    db.commit()
    db.refresh(policy)
    return _read(db, policy)


@policies_router.post("/{policy_id}/activate", response_model=PolicyRead)
def activate_policy(
    policy_id: int,
    decision: PolicyDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*APPROVE_ROLES)),
):
    policy = _policy_or_404(db, policy_id)
    if policy.status != PolicyStatus.DRAFT:
        _refuse(db, user, policy, "activate", "Only a draft policy can be activated.")
    if not policy.applies_to_all and not _linked_ids(db, policy.id):
        _refuse(
            db, user, policy, "activate",
            "A policy must apply to all AI systems or to at least one named "
            "system before it can be activated.",
        )
    policy.status = PolicyStatus.ACTIVE
    policy.decided_by = user.full_name[:120]  # from the login, never from the request
    policy.decided_at = utcnow()
    policy.decision_notes = decision.notes
    record_audit(
        db, AuditAction.POLICY_ACTIVATED, "success", actor=user,
        target_type="policy", target_id=policy.id,
        detail=f"activated '{policy.title}' version {policy.version}",
    )
    db.commit()
    db.refresh(policy)
    return _read(db, policy)


@policies_router.post("/{policy_id}/retire", response_model=PolicyRead)
def retire_policy(
    policy_id: int,
    decision: PolicyDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*APPROVE_ROLES)),
):
    policy = _policy_or_404(db, policy_id)
    if policy.status != PolicyStatus.ACTIVE:
        _refuse(db, user, policy, "retire", "Only an active policy can be retired.")
    policy.status = PolicyStatus.RETIRED
    policy.decided_by = user.full_name[:120]
    policy.decided_at = utcnow()
    policy.decision_notes = decision.notes
    record_audit(
        db, AuditAction.POLICY_RETIRED, "success", actor=user,
        target_type="policy", target_id=policy.id,
        detail=f"retired '{policy.title}' version {policy.version}",
    )
    db.commit()
    db.refresh(policy)
    return _read(db, policy)


# ---------------------------------------------------------------------------
# Responsibilities (RACI)
# ---------------------------------------------------------------------------
@responsibilities_router.get("", response_model=list[ResponsibilityRead])
def list_responsibilities(
    asset_id: int | None = None,
    policy_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(Responsibility).order_by(Responsibility.id)
    if asset_id is not None:
        stmt = stmt.where(Responsibility.asset_id == asset_id)
    if policy_id is not None:
        stmt = stmt.where(Responsibility.policy_id == policy_id)
    return list(db.scalars(stmt))


@responsibilities_router.post("", response_model=ResponsibilityRead, status_code=201)
def assign_responsibility(
    payload: ResponsibilityCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    if payload.asset_id is not None:
        target_type, target_id = "ai_asset", payload.asset_id
        if db.get(AIAsset, target_id) is None:
            raise HTTPException(status_code=404, detail="AI asset not found")
    else:
        target_type, target_id = "policy", payload.policy_id
        if db.get(Policy, target_id) is None:
            raise HTTPException(status_code=404, detail="Policy not found")

    if payload.responsibility_type == ResponsibilityType.ACCOUNTABLE:
        existing = db.scalar(
            select(Responsibility).where(
                Responsibility.responsibility_type == ResponsibilityType.ACCOUNTABLE,
                Responsibility.asset_id == payload.asset_id,
                Responsibility.policy_id == payload.policy_id,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=409,
                detail="This target already has an accountable person. Remove them first.",
            )

    row = Responsibility(
        **payload.model_dump(), assigned_by=user.full_name[:120]
    )
    db.add(row)
    db.flush()
    record_audit(
        db, AuditAction.RESPONSIBILITY_ASSIGNED, "success", actor=user,
        target_type=target_type, target_id=target_id,
        detail=f"{row.responsibility_type.value}: {row.assignee_name}",
    )
    db.commit()
    db.refresh(row)
    return row


@responsibilities_router.delete("/{responsibility_id}")
def remove_responsibility(
    responsibility_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    row = db.get(Responsibility, responsibility_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Responsibility not found")
    if row.asset_id is not None:
        target_type, target_id = "ai_asset", row.asset_id
    else:
        target_type, target_id = "policy", row.policy_id
    record_audit(
        db, AuditAction.RESPONSIBILITY_REMOVED, "success", actor=user,
        target_type=target_type, target_id=target_id,
        detail=f"removed {row.responsibility_type.value}: {row.assignee_name}",
    )
    db.delete(row)
    db.commit()
    return {"detail": "Responsibility removed"}


# ---------------------------------------------------------------------------
# Governance gaps (plain rules, no AI)
# ---------------------------------------------------------------------------
@governance_router.get("/gaps", response_model=GovernanceGaps)
def governance_gaps(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    assets = list(db.scalars(select(AIAsset).order_by(AIAsset.id)))
    with_accountable = set(
        db.scalars(
            select(Responsibility.asset_id).where(
                Responsibility.responsibility_type == ResponsibilityType.ACCOUNTABLE,
                Responsibility.asset_id.is_not(None),
            )
        )
    )
    active = list(db.scalars(select(Policy).where(Policy.status == PolicyStatus.ACTIVE)))
    covered_by_all = any(p.applies_to_all for p in active)
    covered = set(
        db.scalars(
            select(PolicyAsset.asset_id)
            .join(Policy, Policy.id == PolicyAsset.policy_id)
            .where(Policy.status == PolicyStatus.ACTIVE)
        )
    )
    today = datetime.now(timezone.utc).date()
    return GovernanceGaps(
        assets_without_accountable=[
            NamedItem(id=a.id, name=a.name) for a in assets if a.id not in with_accountable
        ],
        assets_without_active_policy=[
            NamedItem(id=a.id, name=a.name)
            for a in assets
            if not covered_by_all and a.id not in covered
        ],
        policies_overdue_review=[
            OverduePolicy(id=p.id, title=p.title, review_due=p.review_due)
            for p in active
            if p.review_due is not None and p.review_due < today
        ],
        active_policies=len(active),
    )
