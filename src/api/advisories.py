from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai_engine.risk_advisor import build_advisory
from src.api.deps import ADVISE_ROLES, READ_ROLES, require_roles
from src.database.database import get_db
from src.models import AIAsset, AIRiskAdvisory, User
from src.schemas.advisory import AdvisoryRead

router = APIRouter(
    prefix="/assets/{asset_id}/advisories", tags=["AI Risk Advisor (advisory only)"]
)


def _asset_or_404(db: Session, asset_id: int) -> AIAsset:
    asset = db.get(AIAsset, asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="AI asset not found")
    return asset


@router.post("", response_model=AdvisoryRead, status_code=201)
def generate_advisory(
    asset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADVISE_ROLES)),
):
    asset = _asset_or_404(db, asset_id)
    advisory = build_advisory(asset)
    db.add(advisory)
    db.commit()
    db.refresh(advisory)
    return advisory


@router.get("", response_model=list[AdvisoryRead])
def advisory_history(
    asset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    _asset_or_404(db, asset_id)
    stmt = (
        select(AIRiskAdvisory)
        .where(AIRiskAdvisory.asset_id == asset_id)
        .order_by(AIRiskAdvisory.id.desc())
    )
    return list(db.scalars(stmt))
