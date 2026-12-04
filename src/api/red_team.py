from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import APPROVE_ROLES, EDIT_ROLES, READ_ROLES, require_roles
from src.core.audit import record_audit
from src.database.database import get_db
from src.models import (
    AIAsset,
    AtlasTechnique,
    AttackOutcome,
    AuditAction,
    FindingSeverity,
    RedTeamCase,
    RedTeamExercise,
    RedTeamStatus,
    User,
)
from src.models.ai_asset import utcnow
from src.schemas.red_team import (
    RedTeamCaseCreate,
    RedTeamCaseRead,
    RedTeamDecisionNotes,
    RedTeamExerciseCreate,
    RedTeamExerciseRead,
    RedTeamSummary,
)

router = APIRouter(prefix="/red-team", tags=["AI Red Teaming (MITRE ATLAS)"])


def _exercise_or_404(db: Session, exercise_id: int) -> RedTeamExercise:
    row = db.get(RedTeamExercise, exercise_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Red team exercise not found")
    return row


def _read_exercise(db: Session, row: RedTeamExercise) -> RedTeamExerciseRead:
    asset = db.get(AIAsset, row.asset_id)
    cases = list(
        db.scalars(select(RedTeamCase).where(RedTeamCase.exercise_id == row.id))
    )
    return RedTeamExerciseRead.model_validate(row).model_copy(
        update={
            "asset_name": asset.name if asset else f"Asset #{row.asset_id}",
            "cases_total": len(cases),
            "cases_succeeded": sum(c.outcome == AttackOutcome.SUCCEEDED for c in cases),
            "cases_partially_bypassed": sum(
                c.outcome == AttackOutcome.PARTIALLY_BYPASSED for c in cases
            ),
            "cases_blocked": sum(c.outcome == AttackOutcome.BLOCKED for c in cases),
        }
    )


def _refuse(db: Session, user: User, exercise: RedTeamExercise, action: str, reason: str):
    """A rule blocked an approver. Record the refusal, then tell the caller."""
    record_audit(
        db, AuditAction.APPROVAL_REFUSED, "denied", actor=user,
        target_type="red_team_exercise", target_id=exercise.id,
        detail=f"red team {action} refused: {reason}",
    )
    db.commit()
    raise HTTPException(status_code=409, detail=reason)


@router.get("/summary", response_model=RedTeamSummary)
def red_team_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    exercises = list(db.scalars(select(RedTeamExercise)))
    cases = list(db.scalars(select(RedTeamCase)))
    bypassed = [
        c for c in cases
        if c.outcome in (AttackOutcome.SUCCEEDED, AttackOutcome.PARTIALLY_BYPASSED)
    ]
    return RedTeamSummary(
        total_exercises=len(exercises),
        planned=sum(e.status == RedTeamStatus.PLANNED for e in exercises),
        authorized=sum(e.status == RedTeamStatus.AUTHORIZED for e in exercises),
        completed=sum(e.status == RedTeamStatus.COMPLETED for e in exercises),
        total_cases=len(cases),
        succeeded=sum(c.outcome == AttackOutcome.SUCCEEDED for c in cases),
        partially_bypassed=sum(
            c.outcome == AttackOutcome.PARTIALLY_BYPASSED for c in cases
        ),
        blocked=sum(c.outcome == AttackOutcome.BLOCKED for c in cases),
        bypassed_by_atlas=dict(Counter(c.atlas_technique.value for c in bypassed)),
    )


@router.get("/exercises", response_model=list[RedTeamExerciseRead])
def list_exercises(
    asset_id: int | None = None,
    status: RedTeamStatus | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(RedTeamExercise).order_by(RedTeamExercise.id.desc())
    if asset_id is not None:
        stmt = stmt.where(RedTeamExercise.asset_id == asset_id)
    if status is not None:
        stmt = stmt.where(RedTeamExercise.status == status)
    return [_read_exercise(db, row) for row in db.scalars(stmt)]


@router.post("/exercises", response_model=RedTeamExerciseRead, status_code=201)
def plan_exercise(
    payload: RedTeamExerciseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    asset = db.get(AIAsset, payload.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="AI asset not found")

    row = RedTeamExercise(
        asset_id=asset.id,
        title=payload.title.strip(),
        objective=payload.objective.strip(),
        rules_of_engagement=payload.rules_of_engagement.strip(),
        created_by=user.full_name[:120],
    )
    db.add(row)
    db.flush()
    record_audit(
        db, AuditAction.RED_TEAM_EXERCISE_PLANNED, "success", actor=user,
        target_type="red_team_exercise", target_id=row.id,
        detail=f"planned '{row.title}' on {asset.name}",
    )
    db.commit()
    db.refresh(row)
    return _read_exercise(db, row)


@router.get("/exercises/{exercise_id}", response_model=RedTeamExerciseRead)
def get_exercise(
    exercise_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    return _read_exercise(db, _exercise_or_404(db, exercise_id))


@router.post("/exercises/{exercise_id}/authorize", response_model=RedTeamExerciseRead)
def authorize_exercise(
    exercise_id: int,
    payload: RedTeamDecisionNotes,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*APPROVE_ROLES)),
):
    row = _exercise_or_404(db, exercise_id)
    if row.status != RedTeamStatus.PLANNED:
        _refuse(
            db, user, row, "authorize",
            "Only a planned red team exercise can be authorized.",
        )

    row.status = RedTeamStatus.AUTHORIZED
    row.authorized_by = user.full_name[:120]  # from the login, never from the request
    row.authorized_at = utcnow()
    row.authorization_notes = payload.notes.strip()
    record_audit(
        db, AuditAction.RED_TEAM_EXERCISE_AUTHORIZED, "success", actor=user,
        target_type="red_team_exercise", target_id=row.id,
        detail=f"authorized '{row.title}'",
    )
    db.commit()
    db.refresh(row)
    return _read_exercise(db, row)


@router.post("/exercises/{exercise_id}/complete", response_model=RedTeamExerciseRead)
def complete_exercise(
    exercise_id: int,
    payload: RedTeamDecisionNotes,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*APPROVE_ROLES)),
):
    row = _exercise_or_404(db, exercise_id)
    if row.status != RedTeamStatus.AUTHORIZED:
        _refuse(
            db, user, row, "complete",
            "Only an authorized red team exercise can be marked completed.",
        )

    row.status = RedTeamStatus.COMPLETED
    row.completed_by = user.full_name[:120]  # from the login, never from the request
    row.completed_at = utcnow()
    row.closing_notes = payload.notes.strip()
    record_audit(
        db, AuditAction.RED_TEAM_EXERCISE_COMPLETED, "success", actor=user,
        target_type="red_team_exercise", target_id=row.id,
        detail=f"completed '{row.title}'",
    )
    db.commit()
    db.refresh(row)
    return _read_exercise(db, row)


