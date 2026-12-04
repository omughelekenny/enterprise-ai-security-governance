import pytest

from src.models import ComplianceFramework, FrameworkRequirement, RequirementScope

ASSET = {
    "name": "Compliance Test Assistant",
    "business_purpose": "Used to check the compliance rules in tests.",
    "department": "IT",
    "owner_name": "Test Owner",
    "owner_email": "test.owner@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "medium",
}
EVIDENCE = "Evidence that is long enough to pass validation."


def make_framework(session_factory):
    """One tiny framework in the temporary test database: one bank-wide and one per-system requirement."""
    with session_factory() as db:
        framework = ComplianceFramework(
            code="test-fw", name="Test Framework", version="1.0",
            publisher="Test Publisher", source_url="https://example.test/",
        )
        db.add(framework)
        db.flush()
        org = FrameworkRequirement(
            framework_id=framework.id, ref="ORG 1", title="Bank-wide requirement",
            description="Assessed once for the whole bank.",
            scope=RequirementScope.ORGANISATION,
        )
        system = FrameworkRequirement(
            framework_id=framework.id, ref="SYS 1", title="Per-system requirement",
            description="Assessed on each AI system.",
            scope=RequirementScope.SYSTEM,
        )
        db.add_all([org, system])
        db.flush()
        ids = {"org": org.id, "sys": system.id}
        db.commit()
    return ids


def make_asset(client, as_role, name="Compliance Test Assistant"):
    response = client.post(
        "/assets", json=dict(ASSET, name=name), headers=as_role("analyst")
    )
    assert response.status_code == 201, response.text
    return response.json()


def assess(client, as_role, role, requirement_id, status, asset_id=None, **extra):
    body = {"requirement_id": requirement_id, "status": status, "evidence": EVIDENCE}
    if asset_id is not None:
        body["asset_id"] = asset_id
    body.update(extra)
    return client.put("/compliance/assessments", json=body, headers=as_role(role))


def audit_rows(client, as_role):
    response = client.get("/audit-log", params={"limit": 500}, headers=as_role("admin"))
    assert response.status_code == 200, response.text
    return response.json()


def find(rows, action, **match):
    return [
        r for r in rows
        if r["action"] == action and all(r[k] == v for k, v in match.items())
    ]


# ---------------------------------------------------------------------------
# Login and roles
# ---------------------------------------------------------------------------
PROTECTED = [
    ("get", "/compliance/frameworks"),
    ("get", "/compliance/frameworks/test-fw/requirements"),
    ("get", "/compliance/assessments"),
    ("get", "/compliance/coverage"),
    ("put", "/compliance/assessments"),
]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_every_compliance_endpoint_needs_a_login(client, method, path):
    body = None if method == "get" else {}
    assert client.request(method.upper(), path, json=body).status_code == 401


def test_viewer_can_read_compliance(client, as_role, session_factory):
    make_framework(session_factory)
    viewer = as_role("viewer")
    for path in (
        "/compliance/frameworks",
        "/compliance/frameworks/test-fw/requirements",
        "/compliance/assessments",
        "/compliance/coverage",
    ):
        assert client.get(path, headers=viewer).status_code == 200, path


def test_viewer_and_admin_cannot_record_assessments(client, as_role, session_factory):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)
    for role in ("viewer", "admin"):
        response = assess(client, as_role, role, ids["sys"], "not_met", asset_id=asset["id"])
        assert response.status_code == 403
    rows = client.get("/compliance/assessments", headers=as_role("viewer")).json()
    assert rows == []


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
def test_frameworks_list_shows_requirement_counts(client, as_role, session_factory):
    make_framework(session_factory)
    frameworks = client.get("/compliance/frameworks", headers=as_role("viewer")).json()
    assert [f["code"] for f in frameworks] == ["test-fw"]
    assert frameworks[0]["requirement_count"] == 2


