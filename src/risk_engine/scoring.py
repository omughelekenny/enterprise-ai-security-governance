from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models import (
    AIAsset,
    AIRiskAdvisory,
    AlertStatus,
    ApprovalStatus,
    AssessmentStatus,
    AttackOutcome,
    ComplianceAssessment,
    DataSensitivity,
    FindingSeverity,
    FindingStatus,
    FrameworkRequirement,
    LifecycleStage,
    Policy,
    PolicyAsset,
    PolicyStatus,
    RedTeamCase,
    RedTeamExercise,
    RequirementScope,
    Responsibility,
    ResponsibilityType,
    RiskAssessment,
    RiskAssessmentStatus,
    RiskLevel,
    SecurityAlert,
    SecurityAssessment,
    SecurityFinding,
)
from src.risk_engine.rules import LLM_MARKERS
from src.schemas.risk import AssetRiskProfile, PortfolioRiskSummary, RiskFactor

RISK_ENGINE_VERSION = "risk-intel-v1"

RISK_RANK = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.CRITICAL: 3,
}

SENSITIVITY_SCORES = {
    DataSensitivity.PUBLIC: 0,
    DataSensitivity.INTERNAL: 5,
    DataSensitivity.CONFIDENTIAL: 12,
    DataSensitivity.RESTRICTED: 20,
}

LIFECYCLE_SCORES = {
    LifecycleStage.RETIRED: 0,
    LifecycleStage.PROPOSED: 2,
    LifecycleStage.DEVELOPMENT: 3,
    LifecycleStage.TESTING: 5,
    LifecycleStage.PRODUCTION: 8,
}

APPROVAL_SCORES = {
    ApprovalStatus.APPROVED: 0,
    ApprovalStatus.CONDITIONALLY_APPROVED: 2,
    ApprovalStatus.PENDING_REVIEW: 5,
    ApprovalStatus.REJECTED: 5,
}

SEVERITY_POINTS = {
    FindingSeverity.LOW: 1,
    FindingSeverity.MEDIUM: 2,
    FindingSeverity.HIGH: 4,
    FindingSeverity.CRITICAL: 6,
}

ACTIVE_FINDING_STATUSES = (FindingStatus.OPEN, FindingStatus.IN_REMEDIATION)
BYPASSED_OUTCOMES = (AttackOutcome.SUCCEEDED, AttackOutcome.PARTIALLY_BYPASSED)
ACTIVE_ALERT_STATUSES = (
    AlertStatus.OPEN,
    AlertStatus.INVESTIGATING,
    AlertStatus.CONTAINED,
)


def score_to_level(score: int) -> RiskLevel:
    if score >= 75:
        return RiskLevel.CRITICAL
    if score >= 50:
        return RiskLevel.HIGH
    if score >= 25:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW


def _deployment_points(env: str) -> tuple[int, str]:
    normalised = env.strip().lower()
    if normalised in ("public-cloud", "public cloud"):
        return 12, "Runs in public cloud, adding third-party exposure and shared-responsibility risk."
    if normalised == "hybrid":
        return 7, "Hybrid deployment widens trust boundaries across environments."
    if normalised in ("on-premise", "on-premises", "on-prem", "private-cloud", "private cloud", "internal"):
        return 2, "Hosted in a bank-controlled environment with tighter network boundaries."
    return 5, f"Unclassified deployment environment ({env}); moderate baseline exposure applied."


def _compliance_factors(
    asset_id: int,
    system_req_ids: set[int],
    assessments_by_asset: dict[int, list[ComplianceAssessment]],
) -> tuple[int, list[RiskFactor]]:
    if not system_req_ids:
        return 0, [
            RiskFactor(
                dimension="compliance",
                code="compliance_no_frameworks",
                label="Compliance frameworks",
                points=0,
                max_points=30,
                detail="No system-level compliance requirements are loaded yet.",
            )
        ]

    rows = [
        a for a in assessments_by_asset.get(asset_id, [])
        if a.requirement_id in system_req_ids
    ]
    counts = Counter(a.status for a in rows)
    not_applicable = counts[AssessmentStatus.NOT_APPLICABLE]
    applicable = len(system_req_ids) - not_applicable

    if applicable <= 0:
        return 0, [
            RiskFactor(
                dimension="compliance",
                code="compliance_not_applicable",
                label="Compliance coverage",
                points=0,
                max_points=30,
                detail="All system-level requirements are marked not applicable.",
            )
        ]

    met = counts[AssessmentStatus.MET]
    not_met = counts[AssessmentStatus.NOT_MET]
    partially_met = counts[AssessmentStatus.PARTIALLY_MET]
    not_assessed = max(applicable - (met + not_met + partially_met), 0)

    pts_not_met = round(30 * not_met / applicable)
    pts_partial = round(30 * 0.5 * partially_met / applicable)
    pts_unassessed = round(30 * 0.75 * not_assessed / applicable)

    overflow = (pts_not_met + pts_partial + pts_unassessed) - 30
    if overflow > 0:
        if pts_not_met >= pts_unassessed and pts_not_met >= pts_partial:
            pts_not_met -= overflow
        elif pts_unassessed >= pts_partial:
            pts_unassessed -= overflow
        else:
            pts_partial -= overflow

    factors = [
        RiskFactor(
            dimension="compliance",
            code="compliance_not_met",
            label="Unmet controls",
            points=pts_not_met,
            max_points=30,
            detail=f"{not_met} of {applicable} applicable system requirements are marked not met.",
        ),
        RiskFactor(
            dimension="compliance",
            code="compliance_partially_met",
            label="Partially met controls",
            points=pts_partial,
            max_points=15,
            detail=f"{partially_met} of {applicable} applicable system requirements are partially met.",
        ),
        RiskFactor(
            dimension="compliance",
            code="compliance_not_assessed",
            label="Unassessed controls",
            points=pts_unassessed,
            max_points=23,
            detail=f"{not_assessed} of {applicable} applicable system requirements have no assessment yet ({met} met).",
        ),
    ]
    return pts_not_met + pts_partial + pts_unassessed, factors


