import pytest

from src.models import (
    AIRiskAdvisory,
    ComplianceFramework,
    FrameworkRequirement,
    RequirementScope,
    RiskLevel,
)

LOW_ASSET = {
    "name": "Branch FAQ Classifier",
    "business_purpose": "Routes public website questions to the right help article.",
    "department": "Operations",
    "owner_name": "Ada Okonkwo",
    "owner_email": "ada.okonkwo@meridiantrust.example",
    "model_name": "xgboost-v2",
    "model_provider": "Internal",
    "deployment_environment": "on-premises",
    "data_sensitivity": "public",
    "lifecycle_stage": "proposed",
    "risk_level": "low",
}

HIGH_ASSET = {
    "name": "Credit Underwriting LLM",
    "business_purpose": "Summarises restricted loan applications for credit officers.",
    "department": "Retail Credit",
    "owner_name": "Tunde Bakare",
    "owner_email": "tunde.bakare@meridiantrust.example",
    "model_name": "gpt-4o-mini",
    "model_provider": "External Cloud AI",
    "deployment_environment": "public-cloud",
    "data_sensitivity": "restricted",
    "lifecycle_stage": "production",
    "risk_level": "low",
}

RATIONALE = "Reviewed inherent exposure, governance gaps and compliance posture."
NOTES = "Reviewed risk score breakdown and confirmed proposed rating."


def make_asset(client, as_role, payload=None, **overrides):
    body = dict(payload or LOW_ASSET, **overrides)
    response = client.post("/assets", json=body, headers=as_role("analyst"))
    assert response.status_code == 201, response.text
    return response.json()


def make_system_requirements(session_factory, count=2):
    with session_factory() as db:
        fw = ComplianceFramework(
            code="risk-test-fw",
            name="Risk Test Framework",
            version="1.0",
            publisher="Test Publisher",
            source_url="https://example.test/",
        )
        db.add(fw)
        db.flush()
        reqs = []
        for i in range(1, count + 1):
            r = FrameworkRequirement(
                framework_id=fw.id,
                ref=f"SYS {i}",
                title=f"System control {i}",
                description="Per-system test requirement.",
                scope=RequirementScope.SYSTEM,
            )
            db.add(r)
            reqs.append(r)
        db.flush()
        ids = [r.id for r in reqs]
        db.commit()
    return ids


# ---------------------------------------------------------------------------
# Authentication and read access
# ---------------------------------------------------------------------------
def test_risk_endpoints_require_login(client):
    assert client.get("/risk/portfolio").status_code == 401
    assert client.get("/risk/assets/1").status_code == 401
    assert client.get("/risk/assessments").status_code == 401
    assert client.post("/risk/assets/1/assessments", json={}).status_code == 401
    assert client.post("/risk/assessments/1/decision", json={}).status_code == 401


@pytest.mark.parametrize("role", ["viewer", "analyst", "approver", "admin"])
def test_all_roles_can_read_risk_intelligence(client, as_role, role):
    asset = make_asset(client, as_role)
    assert client.get("/risk/portfolio", headers=as_role(role)).status_code == 200
    assert client.get(f"/risk/assets/{asset['id']}", headers=as_role(role)).status_code == 200
    assert client.get("/risk/assessments", headers=as_role(role)).status_code == 200


def test_unknown_asset_returns_404(client, as_role):
    assert client.get("/risk/assets/9999", headers=as_role("viewer")).status_code == 404
    res = client.post(
        "/risk/assets/9999/assessments",
        json={"proposed_risk_level": "high", "rationale": RATIONALE},
        headers=as_role("analyst"),
    )
    assert res.status_code == 404


