"""Starting governance data for the fictional Meridian Trust Bank.

Safe to run again: anything that already exists is skipped.
These rows are loaded directly, not through the API, so they have no audit-log entries.
"""
from datetime import date, datetime, timezone

from sqlalchemy import select

from src.database.database import Base, SessionLocal, engine
from src.models import (
    AIAsset,
    Policy,
    PolicyAsset,
    PolicyCategory,
    PolicyStatus,
    Responsibility,
    ResponsibilityType,
)

SEED_AUTHOR = "Seed data (Meridian Trust Bank)"
SEED_APPROVER = "Chinedu Obi (CISO)"

A, R, C, I = (
    ResponsibilityType.ACCOUNTABLE,
    ResponsibilityType.RESPONSIBLE,
    ResponsibilityType.CONSULTED,
    ResponsibilityType.INFORMED,
)

POLICIES = [
    dict(
        title="Acceptable Use of AI",
        category=PolicyCategory.ACCEPTABLE_USE,
        body=(
            "AI systems at Meridian Trust Bank may be used only for approved business "
            "purposes that are recorded in the AI inventory. Staff must not enter "
            "customer data into any AI tool that is not on the inventory. AI output is "
            "advice: a named person remains responsible for any decision that affects "
            "a customer. Misuse must be reported to the Information Security team."
        ),
        owner_role="Chief Information Security Officer",
        applies_to_all=True,
        review_due=date(2026, 11, 30),  # deliberately overdue, so the gaps report shows it
        status=PolicyStatus.ACTIVE,
        systems=[],
    ),
    dict(
        title="Human Oversight of AI Decisions",
        category=PolicyCategory.HUMAN_OVERSIGHT,
        body=(
            "No AI system may make a final decision about a customer's money, credit "
            "or account access. A named human decides, records the reason, and can "
            "override the AI. Every decline or restriction suggested by an AI must be "
            "reviewed by a qualified person before it takes effect. Overrides and "
            "their reasons are kept for audit."
        ),
        owner_role="Head of Model Risk",
        applies_to_all=False,
        review_due=date(2027, 6, 30),
        status=PolicyStatus.ACTIVE,
        systems=[
            "Customer Support Assistant",
            "Credit Assessment Model",
            "Fraud Detection Engine",
            "KYC Document Verification",
        ],
    ),
    dict(
        title="AI Data Protection",
        category=PolicyCategory.DATA_PROTECTION,
        body=(
            "AI systems that process personal data must follow Nigeria's Data "
            "Protection Act 2023 and the bank's data protection procedures. Only the "
            "data needed for the purpose may be sent to a model, and owner contact "
            "details and customer identifiers are removed where possible. Restricted "
            "data must not be sent to public-cloud models without written approval "
            "from the Data Protection Officer. Inputs and outputs are logged for review."
        ),
        owner_role="Data Protection Officer",
        applies_to_all=False,
        review_due=date(2027, 3, 31),
        status=PolicyStatus.ACTIVE,
        systems=[
            "Customer Support Assistant",
            "Credit Assessment Model",
            "Fraud Detection Engine",
            "KYC Document Verification",
            "Contact Centre Call Summariser",
        ],
    ),
    dict(
        title="Third-Party AI Vendor Management",
        category=PolicyCategory.THIRD_PARTY_AI,
        body=(
            "Before the bank uses an AI service from an outside vendor, Compliance and "
            "Information Security must review the contract, where data is stored, how "
            "long it is kept, and whether the vendor may train on bank data. Vendors "
            "must tell the bank about security incidents and about any change to the "
            "model. The review is repeated every year and whenever the model changes."
        ),
        owner_role="Head of Compliance",
        applies_to_all=False,
        review_due=date(2027, 1, 31),
        status=PolicyStatus.DRAFT,
        systems=["KYC Document Verification", "Contact Centre Call Summariser"],
    ),
    dict(
        title="AI Incident Response",
        category=PolicyCategory.INCIDENT_RESPONSE,
        body=(
            "Any harmful, biased or unexpected AI behaviour, and any suspected prompt "
            "injection or data leak, must be reported to the Security Operations "
            "Centre within one working day. The SOC records the incident, contains it "
            "(including switching the system off if needed), and informs the "
            "accountable owner. A review is held afterwards and the AI inventory is "
            "updated with what was learned."
        ),
        owner_role="Chief Information Security Officer",
        applies_to_all=True,
        review_due=date(2027, 2, 28),
        status=PolicyStatus.DRAFT,
        systems=[],
    ),
]