def _security_factors(
    asset_id: int,
    findings_by_asset: dict[int, list[SecurityFinding]],
    red_team_by_asset: dict[int, list[RedTeamCase]],
    alerts_by_asset: dict[int, list[SecurityAlert]],
) -> tuple[int, list[RiskFactor]]:
    open_findings = findings_by_asset.get(asset_id, [])
    finding_pts = min(10, sum(SEVERITY_POINTS[f.severity] for f in open_findings))

    bypassed_cases = red_team_by_asset.get(asset_id, [])
    rt_pts = min(
        10,
        sum(5 if c.outcome == AttackOutcome.SUCCEEDED else 3 for c in bypassed_cases),
    )

    active_alerts = alerts_by_asset.get(asset_id, [])
    alert_pts = min(10, sum(SEVERITY_POINTS[a.severity] for a in active_alerts))

    factors = [
        RiskFactor(
            dimension="security",
            code="open_security_findings",
            label="Open OWASP security findings",
            points=finding_pts,
            max_points=10,
            detail=(
                f"{len(open_findings)} open OWASP LLM finding(s) awaiting remediation."
                if open_findings
                else "No open OWASP LLM security findings."
            ),
        ),
        RiskFactor(
            dimension="security",
            code="red_team_bypasses",
            label="Bypassed red team cases",
            points=rt_pts,
            max_points=10,
            detail=(
                f"{len(bypassed_cases)} MITRE ATLAS red team test case(s) bypassed controls."
                if bypassed_cases
                else "No bypassed MITRE ATLAS red team cases."
            ),
        ),
        RiskFactor(
            dimension="security",
            code="active_monitoring_alerts",
            label="Active monitoring alerts",
            points=alert_pts,
            max_points=10,
            detail=(
                f"{len(active_alerts)} active runtime security monitoring alert(s)."
                if active_alerts
                else "No active runtime security monitoring alerts."
            ),
        ),
    ]
    return finding_pts + rt_pts + alert_pts, factors