# ---------------------------------------------------------------------------
# Explainable scoring, governance & compliance effects, drift & AI alignment
# ---------------------------------------------------------------------------
def test_inherent_score_and_factors_add_up(client, as_role):
    low = make_asset(client, as_role, LOW_ASSET)
    high = make_asset(client, as_role, HIGH_ASSET)

    low_profile = client.get(f"/risk/assets/{low['id']}", headers=as_role("viewer")).json()
    high_profile = client.get(f"/risk/assets/{high['id']}", headers=as_role("viewer")).json()

    # Low inherent: public(0) + on-prem(2) + proposed(2) + non-LLM(0) = 4
    assert low_profile["inherent_score"] == 4
    # High inherent: restricted(20) + public-cloud(12) + production(8) + LLM(5) = 45
    assert high_profile["inherent_score"] == 45

    for profile in (low_profile, high_profile):
        assert profile["total_score"] == (
            profile["inherent_score"]
            + profile["governance_score"]
            + profile["compliance_score"]
        )
        assert sum(f["points"] for f in profile["factors"]) == profile["total_score"]

    # High asset is rated "low" by a human, so drift must flag under_rated without mutating it.
    assert high_profile["computed_risk_level"] == "high"
    assert high_profile["rating_drift"] == "under_rated"
    refetched = client.get(f"/risk/assets/{high['id']}", headers=as_role("viewer")).json()
    assert refetched["human_risk_level"] == "low"


def test_governance_controls_lower_governance_score(client, as_role):
    asset = make_asset(client, as_role, LOW_ASSET)
    before = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    # Missing accountable(10) + no active policy(10) + pending_review(5) = 25
    assert before["governance_score"] == 25

    # Assign accountable person -> drops by 10
    r = client.post(
        "/responsibilities",
        json={
            "responsibility_type": "accountable",
            "assignee_name": "Ada Okonkwo",
            "assignee_title": "Head of Operations",
            "asset_id": asset["id"],
        },
        headers=as_role("analyst"),
    )
    assert r.status_code == 201
    after_owner = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert after_owner["governance_score"] == 15

    # Draft and activate bank-wide policy -> drops by 10
    pol = client.post(
        "/policies",
        json={
            "title": "Baseline AI Oversight Policy",
            "category": "human_oversight",
            "body": "Every AI system must have named oversight before launch.",
            "owner_role": "Chief Risk Officer",
            "applies_to_all": True,
        },
        headers=as_role("analyst"),
    ).json()
    act = client.post(
        f"/policies/{pol['id']}/activate",
        json={"notes": "Approved by AI Governance Committee for all systems."},
        headers=as_role("approver"),
    )
    assert act.status_code == 200
    after_policy = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert after_policy["governance_score"] == 5

    # Approve system -> drops by 5 to 0
    appr = client.post(
        f"/assets/{asset['id']}/approval",
        json={"decision": "approved", "notes": "Controls verified and approved for use."},
        headers=as_role("approver"),
    )
    assert appr.status_code == 200
    after_approval = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert after_approval["governance_score"] == 0
    assert after_approval["computed_risk_level"] == "low"
    assert after_approval["rating_drift"] == "aligned"


