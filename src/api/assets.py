from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.database import get_db
from src.models import AIAsset, ApprovalStatus, LifecycleStage, RiskLevel
from src.schemas.ai_asset import (
    AIAssetCreate,
    AIAssetRead,
    AIAssetUpdate,
    ApprovalDecision,
    AssetSummary,
)

router = APIRouter(prefix="/assets", tags=["AI Asset Inventory"])

# Changing any of these on an approved asset invalidates the approval.
MATERIAL_FIELDS = {
    "risk_level",
    "data_sensitivity",
    "model_name",
    "model_provider",
    "deployment_environment",
}


def _get_or_404(db: Session, asset_id: int) -> AIAsset:
    asset = db.get(AIAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="AI asset not found")
    return asset


def _name_taken(db: Session, name: str) -> bool:
    return db.scalar(select(AIAsset).where(AIAsset.name == name)) is not None


@router.post("", response_model=AIAssetRead, status_code=201)
def register_asset(payload: AIAssetCreate, db: Session = Depends(get_db)):
    if _name_taken(db, payload.name):
        raise HTTPException(status_code=409, detail="An AI asset with this name exists")
    asset = AIAsset(**payload.model_dump())
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("", response_model=list[AIAssetRead])
def list_assets(
    department: str | None = None,
    risk_level: RiskLevel | None = None,
    approval_status: ApprovalStatus | None = None,
    lifecycle_stage: LifecycleStage | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(AIAsset).order_by(AIAsset.id)
    if department:
        stmt = stmt.where(AIAsset.department == department)
    if risk_level:
        stmt = stmt.where(AIAsset.risk_level == risk_level)
    if approval_status:
        stmt = stmt.where(AIAsset.approval_status == approval_status)
    if lifecycle_stage:
        stmt = stmt.where(AIAsset.lifecycle_stage == lifecycle_stage)
    return list(db.scalars(stmt))


@router.get("/summary", response_model=AssetSummary)
def inventory_summary(db: Session = Depends(get_db)):
    assets = list(db.scalars(select(AIAsset)))
    return AssetSummary(
        total=len(assets),
        by_risk_level=dict(Counter(a.risk_level.value for a in assets)),
        by_approval_status=dict(Counter(a.approval_status.value for a in assets)),
        by_department=dict(Counter(a.department for a in assets)),
    )


@router.get("/{asset_id}", response_model=AIAssetRead)
def get_asset(asset_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, asset_id)


@router.patch("/{asset_id}", response_model=AIAssetRead)
def update_asset(asset_id: int, payload: AIAssetUpdate, db: Session = Depends(get_db)):
    asset = _get_or_404(db, asset_id)
    changes = {
        k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None
    }

    new_name = changes.get("name")
    if new_name and new_name != asset.name and _name_taken(db, new_name):
        raise HTTPException(status_code=409, detail="An AI asset with this name exists")

    material_change = False
    for field, value in changes.items():
        if field in MATERIAL_FIELDS and getattr(asset, field) != value:
            material_change = True
        setattr(asset, field, value)

    approved_states = (ApprovalStatus.APPROVED, ApprovalStatus.CONDITIONALLY_APPROVED)
    if material_change and asset.approval_status in approved_states:
        asset.approval_status = ApprovalStatus.PENDING_REVIEW
        asset.approved_by = None
        asset.approved_at = None
        asset.approval_notes = None

    db.commit()
    db.refresh(asset)
    return asset


@router.post("/{asset_id}/approval", response_model=AIAssetRead)
def record_approval_decision(
    asset_id: int, decision: ApprovalDecision, db: Session = Depends(get_db)
):
    asset = _get_or_404(db, asset_id)
    if (
        asset.risk_level == RiskLevel.CRITICAL
        and decision.decision == ApprovalStatus.APPROVED
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Critical-risk assets cannot be fully approved. Use "
                "conditionally_approved with documented conditions, or rejected."
            ),
        )
    asset.approval_status = decision.decision
    asset.approved_by = decision.approved_by
    asset.approved_at = datetime.now(timezone.utc)
    asset.approval_notes = decision.notes
    db.commit()
    db.refresh(asset)
    return asset