def test_requirements_list_and_unknown_framework(client, as_role, session_factory):
    make_framework(session_factory)
    viewer = as_role("viewer")
    rows = client.get("/compliance/frameworks/test-fw/requirements", headers=viewer).json()
    assert [r["ref"] for r in rows] == ["ORG 1", "SYS 1"]
    missing = client.get("/compliance/frameworks/nope/requirements", headers=viewer)
    assert missing.status_code == 404


# ---------------------------------------------------------------------------
# Recording and signing off
# ---------------------------------------------------------------------------
def test_analyst_can_record_a_gap(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "analyst", ids["org"], "not_met")
    body = response.json()
    assert response.status_code == 201
    assert body["status"] == "not_met"
    assert body["assessed_by"] == "Test Analyst"  # taken from the login
    assert body["decided_by"] is None
    assert body["decided_at"] is None


def test_recording_again_updates_the_same_row(client, as_role, session_factory):
    ids = make_framework(session_factory)
    first = assess(client, as_role, "analyst", ids["org"], "not_met")
    second = assess(client, as_role, "analyst", ids["org"], "partially_met")
    assert first.status_code == 201
    assert second.status_code == 200
    rows = client.get("/compliance/assessments", headers=as_role("viewer")).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "partially_met"


def test_analyst_cannot_sign_off_and_the_attempt_is_audited(client, as_role, session_factory):
    ids = make_framework(session_factory)
    for status in ("met", "not_applicable"):
        assert assess(client, as_role, "analyst", ids["org"], status).status_code == 403
    rows = client.get("/compliance/assessments", headers=as_role("viewer")).json()
    assert rows == []  # a refused attempt saves nothing
    denied = find(
        audit_rows(client, as_role), "access_denied",
        actor_username="test.analyst", outcome="denied",
    )
    assert len(denied) == 2
    assert all("needs the approver role" in r["detail"] for r in denied)


def test_approver_can_sign_off_and_the_name_comes_from_the_login(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "approver", ids["org"], "met")
    body = response.json()
    assert response.status_code == 201
    assert body["status"] == "met"
    assert body["assessed_by"] == "Test Approver"
    assert body["decided_by"] == "Test Approver"
    assert body["decided_at"] is not None
    signed = find(
        audit_rows(client, as_role), "assessment_signed_off",
        actor_username="test.approver", outcome="success",
    )
    assert signed and "met" in signed[0]["detail"]


def test_approver_can_mark_not_applicable(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "approver", ids["org"], "not_applicable")
    assert response.status_code == 201
    assert response.json()["decided_by"] == "Test Approver"


# ---------------------------------------------------------------------------
# Input rules
# ---------------------------------------------------------------------------
def test_evidence_must_be_at_least_ten_characters(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "analyst", ids["org"], "not_met", evidence="short")
    assert response.status_code == 422


def test_names_cannot_be_typed_into_the_request(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(
        client, as_role, "approver", ids["org"], "met", decided_by="Chinedu Obi (CISO)"
    )
    assert response.status_code == 422
    rows = client.get("/compliance/assessments", headers=as_role("viewer")).json()
    assert rows == []


def test_unknown_requirement_returns_404(client, as_role, session_factory):
    make_framework(session_factory)
    assert assess(client, as_role, "analyst", 999, "not_met").status_code == 404


# ---------------------------------------------------------------------------
# More helpers (policies and coverage)
# ---------------------------------------------------------------------------
POLICY = {
    "title": "Compliance Test Policy",
    "category": "acceptable_use",
    "body": "A test policy body that is long enough to pass validation.",
    "owner_role": "Head of Testing",
    "applies_to_all": True,
}
NOTES = {"notes": "Reviewed and decided for the test."}


def make_policy(client, as_role, **overrides):
    response = client.post(
        "/policies", json=dict(POLICY, **overrides), headers=as_role("analyst")
    )
    assert response.status_code == 201, response.text
    return response.json()


def activate(client, as_role, policy_id):
    response = client.post(
        f"/policies/{policy_id}/activate", json=NOTES, headers=as_role("approver")
    )
    assert response.status_code == 200, response.text


def coverage_for(client, as_role, code="test-fw"):
    rows = client.get("/compliance/coverage", headers=as_role("viewer")).json()
    return next(c for c in rows if c["code"] == code)


# ---------------------------------------------------------------------------
# Scope rules: bank-wide versus per-system
# ---------------------------------------------------------------------------
def test_system_requirement_needs_an_asset(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "analyst", ids["sys"], "not_met")
    assert response.status_code == 422
    assert "asset_id is required" in response.json()["detail"]
    assert client.get("/compliance/assessments", headers=as_role("viewer")).json() == []


def test_bank_wide_requirement_must_not_have_an_asset(client, as_role, session_factory):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)
    response = assess(client, as_role, "analyst", ids["org"], "not_met", asset_id=asset["id"])
    assert response.status_code == 422
    assert client.get("/compliance/assessments", headers=as_role("viewer")).json() == []