def _build_profile(
    asset: AIAsset,
    *,
    accountable_asset_ids: set[int],
    covered_by_all_policy: bool,
    policy_covered_asset_ids: set[int],
    system_req_ids: set[int],
    assessments_by_asset: dict[int, list[ComplianceAssessment]],
    latest_ai_by_asset: dict[int, RiskLevel],
    findings_by_asset: dict[int, list[SecurityFinding]],
    red_team_by_asset: dict[int, list[RedTeamCase]],
    alerts_by_asset: dict[int, list[SecurityAlert]],
) -> AssetRiskProfile:
    factors: list[RiskFactor] = []

    # 1. Inherent risk (max 45)
    sens_pts = SENSITIVITY_SCORES[asset.data_sensitivity]
    factors.append(
        RiskFactor(
            dimension="inherent",
            code="data_sensitivity",
            label="Data sensitivity",
            points=sens_pts,
            max_points=20,
            detail=f"Processes {asset.data_sensitivity.value} data.",
        )
    )

    env_pts, env_detail = _deployment_points(asset.deployment_environment)
    factors.append(
        RiskFactor(
            dimension="inherent",
            code="deployment_environment",
            label="Deployment environment",
            points=env_pts,
            max_points=12,
            detail=env_detail,
        )
    )

    stage_pts = LIFECYCLE_SCORES[asset.lifecycle_stage]
    factors.append(
        RiskFactor(
            dimension="inherent",
            code="lifecycle_stage",
            label="Lifecycle stage",
            points=stage_pts,
            max_points=8,
            detail=f"System is currently in {asset.lifecycle_stage.value} stage.",
        )
    )

    is_llm = any(marker in asset.model_name.lower() for marker in LLM_MARKERS)
    llm_pts = 5 if is_llm else 0
    factors.append(
        RiskFactor(
            dimension="inherent",
            code="probabilistic_llm",
            label="Generative / LLM behaviour",
            points=llm_pts,
            max_points=5,
            detail=(
                f"Model '{asset.model_name}' matches LLM markers (prompt injection, hallucination and leakage exposure)."
                if is_llm
                else f"Model '{asset.model_name}' does not match generative LLM markers."
            ),
        )
    )
    inherent_score = sens_pts + env_pts + stage_pts + llm_pts

    # 2. Governance risk (max 25)
    has_accountable = asset.id in accountable_asset_ids
    acct_pts = 0 if has_accountable else 10
    factors.append(
        RiskFactor(
            dimension="governance",
            code="accountable_owner",
            label="Accountable person",
            points=acct_pts,
            max_points=10,
            detail=(
                "Named accountable person is assigned."
                if has_accountable
                else "No accountable person is assigned in RACI responsibilities."
            ),
        )
    )

    has_policy = covered_by_all_policy or (asset.id in policy_covered_asset_ids)
    pol_pts = 0 if has_policy else 10
    factors.append(
        RiskFactor(
            dimension="governance",
            code="active_policy_coverage",
            label="Active policy coverage",
            points=pol_pts,
            max_points=10,
            detail=(
                "Covered by at least one active AI governance policy."
                if has_policy
                else "Not covered by any active AI governance policy."
            ),
        )
    )

    appr_pts = APPROVAL_SCORES[asset.approval_status]
    factors.append(
        RiskFactor(
            dimension="governance",
            code="approval_status",
            label="Human approval status",
            points=appr_pts,
            max_points=5,
            detail=f"Current approval status is {asset.approval_status.value}.",
        )
    )
    governance_score = acct_pts + pol_pts + appr_pts

    # 3. Compliance risk (max 30)
    compliance_score, comp_factors = _compliance_factors(
        asset.id, system_req_ids, assessments_by_asset
    )
    factors.extend(comp_factors)

    # 4. Operational security posture (open findings, red team bypasses, active alerts)
    security_score, sec_factors = _security_factors(
        asset.id, findings_by_asset, red_team_by_asset, alerts_by_asset
    )
    factors.extend(sec_factors)

    total_score = min(
        100, inherent_score + governance_score + compliance_score + security_score
    )
    computed_level = score_to_level(total_score)

    if RISK_RANK[computed_level] > RISK_RANK[asset.risk_level]:
        drift = "under_rated"
    elif RISK_RANK[computed_level] < RISK_RANK[asset.risk_level]:
        drift = "over_rated"
    else:
        drift = "aligned"

    ai_level = latest_ai_by_asset.get(asset.id)
    if ai_level is None:
        ai_alignment = "no_advisory"
    elif RISK_RANK[ai_level] > RISK_RANK[asset.risk_level]:
        ai_alignment = "ai_higher"
    elif RISK_RANK[ai_level] < RISK_RANK[asset.risk_level]:
        ai_alignment = "ai_lower"
    else:
        ai_alignment = "aligned"

    return AssetRiskProfile(
        asset_id=asset.id,
        asset_name=asset.name,
        department=asset.department,
        engine_version=RISK_ENGINE_VERSION,
        total_score=total_score,
        inherent_score=inherent_score,
        governance_score=governance_score,
        compliance_score=compliance_score,
        computed_risk_level=computed_level,
        human_risk_level=asset.risk_level,
        rating_drift=drift,
        latest_ai_risk_level=ai_level,
        ai_alignment=ai_alignment,
        factors=factors,
    )


