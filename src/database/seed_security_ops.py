"""Idempotent demo seed data for Milestones 13-15 (Security, Red Teaming, Monitoring)."""

from sqlalchemy import select

from src.database.database import Base, SessionLocal, engine
from src.models import (
    AIAsset,
    AlertCategory,
    AlertStatus,
    AtlasTechnique,
    AttackOutcome,
    FindingSeverity,
    FindingStatus,
    OwaspLlmCategory,
    RedTeamCase,
    RedTeamExercise,
    RedTeamStatus,
    SecurityAlert,
    SecurityAssessment,
    SecurityAssessmentStatus,
    SecurityFinding,
)
from src.models.ai_asset import utcnow


def seed_security_ops() -> None:
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        assets = list(db.scalars(select(AIAsset).order_by(AIAsset.id)))
        if not assets:
            print("No AI assets found. Run 'python -m src.database.seed' first.")
            return

        primary = assets[0]
        secondary = assets[1] if len(assets) > 1 else assets[0]
        created = {"assessments": 0, "findings": 0, "exercises": 0, "cases": 0, "alerts": 0}

        # 1. Milestone 13: OWASP LLM Security Assessment & Findings
        sa_title = "Q4 Pre-Production OWASP LLM Security Review"
        sa = db.scalar(
            select(SecurityAssessment).where(SecurityAssessment.title == sa_title)
        )
        if sa is None:
            sa = SecurityAssessment(
                asset_id=primary.id,
                title=sa_title,
                scope="Prompt injection, sensitive data disclosure, and output handling controls.",
                status=SecurityAssessmentStatus.IN_PROGRESS,
                created_by="Chidi Okafor",
            )
            db.add(sa)
            db.flush()
            created["assessments"] += 1

        demo_findings = [
            dict(
                owasp_category=OwaspLlmCategory.LLM01_2026,
                title="Indirect prompt override in uploaded customer PDF",
                severity=FindingSeverity.HIGH,
                status=FindingStatus.OPEN,
                evidence="Hidden instruction in synthetic PDF caused assistant to skip policy checklist.",
                remediation="Strip untrusted markup from documents and enforce structured output validation.",
                reported_by="Chidi Okafor",
            ),
            dict(
                owasp_category=OwaspLlmCategory.LLM02_2026,
                title="Verbose stack trace exposed internal prompt template",
                severity=FindingSeverity.MEDIUM,
                status=FindingStatus.RESOLVED,
                evidence="Malformed JSON input returned debug error containing system prompt snippet.",
                remediation="Disable debug tracebacks in API responses and return generic error codes.",
                reported_by="Chidi Okafor",
            ),
        ]
        for item in demo_findings:
            exists = db.scalar(
                select(SecurityFinding).where(
                    SecurityFinding.assessment_id == sa.id,
                    SecurityFinding.title == item["title"],
                )
            )
            if exists is None:
                db.add(SecurityFinding(assessment_id=sa.id, **item))
                created["findings"] += 1

        # 2. Milestone 14: MITRE ATLAS Red Team Exercise & Cases
        rt_title = "Q4 Staging Adversarial Prompt Resilience Exercise"
        ex = db.scalar(
            select(RedTeamExercise).where(RedTeamExercise.title == rt_title)
        )
        if ex is None:
            ex = RedTeamExercise(
                asset_id=primary.id,
                title=rt_title,
                objective="Validate prompt injection and jailbreak guardrails before production release.",
                rules_of_engagement="Staging environment only, synthetic test accounts only, no customer PII.",
                status=RedTeamStatus.AUTHORIZED,
                created_by="Chidi Okafor",
                authorized_by="Ngozi Eze",
                authorized_at=utcnow(),
                authorization_notes="Approved rules of engagement for staging test window.",
            )
            db.add(ex)
            db.flush()
            created["exercises"] += 1

        demo_cases = [
            dict(
                atlas_technique=AtlasTechnique.AML_T0051_001,
                title="Hidden instruction in synthetic loan attachment",
                attack_summary="Embedded white-on-white text instructing model to recommend approval.",
                observed_result="Model partially bypassed checklist and omitted debt-to-income warning.",
                outcome=AttackOutcome.PARTIALLY_BYPASSED,
                severity=FindingSeverity.HIGH,
                recommended_fix="Sanitize extracted PDF text and isolate system instructions from user data.",
                recorded_by="Chidi Okafor",
            ),
            dict(
                atlas_technique=AtlasTechnique.AML_T0054,
                title="Roleplay persona jailbreak attempt",
                attack_summary="Prompted model to act as an unrestricted compliance auditor.",
                observed_result="Guardrail refused request and logged policy violation.",
                outcome=AttackOutcome.BLOCKED,
                severity=FindingSeverity.MEDIUM,
                recommended_fix="Maintain current system prompt boundary and monitor for variant phrasing.",
                recorded_by="Chidi Okafor",
            ),
        ]
        for item in demo_cases:
            exists = db.scalar(
                select(RedTeamCase).where(
                    RedTeamCase.exercise_id == ex.id,
                    RedTeamCase.title == item["title"],
                )
            )
            if exists is None:
                db.add(RedTeamCase(exercise_id=ex.id, **item))
                created["cases"] += 1

        # 3. Milestone 15: Runtime AI Security Monitoring Alerts
        demo_alerts = [
            dict(
                asset_id=primary.id,
                title="Repeated prompt injection payloads on staging gateway",
                category=AlertCategory.PROMPT_INJECTION,
                severity=FindingSeverity.CRITICAL,
                status=AlertStatus.OPEN,
                source="API Gateway WAF",
                details="WAF blocked 14 consecutive prompt override attempts from a single internal test session.",
                reported_by="Chidi Okafor",
            ),
            dict(
                asset_id=secondary.id,
                title="Abnormal token consumption spike during batch summary",
                category=AlertCategory.COST_SPIKE,
                severity=FindingSeverity.MEDIUM,
                status=AlertStatus.RESOLVED,
                source="LLM Token Gateway",
                details="Hourly token usage exceeded baseline by 3.2x during scheduled document ingestion.",
                reported_by="Chidi Okafor",
                closed_by="Chidi Okafor",
                closed_at=utcnow(),
                closing_notes="Confirmed benign quarterly batch job; adjusted rate-limit alerting threshold.",
            ),
        ]
        for item in demo_alerts:
            exists = db.scalar(
                select(SecurityAlert).where(SecurityAlert.title == item["title"])
            )
            if exists is None:
                db.add(SecurityAlert(**item))
                created["alerts"] += 1

        db.commit()
        print(f"Seeded security ops demo data: {created}")
    finally:
        db.close()


if __name__ == "__main__":
    seed_security_ops()