@router.get("/cases", response_model=list[RedTeamCaseRead])
def list_cases(
    exercise_id: int | None = None,
    asset_id: int | None = None,
    atlas_technique: AtlasTechnique | None = None,
    outcome: AttackOutcome | None = None,
    severity: FindingSeverity | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ_ROLES)),
):
    stmt = select(RedTeamCase).order_by(RedTeamCase.id.desc())
    if asset_id is not None:
        stmt = stmt.join(
            RedTeamExercise,
            RedTeamExercise.id == RedTeamCase.exercise_id,
        ).where(RedTeamExercise.asset_id == asset_id)
    if exercise_id is not None:
        stmt = stmt.where(RedTeamCase.exercise_id == exercise_id)
    if atlas_technique is not None:
        stmt = stmt.where(RedTeamCase.atlas_technique == atlas_technique)
    if outcome is not None:
        stmt = stmt.where(RedTeamCase.outcome == outcome)
    if severity is not None:
        stmt = stmt.where(RedTeamCase.severity == severity)
    return list(db.scalars(stmt))


@router.post(
    "/exercises/{exercise_id}/cases",
    response_model=RedTeamCaseRead,
    status_code=201,
)
def record_case(
    exercise_id: int,
    payload: RedTeamCaseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDIT_ROLES)),
):
    exercise = _exercise_or_404(db, exercise_id)
    if exercise.status == RedTeamStatus.PLANNED:
        raise HTTPException(
            status_code=409,
            detail="An approver must authorize this exercise before test cases can be recorded.",
        )
    if exercise.status == RedTeamStatus.COMPLETED:
        raise HTTPException(
            status_code=409,
            detail="This exercise is completed and locked. Plan a new exercise for further tests.",
        )

    case = RedTeamCase(
        exercise_id=exercise.id,
        atlas_technique=payload.atlas_technique,
        title=payload.title.strip(),
        attack_summary=payload.attack_summary.strip(),
        observed_result=payload.observed_result.strip(),
        outcome=payload.outcome,
        severity=payload.severity,
        recommended_fix=payload.recommended_fix.strip(),
        recorded_by=user.full_name[:120],
    )
    db.add(case)
    db.flush()
    record_audit(
        db, AuditAction.RED_TEAM_CASE_RECORDED, "success", actor=user,
        target_type="red_team_case", target_id=case.id,
        detail=(
            f"{case.atlas_technique.value} ({case.outcome.value}, {case.severity.value}): "
            f"'{case.title}' in exercise #{exercise.id}"
        ),
    )
    db.commit()
    db.refresh(case)
    return case