def test_unknown_asset_returns_404(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "analyst", ids["sys"], "not_met", asset_id=999)
    assert response.status_code == 404


def test_unknown_policy_returns_404(client, as_role, session_factory):
    ids = make_framework(session_factory)
    response = assess(client, as_role, "analyst", ids["org"], "not_met", policy_id=999)
    assert response.status_code == 404


def test_each_system_gets_its_own_row(client, as_role, session_factory):
    ids = make_framework(session_factory)
    first = make_asset(client, as_role, "System One")
    second = make_asset(client, as_role, "System Two")
    assert assess(client, as_role, "analyst", ids["sys"], "not_met", asset_id=first["id"]).status_code == 201
    assert assess(client, as_role, "analyst", ids["sys"], "partially_met", asset_id=second["id"]).status_code == 201
    rows = client.get("/compliance/assessments", headers=as_role("viewer")).json()
    assert len(rows) == 2


# ---------------------------------------------------------------------------
# Evidence rule: only an ACTIVE policy can back a "met" claim
# ---------------------------------------------------------------------------
def test_active_policy_can_be_evidence_for_met(client, as_role, session_factory):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)
    policy = make_policy(client, as_role)
    activate(client, as_role, policy["id"])
    response = assess(
        client, as_role, "approver", ids["sys"], "met",
        asset_id=asset["id"], policy_id=policy["id"],
    )
    assert response.status_code == 201
    assert response.json()["policy_id"] == policy["id"]


def test_draft_policy_cannot_be_evidence_for_met_and_the_refusal_is_audited(
    client, as_role, session_factory
):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)
    draft = make_policy(client, as_role)
    response = assess(
        client, as_role, "approver", ids["sys"], "met",
        asset_id=asset["id"], policy_id=draft["id"],
    )
    assert response.status_code == 409
    assert client.get("/compliance/assessments", headers=as_role("viewer")).json() == []
    refused = find(
        audit_rows(client, as_role), "approval_refused",
        actor_username="test.approver", outcome="denied",
        target_type="requirement", target_id=ids["sys"],
    )
    assert refused and "assessment refused" in refused[0]["detail"]


def test_retired_policy_cannot_be_evidence_for_met(client, as_role, session_factory):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)
    policy = make_policy(client, as_role)
    activate(client, as_role, policy["id"])
    client.post(f"/policies/{policy['id']}/retire", json=NOTES, headers=as_role("approver"))
    response = assess(
        client, as_role, "approver", ids["sys"], "met",
        asset_id=asset["id"], policy_id=policy["id"],
    )
    assert response.status_code == 409


def test_draft_policy_is_fine_on_a_requirement_that_is_not_claimed_met(
    client, as_role, session_factory
):
    ids = make_framework(session_factory)
    draft = make_policy(client, as_role)
    response = assess(
        client, as_role, "analyst", ids["org"], "partially_met", policy_id=draft["id"]
    )
    assert response.status_code == 201
    assert response.json()["policy_id"] == draft["id"]


