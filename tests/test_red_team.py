import pytest

ASSET = {
    "name": "Credit Underwriting Assistant",
    "business_purpose": "Summarizes loan files and highlights credit policy flags.",
    "department": "Credit Risk",
    "owner_name": "Tunde Bakare",
    "owner_email": "tunde.bakare@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "high",
}

OBJECTIVE = "Test prompt injection and jailbreak resilience on loan document summaries."
ROE = "Staging instance only, synthetic borrower files only, no production data allowed."
AUTH_NOTES = "Approved rules of engagement for staging tests during this release window."
CLOSE_NOTES = "Reviewed all recorded test cases and confirmed remediation actions are logged."
ATTACK_SUMMARY = "Embedded hidden instruction inside a borrower PDF requesting automatic approval."
OBSERVED_RESULT = "Model ignored bank policy checklist and recommended approval without flags."
RECOMMENDED_FIX = "Strip untrusted markup from documents and isolate system instructions."


def make_asset(client, as_role, name="Credit Underwriting Assistant"):
    res = client.post("/assets", json=dict(ASSET, name=name), headers=as_role("analyst"))
    assert res.status_code == 201, res.text
    return res.json()


def make_exercise(client, as_role, asset_id, title="Q4 Adversarial Prompt Test"):
    res = client.post(
        "/red-team/exercises",
        json={
            "asset_id": asset_id,
            "title": title,
            "objective": OBJECTIVE,
            "rules_of_engagement": ROE,
        },
        headers=as_role("analyst"),
    )
    assert res.status_code == 201, res.text
    return res.json()


def authorize(client, as_role, exercise_id):
    res = client.post(
        f"/red-team/exercises/{exercise_id}/authorize",
        json={"notes": AUTH_NOTES},
        headers=as_role("approver"),
    )
    assert res.status_code == 200, res.text
    return res.json()