RESPONSIBILITIES = [
    # AI systems. KYC has no accountable person and the Call Summariser has nobody:
    # these are the deliberate gaps.
    ("asset", "Customer Support Assistant", A, "Adaeze Okafor", "Head of Customer Service", "Answers for how the assistant treats customers."),
    ("asset", "Credit Assessment Model", A, "Tunde Bakare", "Head of Credit Risk", "Answers for every credit score used in a decision."),
    ("asset", "Credit Assessment Model", C, "Funke Adeyemi", "Head of Model Risk", "Reviews bias testing results each quarter."),
    ("asset", "Internal Knowledge Assistant", A, "Ibrahim Musa", "Head of IT Operations", "Answers for the runbook assistant."),
    ("asset", "Fraud Detection Engine", A, "Ngozi Eze", "Head of Fraud and Financial Crime", "Answers for alerts and missed fraud."),
    ("asset", "Fraud Detection Engine", I, "Chinedu Obi", "CISO", "Told about security events involving the engine."),
    ("asset", "KYC Document Verification", R, "Bisi Alabi", "Compliance Officer", "Runs the day-to-day checks of the OCR vendor's output."),
    # Policies
    ("policy", "Acceptable Use of AI", A, "Chinedu Obi", "CISO", "Owns this policy."),
    ("policy", "Human Oversight of AI Decisions", A, "Funke Adeyemi", "Head of Model Risk", "Owns this policy."),
    ("policy", "AI Data Protection", A, "Folake Bello", "Data Protection Officer", "Owns this policy."),
    ("policy", "Third-Party AI Vendor Management", A, "Kunle Adebayo", "Head of Compliance", "Owns this policy."),
    ("policy", "AI Incident Response", A, "Chinedu Obi", "CISO", "Owns this policy."),
    ("policy", "AI Incident Response", R, "Security Operations Centre", "SOC team", "Handles the first response to AI incidents."),
]


def seed() -> None:
    Base.metadata.create_all(engine)
    new_policies = new_links = new_responsibilities = 0
    with SessionLocal() as db:
        assets = {a.name: a for a in db.scalars(select(AIAsset))}

        for spec in POLICIES:
            fields = dict(spec)
            system_names = fields.pop("systems")
            policy = db.scalar(select(Policy).where(Policy.title == fields["title"]))
            if policy is None:
                policy = Policy(created_by=SEED_AUTHOR, **fields)
                if fields["status"] == PolicyStatus.ACTIVE:
                    policy.decided_by = SEED_APPROVER
                    policy.decided_at = datetime.now(timezone.utc)
                    policy.decision_notes = (
                        "Seed data: activated for the Meridian Trust Bank demonstration."
                    )
                db.add(policy)
                db.flush()
                new_policies += 1
            for name in system_names:
                asset = assets.get(name)
                if asset is None:
                    print(f"  skipped link: no AI system named '{name}'")
                    continue
                if db.get(PolicyAsset, (policy.id, asset.id)) is None:
                    db.add(PolicyAsset(policy_id=policy.id, asset_id=asset.id))
                    new_links += 1
        db.flush()

        policies = {p.title: p for p in db.scalars(select(Policy))}
        for kind, target_name, rtype, name, title, description in RESPONSIBILITIES:
            if kind == "asset":
                target = assets.get(target_name)
                where = {"asset_id": target.id if target else None}
            else:
                target = policies.get(target_name)
                where = {"policy_id": target.id if target else None}
            if target is None:
                print(f"  skipped responsibility: no {kind} named '{target_name}'")
                continue
            exists = db.scalar(
                select(Responsibility).where(
                    Responsibility.responsibility_type == rtype,
                    Responsibility.assignee_name == name,
                    Responsibility.asset_id == where.get("asset_id"),
                    Responsibility.policy_id == where.get("policy_id"),
                )
            )
            if exists is None:
                db.add(
                    Responsibility(
                        responsibility_type=rtype,
                        assignee_name=name,
                        assignee_title=title,
                        description=description,
                        assigned_by=SEED_AUTHOR,
                        **where,
                    )
                )
                new_responsibilities += 1
        db.commit()
    print(
        f"Governance seed: {new_policies} policies, {new_links} policy links, "
        f"{new_responsibilities} responsibilities added"
    )


if __name__ == "__main__":
    seed()