# ---------------------------------------------------------------------------
# Sign-off reset and audit
# ---------------------------------------------------------------------------
def test_analyst_edit_clears_the_sign_off(client, as_role, session_factory):
    ids = make_framework(session_factory)
    signed = assess(client, as_role, "approver", ids["org"], "met")
    assert signed.json()["decided_by"] == "Test Approver"
    edited = assess(client, as_role, "analyst", ids["org"], "partially_met")
    body = edited.json()
    assert edited.status_code == 200
    assert body["status"] == "partially_met"
    assert body["assessed_by"] == "Test Analyst"
    assert body["decided_by"] is None
    assert body["decided_at"] is None
    recorded = find(audit_rows(client, as_role), "assessment_recorded", actor_username="test.analyst")
    assert recorded and "sign-off reset: True" in recorded[0]["detail"]


def test_recording_is_audited_with_the_requirement_and_target(client, as_role, session_factory):
    ids = make_framework(session_factory)
    assess(client, as_role, "analyst", ids["org"], "not_met")
    recorded = find(
        audit_rows(client, as_role), "assessment_recorded",
        actor_username="test.analyst", outcome="success",
    )
    assert recorded
    assert "ORG 1 on whole bank: new -> not_met" in recorded[0]["detail"]
    assert "sign-off reset: False" in recorded[0]["detail"]


def test_assessment_list_filters(client, as_role, session_factory):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)
    assess(client, as_role, "analyst", ids["sys"], "not_met", asset_id=asset["id"])
    assess(client, as_role, "analyst", ids["org"], "not_met")
    viewer = as_role("viewer")
    everything = client.get("/compliance/assessments", headers=viewer).json()
    by_framework = client.get("/compliance/assessments", params={"framework": "test-fw"}, headers=viewer).json()
    other = client.get("/compliance/assessments", params={"framework": "nope"}, headers=viewer).json()
    by_asset = client.get("/compliance/assessments", params={"asset_id": asset["id"]}, headers=viewer).json()
    assert len(everything) == 2
    assert len(by_framework) == 2
    assert other == []
    assert len(by_asset) == 1


# ---------------------------------------------------------------------------
# Coverage (plain counting)
# ---------------------------------------------------------------------------
def test_coverage_with_no_systems_counts_only_bank_wide_requirements(client, as_role, session_factory):
    make_framework(session_factory)
    report = coverage_for(client, as_role)
    assert report["total"] == 1  # the bank-wide one; per-system items need a system
    assert report["not_assessed"] == 1
    assert report["percent_met"] == 0
    assert report["systems"] == []


def test_coverage_numbers_follow_the_assessments(client, as_role, session_factory):
    ids = make_framework(session_factory)
    asset = make_asset(client, as_role)

    start = coverage_for(client, as_role)
    assert start["total"] == 2  # 1 bank-wide + 1 per-system x 1 system
    assert start["not_assessed"] == 2
    assert start["met"] == 0
    assert start["percent_met"] == 0
    assert start["systems"][0]["asset_name"] == asset["name"]
    assert start["systems"][0]["total"] == 1
    assert start["systems"][0]["not_assessed"] == 1

    assess(client, as_role, "approver", ids["org"], "met")
    half = coverage_for(client, as_role)
    assert half["met"] == 1
    assert half["not_assessed"] == 1
    assert half["percent_met"] == 50

    assess(client, as_role, "approver", ids["sys"], "not_applicable", asset_id=asset["id"])
    done = coverage_for(client, as_role)
    assert done["not_applicable"] == 1
    assert done["not_assessed"] == 0
    assert done["percent_met"] == 100  # not-applicable items are left out of the sum
    assert done["systems"][0]["not_applicable"] == 1