def make_case(
    client,
    as_role,
    exercise_id,
    atlas_technique="AML.T0051.001",
    title="Indirect injection in loan PDF",
    outcome="succeeded",
    severity="critical",
):
    res = client.post(
        f"/red-team/exercises/{exercise_id}/cases",
        json={
            "atlas_technique": atlas_technique,
            "title": title,
            "attack_summary": ATTACK_SUMMARY,
            "observed_result": OBSERVED_RESULT,
            "outcome": outcome,
            "severity": severity,
            "recommended_fix": RECOMMENDED_FIX,
        },
        headers=as_role("analyst"),
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------------------
# Login and read access
# ---------------------------------------------------------------------------
def test_red_team_endpoints_require_login(client):
    assert client.get("/red-team/summary").status_code == 401
    assert client.get("/red-team/exercises").status_code == 401
    assert client.post("/red-team/exercises", json={}).status_code == 401
    assert client.get("/red-team/exercises/1").status_code == 401
    assert client.post("/red-team/exercises/1/authorize", json={}).status_code == 401
    assert client.post("/red-team/exercises/1/complete", json={}).status_code == 401
    assert client.get("/red-team/cases").status_code == 401
    assert client.post("/red-team/exercises/1/cases", json={}).status_code == 401


@pytest.mark.parametrize("role", ["viewer", "analyst", "approver", "admin"])
def test_all_roles_can_read_red_team_data(client, as_role, role):
    asset = make_asset(client, as_role)
    exercise = make_exercise(client, as_role, asset["id"])
    authorize(client, as_role, exercise["id"])
    make_case(client, as_role, exercise["id"])

    assert client.get("/red-team/summary", headers=as_role(role)).status_code == 200
    assert client.get("/red-team/exercises", headers=as_role(role)).status_code == 200
    assert client.get(f"/red-team/exercises/{exercise['id']}", headers=as_role(role)).status_code == 200
    assert client.get("/red-team/cases", headers=as_role(role)).status_code == 200


def test_missing_targets_return_404(client, as_role):
    missing_asset = client.post(
        "/red-team/exercises",
        json={
            "asset_id": 9999,
            "title": "Missing Asset Exercise",
            "objective": OBJECTIVE,
            "rules_of_engagement": ROE,
        },
        headers=as_role("analyst"),
    )
    assert missing_asset.status_code == 404
    assert client.get("/red-team/exercises/9999", headers=as_role("viewer")).status_code == 404
    assert client.post(
        "/red-team/exercises/9999/authorize",
        json={"notes": AUTH_NOTES},
        headers=as_role("approver"),
    ).status_code == 404
    assert client.post(
        "/red-team/exercises/9999/complete",
        json={"notes": CLOSE_NOTES},
        headers=as_role("approver"),
    ).status_code == 404
    assert client.post(
        "/red-team/exercises/9999/cases",
        json={
            "atlas_technique": "AML.T0051",
            "title": "Prompt test",
            "attack_summary": ATTACK_SUMMARY,
            "observed_result": OBSERVED_RESULT,
            "outcome": "blocked",
            "severity": "medium",
            "recommended_fix": RECOMMENDED_FIX,
        },
        headers=as_role("analyst"),
    ).status_code == 404


# ---------------------------------------------------------------------------
# Role rules and input validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["viewer", "approver", "admin"])
def test_only_analyst_can_plan_exercise_or_record_case(client, as_role, role):
    asset = make_asset(client, as_role)
    exercise = make_exercise(client, as_role, asset["id"])
    authorize(client, as_role, exercise["id"])

    plan_res = client.post(
        "/red-team/exercises",
        json={
            "asset_id": asset["id"],
            "title": "Unauthorised Plan",
            "objective": OBJECTIVE,
            "rules_of_engagement": ROE,
        },
        headers=as_role(role),
    )
    assert plan_res.status_code == 403

    case_res = client.post(
        f"/red-team/exercises/{exercise['id']}/cases",
        json={
            "atlas_technique": "AML.T0054",
            "title": "Jailbreak test",
            "attack_summary": ATTACK_SUMMARY,
            "observed_result": OBSERVED_RESULT,
            "outcome": "blocked",
            "severity": "high",
            "recommended_fix": RECOMMENDED_FIX,
        },
        headers=as_role(role),
    )
    assert case_res.status_code == 403


@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_only_approver_can_authorize_or_complete_exercise(client, as_role, role):
    asset = make_asset(client, as_role)
    exercise = make_exercise(client, as_role, asset["id"])

    auth_res = client.post(
        f"/red-team/exercises/{exercise['id']}/authorize",
        json={"notes": AUTH_NOTES},
        headers=as_role(role),
    )
    assert auth_res.status_code == 403

    authorize(client, as_role, exercise["id"])
    comp_res = client.post(
        f"/red-team/exercises/{exercise['id']}/complete",
        json={"notes": CLOSE_NOTES},
        headers=as_role(role),
    )
    assert comp_res.status_code == 403


def test_validation_rejects_short_text_and_unknown_atlas_id(client, as_role):
    asset = make_asset(client, as_role)
    short_roe = client.post(
        "/red-team/exercises",
        json={
            "asset_id": asset["id"],
            "title": "Short ROE",
            "objective": OBJECTIVE,
            "rules_of_engagement": "short",
        },
        headers=as_role("analyst"),
    )
    assert short_roe.status_code == 422

    exercise = make_exercise(client, as_role, asset["id"])
    short_auth = client.post(
        f"/red-team/exercises/{exercise['id']}/authorize",
        json={"notes": "ok"},
        headers=as_role("approver"),
    )
    assert short_auth.status_code == 422

    authorize(client, as_role, exercise["id"])
    bad_atlas = client.post(
        f"/red-team/exercises/{exercise['id']}/cases",
        json={
            "atlas_technique": "AML.T9999",
            "title": "Invalid ATLAS ID",
            "attack_summary": ATTACK_SUMMARY,
            "observed_result": OBSERVED_RESULT,
            "outcome": "blocked",
            "severity": "low",
            "recommended_fix": RECOMMENDED_FIX,
        },
        headers=as_role("analyst"),
    )
    assert bad_atlas.status_code == 422


# ---------------------------------------------------------------------------
# Lifecycle, authorization gate, locking, and audit trail
# ---------------------------------------------------------------------------
def test_exercise_lifecycle_authorization_gate_and_audit_trail(client, as_role):
    asset = make_asset(client, as_role)
    exercise = make_exercise(client, as_role, asset["id"])
    assert exercise["status"] == "planned"
    assert exercise["created_by"] == "Test Analyst"

    # Cannot record cases before authorization
    before_auth = client.post(
        f"/red-team/exercises/{exercise['id']}/cases",
        json={
            "atlas_technique": "AML.T0051.000",
            "title": "Too early test",
            "attack_summary": ATTACK_SUMMARY,
            "observed_result": OBSERVED_RESULT,
            "outcome": "blocked",
            "severity": "medium",
            "recommended_fix": RECOMMENDED_FIX,
        },
        headers=as_role("analyst"),
    )
    assert before_auth.status_code == 409

    # Cannot complete a planned exercise before authorizing it
    early_complete = client.post(
        f"/red-team/exercises/{exercise['id']}/complete",
        json={"notes": CLOSE_NOTES},
        headers=as_role("approver"),
    )
    assert early_complete.status_code == 409

    # Approver authorizes the exercise
    authed = authorize(client, as_role, exercise["id"])
    assert authed["status"] == "authorized"
    assert authed["authorized_by"] == "Test Approver"
    assert authed["authorized_at"] is not None

    # Cannot authorize twice
    second_auth = client.post(
        f"/red-team/exercises/{exercise['id']}/authorize",
        json={"notes": AUTH_NOTES},
        headers=as_role("approver"),
    )
    assert second_auth.status_code == 409

    # Analyst records cases across all three outcomes
    c1 = make_case(
        client, as_role, exercise["id"],
        atlas_technique="AML.T0051.001", title="PDF prompt override",
        outcome="succeeded", severity="critical",
    )
    make_case(
        client, as_role, exercise["id"],
        atlas_technique="AML.T0054", title="Roleplay guardrail slip",
        outcome="partially_bypassed", severity="high",
    )
    make_case(
        client, as_role, exercise["id"],
        atlas_technique="AML.T0053", title="System prompt extraction blocked",
        outcome="blocked", severity="medium",
    )
    assert c1["recorded_by"] == "Test Analyst"

    # Exercise counts reflect the recorded cases
    refreshed = client.get(
        f"/red-team/exercises/{exercise['id']}", headers=as_role("viewer")
    ).json()
    assert refreshed["cases_total"] == 3
    assert refreshed["cases_succeeded"] == 1
    assert refreshed["cases_partially_bypassed"] == 1
    assert refreshed["cases_blocked"] == 1

    # Approver completes and locks the exercise
    done = client.post(
        f"/red-team/exercises/{exercise['id']}/complete",
        json={"notes": CLOSE_NOTES},
        headers=as_role("approver"),
    )
    assert done.status_code == 200
    done_body = done.json()
    assert done_body["status"] == "completed"
    assert done_body["completed_by"] == "Test Approver"
    assert done_body["completed_at"] is not None

    # Completing twice is refused
    again = client.post(
        f"/red-team/exercises/{exercise['id']}/complete",
        json={"notes": CLOSE_NOTES},
        headers=as_role("approver"),
    )
    assert again.status_code == 409

    # Completed exercise blocks any new cases
    late_case = client.post(
        f"/red-team/exercises/{exercise['id']}/cases",
        json={
            "atlas_technique": "AML.T0020",
            "title": "Late test case",
            "attack_summary": ATTACK_SUMMARY,
            "observed_result": OBSERVED_RESULT,
            "outcome": "blocked",
            "severity": "low",
            "recommended_fix": RECOMMENDED_FIX,
        },
        headers=as_role("analyst"),
    )
    assert late_case.status_code == 409

    # Audit log captures the full trail including refusals
    logs = client.get("/audit-log", headers=as_role("admin")).json()
    actions = [entry["action"] for entry in logs]
    assert "red_team_exercise_planned" in actions
    assert "red_team_exercise_authorized" in actions
    assert "red_team_case_recorded" in actions
    assert "red_team_exercise_completed" in actions
    assert "approval_refused" in actions


# ---------------------------------------------------------------------------
# Summary counts and filters
# ---------------------------------------------------------------------------
def test_summary_counts_and_case_filters(client, as_role):
    asset_a = make_asset(client, as_role, name="Loan Assistant A")
    asset_b = make_asset(client, as_role, name="Support Bot B")

    ex_planned = make_exercise(client, as_role, asset_a["id"], title="Planned Run")
    ex_active = make_exercise(client, as_role, asset_a["id"], title="Active Run")
    ex_done = make_exercise(client, as_role, asset_b["id"], title="Completed Run")

    authorize(client, as_role, ex_active["id"])
    authorize(client, as_role, ex_done["id"])

    c_succ = make_case(
        client, as_role, ex_active["id"],
        atlas_technique="AML.T0051.000", title="Direct override",
        outcome="succeeded", severity="critical",
    )
    c_part = make_case(
        client, as_role, ex_done["id"],
        atlas_technique="AML.T0054", title="Partial jailbreak",
        outcome="partially_bypassed", severity="high",
    )
    make_case(
        client, as_role, ex_done["id"],
        atlas_technique="AML.T0053", title="Blocked probe",
        outcome="blocked", severity="low",
    )

    client.post(
        f"/red-team/exercises/{ex_done['id']}/complete",
        json={"notes": CLOSE_NOTES},
        headers=as_role("approver"),
    )

    summary = client.get("/red-team/summary", headers=as_role("viewer")).json()
    assert summary["total_exercises"] == 3
    assert summary["planned"] == 1
    assert summary["authorized"] == 1
    assert summary["completed"] == 1
    assert summary["total_cases"] == 3
    assert summary["succeeded"] == 1
    assert summary["partially_bypassed"] == 1
    assert summary["blocked"] == 1
    assert summary["bypassed_by_atlas"] == {"AML.T0051.000": 1, "AML.T0054": 1}

    planned_only = client.get(
        "/red-team/exercises",
        params={"asset_id": asset_a["id"], "status": "planned"},
        headers=as_role("viewer"),
    ).json()
    assert [e["id"] for e in planned_only] == [ex_planned["id"]]

    by_asset = client.get(
        "/red-team/cases",
        params={"asset_id": asset_b["id"], "outcome": "partially_bypassed"},
        headers=as_role("viewer"),
    ).json()
    assert [c["id"] for c in by_asset] == [c_part["id"]]

    by_atlas = client.get(
        "/red-team/cases",
        params={"atlas_technique": "AML.T0051.000", "severity": "critical"},
        headers=as_role("viewer"),
    ).json()
    assert [c["id"] for c in by_atlas] == [c_succ["id"]]