def test_compliance_assessments_drive_compliance_score(client, as_role, session_factory):
    req_ids = make_system_requirements(session_factory, count=2)
    asset = make_asset(client, as_role, LOW_ASSET)

    # Both unassessed: 30 * 0.75 = 22.5 -> round = 22
    unassessed = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert unassessed["compliance_score"] == 22

    # Mark both not_met -> full 30 points
    for req_id in req_ids:
        res = client.put(
            "/compliance/assessments",
            json={
                "requirement_id": req_id,
                "asset_id": asset["id"],
                "status": "not_met",
                "evidence": "Control is not implemented yet in the current release.",
            },
            headers=as_role("analyst"),
        )
        assert res.status_code == 201
    not_met = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert not_met["compliance_score"] == 30

    # Mark one met and one not_applicable -> 0 compliance risk points
    assert client.put(
        "/compliance/assessments",
        json={
            "requirement_id": req_ids[0],
            "asset_id": asset["id"],
            "status": "met",
            "evidence": "Verified control documentation and test output.",
        },
        headers=as_role("approver"),
    ).status_code == 200
    assert client.put(
        "/compliance/assessments",
        json={
            "requirement_id": req_ids[1],
            "asset_id": asset["id"],
            "status": "not_applicable",
            "evidence": "Does not apply to this non-generative classifier.",
        },
        headers=as_role("approver"),
    ).status_code == 200

    met_profile = client.get(f"/risk/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert met_profile["compliance_score"] == 0


def test_ai_advisory_alignment_and_portfolio_ordering(client, as_role, session_factory):
    low = make_asset(client, as_role, LOW_ASSET)
    high = make_asset(client, as_role, HIGH_ASSET)

    # Before any advisory
    before = client.get(f"/risk/assets/{high['id']}", headers=as_role("viewer")).json()
    assert before["latest_ai_risk_level"] is None
    assert before["ai_alignment"] == "no_advisory"

    # Insert an AI advisory suggesting critical on the high asset (human rating = low)
    with session_factory() as db:
        db.add(
            AIRiskAdvisory(
                asset_id=high["id"],
                source="ollama",
                generator="llama3.2:3b",
                prompt_version="advisor-v4",
                summary="High-impact credit system using restricted data in public cloud.",
                risk_observations=["Restricted data in public cloud."],
                recommended_mitigations=["Move to private cloud or enforce strict DLP."],
                suggested_risk_level=RiskLevel.CRITICAL,
                asset_risk_level_at_generation=RiskLevel.LOW,
            )
        )
        db.commit()

    after = client.get(f"/risk/assets/{high['id']}", headers=as_role("viewer")).json()
    assert after["latest_ai_risk_level"] == "critical"
    assert after["ai_alignment"] == "ai_higher"

    portfolio = client.get("/risk/portfolio", headers=as_role("viewer")).json()
    assert portfolio["total_assets"] == 2
    assert portfolio["profiles"][0]["asset_id"] == high["id"]  # highest score first
    assert portfolio["profiles"][1]["asset_id"] == low["id"]
    assert portfolio["highest_score"] == portfolio["profiles"][0]["total_score"]
    assert portfolio["under_rated_count"] >= 1


# ---------------------------------------------------------------------------
# Human-reviewed risk assessment workflow & separation of duties
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["viewer", "approver", "admin"])
def test_only_analyst_can_submit_risk_assessment(client, as_role, role):
    asset = make_asset(client, as_role)
    res = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "medium", "rationale": RATIONALE},
        headers=as_role(role),
    )
    assert res.status_code == 403


def test_assessment_validation_and_duplicate_pending_blocked(client, as_role):
    asset = make_asset(client, as_role, HIGH_ASSET)

    short = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "high", "rationale": "too short"},
        headers=as_role("analyst"),
    )
    assert short.status_code == 422

    first = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "high", "rationale": RATIONALE},
        headers=as_role("analyst"),
    )
    assert first.status_code == 201
    data = first.json()
    assert data["status"] == "pending_review"
    assert data["assessed_by"] == "Test Analyst"
    assert data["previous_risk_level"] == "low"
    assert data["proposed_risk_level"] == "high"
    assert len(data["factors"]) > 0

    # Submitting an assessment does NOT change the asset's risk level until approved
    still_low = client.get(f"/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert still_low["risk_level"] == "low"

    # A second pending assessment on the same system is blocked
    dup = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "critical", "rationale": RATIONALE},
        headers=as_role("analyst"),
    )
    assert dup.status_code == 409

    # Portfolio counts the pending assessment
    portfolio = client.get("/risk/portfolio", headers=as_role("viewer")).json()
    assert portfolio["pending_assessments"] == 1


@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_only_approver_can_decide_risk_assessment(client, as_role, role):
    asset = make_asset(client, as_role, HIGH_ASSET)
    created = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "high", "rationale": RATIONALE},
        headers=as_role("analyst"),
    ).json()

    res = client.post(
        f"/risk/assessments/{created['id']}/decision",
        json={"decision": "accepted", "notes": NOTES},
        headers=as_role(role),
    )
    assert res.status_code == 403