def _load_context(db: Session, asset_id: int | None = None) -> dict:
    acct_stmt = select(Responsibility.asset_id).where(
        Responsibility.responsibility_type == ResponsibilityType.ACCOUNTABLE,
        Responsibility.asset_id.is_not(None),
    )
    if asset_id is not None:
        acct_stmt = acct_stmt.where(Responsibility.asset_id == asset_id)
    accountable_asset_ids = set(db.scalars(acct_stmt))

    active_policies = list(
        db.scalars(select(Policy).where(Policy.status == PolicyStatus.ACTIVE))
    )
    covered_by_all_policy = any(p.applies_to_all for p in active_policies)
    policy_covered_asset_ids = set(
        db.scalars(
            select(PolicyAsset.asset_id)
            .join(Policy, Policy.id == PolicyAsset.policy_id)
            .where(Policy.status == PolicyStatus.ACTIVE)
        )
    )

    system_req_ids = set(
        db.scalars(
            select(FrameworkRequirement.id).where(
                FrameworkRequirement.scope == RequirementScope.SYSTEM
            )
        )
    )

    ca_stmt = select(ComplianceAssessment).where(
        ComplianceAssessment.asset_id.is_not(None)
    )
    if asset_id is not None:
        ca_stmt = ca_stmt.where(ComplianceAssessment.asset_id == asset_id)
    assessments_by_asset: dict[int, list[ComplianceAssessment]] = {}
    for row in db.scalars(ca_stmt):
        assessments_by_asset.setdefault(row.asset_id, []).append(row)

    adv_stmt = select(AIRiskAdvisory).order_by(AIRiskAdvisory.id.desc())
    if asset_id is not None:
        adv_stmt = adv_stmt.where(AIRiskAdvisory.asset_id == asset_id)
    latest_ai_by_asset: dict[int, RiskLevel] = {}
    for adv in db.scalars(adv_stmt):
        latest_ai_by_asset.setdefault(adv.asset_id, adv.suggested_risk_level)

    # Open OWASP security findings per asset
    sf_stmt = (
        select(SecurityAssessment.asset_id, SecurityFinding)
        .join(SecurityAssessment, SecurityAssessment.id == SecurityFinding.assessment_id)
        .where(SecurityFinding.status.in_(ACTIVE_FINDING_STATUSES))
    )
    if asset_id is not None:
        sf_stmt = sf_stmt.where(SecurityAssessment.asset_id == asset_id)
    findings_by_asset: dict[int, list[SecurityFinding]] = {}
    for aid, finding in db.execute(sf_stmt):
        findings_by_asset.setdefault(aid, []).append(finding)

    # Bypassed MITRE ATLAS red team cases per asset
    rt_stmt = (
        select(RedTeamExercise.asset_id, RedTeamCase)
        .join(RedTeamExercise, RedTeamExercise.id == RedTeamCase.exercise_id)
        .where(RedTeamCase.outcome.in_(BYPASSED_OUTCOMES))
    )
    if asset_id is not None:
        rt_stmt = rt_stmt.where(RedTeamExercise.asset_id == asset_id)
    red_team_by_asset: dict[int, list[RedTeamCase]] = {}
    for aid, case in db.execute(rt_stmt):
        red_team_by_asset.setdefault(aid, []).append(case)

    # Active runtime monitoring alerts per asset
    al_stmt = select(SecurityAlert).where(
        SecurityAlert.status.in_(ACTIVE_ALERT_STATUSES)
    )
    if asset_id is not None:
        al_stmt = al_stmt.where(SecurityAlert.asset_id == asset_id)
    alerts_by_asset: dict[int, list[SecurityAlert]] = {}
    for alert in db.scalars(al_stmt):
        alerts_by_asset.setdefault(alert.asset_id, []).append(alert)

    return dict(
        accountable_asset_ids=accountable_asset_ids,
        covered_by_all_policy=covered_by_all_policy,
        policy_covered_asset_ids=policy_covered_asset_ids,
        system_req_ids=system_req_ids,
        assessments_by_asset=assessments_by_asset,
        latest_ai_by_asset=latest_ai_by_asset,
        findings_by_asset=findings_by_asset,
        red_team_by_asset=red_team_by_asset,
        alerts_by_asset=alerts_by_asset,
    )


def evaluate_asset_risk(db: Session, asset: AIAsset) -> AssetRiskProfile:
    ctx = _load_context(db, asset_id=asset.id)
    return _build_profile(asset, **ctx)


def evaluate_portfolio_risk(db: Session) -> PortfolioRiskSummary:
    assets = list(db.scalars(select(AIAsset).order_by(AIAsset.id)))
    ctx = _load_context(db)
    profiles = [_build_profile(a, **ctx) for a in assets]
    profiles.sort(key=lambda p: (-p.total_score, p.asset_id))

    pending = len(
        list(
            db.scalars(
                select(RiskAssessment.id).where(
                    RiskAssessment.status == RiskAssessmentStatus.PENDING_REVIEW
                )
            )
        )
    )
    avg = round(sum(p.total_score for p in profiles) / len(profiles), 1) if profiles else 0.0
    highest = max((p.total_score for p in profiles), default=0)

    return PortfolioRiskSummary(
        engine_version=RISK_ENGINE_VERSION,
        total_assets=len(profiles),
        average_score=avg,
        highest_score=highest,
        by_computed_level=dict(Counter(p.computed_risk_level.value for p in profiles)),
        under_rated_count=sum(p.rating_drift == "under_rated" for p in profiles),
        over_rated_count=sum(p.rating_drift == "over_rated" for p in profiles),
        aligned_count=sum(p.rating_drift == "aligned" for p in profiles),
        pending_assessments=pending,
        profiles=profiles,
    )
