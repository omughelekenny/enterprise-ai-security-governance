from datetime import datetime, timezone

from sqlalchemy import select

from src.database.database import Base, SessionLocal, engine
from src.models import (
    AIAsset,
    ApprovalStatus,
    DataSensitivity,
    LifecycleStage,
    RiskLevel,
)

ASSETS = [
    dict(
        name="Customer Support Assistant",
        business_purpose="Answers retail customer questions about accounts, cards and transfers.",
        department="Customer Service",
        owner_name="Adaeze Okafor",
        owner_email="adaeze.okafor@meridiantrust.example",
        model_name="llama3.2:3b",
        model_provider="Meta (via Ollama)",
        deployment_environment="on-premises",
        data_sensitivity=DataSensitivity.CONFIDENTIAL,
        risk_level=RiskLevel.HIGH,
        lifecycle_stage=LifecycleStage.TESTING,
    ),
    dict(
        name="Credit Assessment Model",
        business_purpose="Scores loan applications to support credit officers' decisions.",
        department="Credit Risk",
        owner_name="Tunde Bakare",
        owner_email="tunde.bakare@meridiantrust.example",
        model_name="Gradient Boosted Scorecard v3",
        model_provider="In-house Data Science",
        deployment_environment="on-premises",
        data_sensitivity=DataSensitivity.RESTRICTED,
        risk_level=RiskLevel.CRITICAL,
        lifecycle_stage=LifecycleStage.PRODUCTION,
        approval_status=ApprovalStatus.CONDITIONALLY_APPROVED,
        approved_by="Funke Adeyemi (Head of Model Risk)",
        approved_at=datetime.now(timezone.utc),
        approval_notes="Human review required on every decline; quarterly bias testing.",
    ),
    dict(
        name="Internal Knowledge Assistant",
        business_purpose="Helps IT staff search internal runbooks and procedures.",
        department="IT",
        owner_name="Ibrahim Musa",
        owner_email="ibrahim.musa@meridiantrust.example",
        model_name="llama3.2:3b",
        model_provider="Meta (via Ollama)",
        deployment_environment="on-premises",
        data_sensitivity=DataSensitivity.INTERNAL,
        risk_level=RiskLevel.MEDIUM,
        lifecycle_stage=LifecycleStage.PRODUCTION,
        approval_status=ApprovalStatus.APPROVED,
        approved_by="Chinedu Obi (CISO)",
        approved_at=datetime.now(timezone.utc),
        approval_notes="Reviewed access controls; no customer data in scope.",
    ),
    dict(
        name="Fraud Detection Engine",
        business_purpose="Flags suspicious card and transfer transactions in near real time.",
        department="Fraud & Financial Crime",
        owner_name="Ngozi Eze",
        owner_email="ngozi.eze@meridiantrust.example",
        model_name="Isolation Forest Ensemble",
        model_provider="In-house Data Science",
        deployment_environment="hybrid",
        data_sensitivity=DataSensitivity.RESTRICTED,
        risk_level=RiskLevel.HIGH,
        lifecycle_stage=LifecycleStage.PRODUCTION,
    ),
    dict(
        name="KYC Document Verification",
        business_purpose="Extracts and checks identity details from customer onboarding documents.",
        department="Compliance",
        owner_name="Bisi Alabi",
        owner_email="bisi.alabi@meridiantrust.example",
        model_name="Vision OCR Service",
        model_provider="Third-party vendor",
        deployment_environment="public-cloud",
        data_sensitivity=DataSensitivity.RESTRICTED,
        risk_level=RiskLevel.HIGH,
        lifecycle_stage=LifecycleStage.DEVELOPMENT,
    ),
    dict(
        name="Contact Centre Call Summariser",
        business_purpose="Transcribes and summarises customer calls for agent follow-up.",
        department="Customer Service",
        owner_name="Adaeze Okafor",
        owner_email="adaeze.okafor@meridiantrust.example",
        model_name="whisper-small",
        model_provider="OpenAI (self-hosted)",
        deployment_environment="private-cloud",
        data_sensitivity=DataSensitivity.CONFIDENTIAL,
        risk_level=RiskLevel.MEDIUM,
        lifecycle_stage=LifecycleStage.PROPOSED,
    ),
]


def seed() -> None:
    Base.metadata.create_all(engine)
    added = 0
    with SessionLocal() as db:
        for data in ASSETS:
            exists = db.scalar(select(AIAsset).where(AIAsset.name == data["name"]))
            if exists:
                continue
            db.add(AIAsset(**data))
            added += 1
        db.commit()
    print(f"Meridian Trust Bank: {added} assets added, {len(ASSETS) - added} already present")


if __name__ == "__main__":
    seed()