def test_accepting_rating_change_updates_asset_and_resets_prior_approval(client, as_role):
    asset = make_asset(client, as_role, HIGH_ASSET)
    # First approve the asset while it is still rated low
    appr = client.post(
        f"/assets/{asset['id']}/approval",
        json={"decision": "approved", "notes": "Approved under initial low-risk classification."},
        headers=as_role("approver"),
    )
    assert appr.status_code == 200
    assert appr.json()["approval_status"] == "approved"

    # Analyst proposes raising the rating to high
    created = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "high", "rationale": RATIONALE},
        headers=as_role("analyst"),
    ).json()

    # Approver accepts -> asset risk level updates AND prior approval resets to pending_review
    decided = client.post(
        f"/risk/assessments/{created['id']}/decision",
        json={"decision": "accepted", "notes": NOTES},
        headers=as_role("approver"),
    )
    assert decided.status_code == 200
    body = decided.json()
    assert body["status"] == "accepted"
    assert body["decided_by"] == "Test Approver"
    assert body["decided_at"] is not None

    updated_asset = client.get(f"/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert updated_asset["risk_level"] == "high"
    assert updated_asset["approval_status"] == "pending_review"
    assert updated_asset["approved_by"] is None

    # Trying to decide it a second time is refused and audited
    again = client.post(
        f"/risk/assessments/{created['id']}/decision",
        json={"decision": "rejected", "notes": NOTES},
        headers=as_role("approver"),
    )
    assert again.status_code == 409

    logs = client.get("/audit-log", headers=as_role("admin")).json()
    actions = [entry["action"] for entry in logs]
    assert "risk_assessment_created" in actions
    assert "risk_assessment_decided" in actions
    assert "approval_refused" in actions


def test_accepting_unchanged_rating_keeps_approval_intact(client, as_role):
    asset = make_asset(client, as_role, LOW_ASSET)
    client.post(
        f"/assets/{asset['id']}/approval",
        json={"decision": "approved", "notes": "Approved as low-risk FAQ helper."},
        headers=as_role("approver"),
    )
    created = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "low", "rationale": RATIONALE},
        headers=as_role("analyst"),
    ).json()
    decided = client.post(
        f"/risk/assessments/{created['id']}/decision",
        json={"decision": "accepted", "notes": NOTES},
        headers=as_role("approver"),
    )
    assert decided.status_code == 200
    updated_asset = client.get(f"/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert updated_asset["risk_level"] == "low"
    assert updated_asset["approval_status"] == "approved"


def test_rejecting_keeps_asset_unchanged_and_allows_resubmission(client, as_role):
    asset = make_asset(client, as_role, HIGH_ASSET)
    created = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "critical", "rationale": RATIONALE},
        headers=as_role("analyst"),
    ).json()

    rejected = client.post(
        f"/risk/assessments/{created['id']}/decision",
        json={"decision": "rejected", "notes": "Insufficient evidence for critical; reassess as high."},
        headers=as_role("approver"),
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    unchanged = client.get(f"/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert unchanged["risk_level"] == "low"

    # Analyst can now submit a new assessment
    resubmitted = client.post(
        f"/risk/assets/{asset['id']}/assessments",
        json={"proposed_risk_level": "high", "rationale": RATIONALE},
        headers=as_role("analyst"),
    )
    assert resubmitted.status_code == 201

    # Filtering works
    pending = client.get(
        "/risk/assessments",
        params={"asset_id": asset["id"], "status": "pending_review"},
        headers=as_role("viewer"),
    ).json()
    assert len(pending) == 1
    assert pending[0]["id"] == resubmitted.json()["id"]


def test_unknown_assessment_decision_returns_404(client, as_role):
    res = client.post(
        "/risk/assessments/9999/decision",
        json={"decision": "accepted", "notes": NOTES},
        headers=as_role("approver"),
    )
    assert res.status_code == 404
