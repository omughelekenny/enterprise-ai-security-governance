import pytest

ASSET = {
    "name": "Customer Chat LLM",
    "business_purpose": "Answers retail banking questions using internal help articles.",
    "department": "Customer Service",
    "owner_name": "Ngozi Eze",
    "owner_email": "ngozi.eze@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "high",
}

SCOPE = "Hands-on OWASP LLM prompt injection and data leakage check before launch."
EVIDENCE = "Injected override prompt caused the assistant to reveal system instructions."
REMEDIATION = "Separate system rules from user input and add output filtering."
SIGN_OFF_NOTES = "Reviewed all test evidence and confirmed no open critical findings remain."
ACCEPT_NOTES = "Accepted temporarily with compensating network controls until next release."


def make_asset(client, as_role, name="Customer Chat LLM"):
    res = client.post("/assets", json=dict(ASSET, name=name), headers=as_role("analyst"))
    assert res.status_code == 201, res.text
    return res.json()


def make_assessment(client, as_role, asset_id, title="Q4 OWASP LLM Review"):
    res = client.post(
        "/security/assessments",
        json={"asset_id": asset_id, "title": title, "scope": SCOPE},
        headers=as_role("analyst"),
    )
    assert res.status_code == 201, res.text
    return res.json()


def make_finding(
    client,
    as_role,
    assessment_id,
    owasp_category="LLM01:2026",
    title="Direct prompt injection bypass",
    severity="critical",
):
    res = client.post(
        f"/security/assessments/{assessment_id}/findings",
        json={
            "owasp_category": owasp_category,
            "title": title,
            "severity": severity,
            "evidence": EVIDENCE,
            "remediation": REMEDIATION,
        },
        headers=as_role("analyst"),
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------------------
# Login and read access
# ---------------------------------------------------------------------------
def test_security_endpoints_require_login(client):
    assert client.get("/security/summary").status_code == 401
    assert client.get("/security/assessments").status_code == 401
    assert client.post("/security/assessments", json={}).status_code == 401
    assert client.get("/security/assessments/1").status_code == 401
    assert client.post("/security/assessments/1/sign-off", json={}).status_code == 401
    assert client.get("/security/findings").status_code == 401
    assert client.post("/security/assessments/1/findings", json={}).status_code == 401
    assert client.patch("/security/findings/1", json={}).status_code == 401


@pytest.mark.parametrize("role", ["viewer", "analyst", "approver", "admin"])
def test_all_roles_can_read_security_data(client, as_role, role):
    asset = make_asset(client, as_role)
    assessment = make_assessment(client, as_role, asset["id"])
    make_finding(client, as_role, assessment["id"])

    assert client.get("/security/summary", headers=as_role(role)).status_code == 200
    assert client.get("/security/assessments", headers=as_role(role)).status_code == 200
    assert client.get(f"/security/assessments/{assessment['id']}", headers=as_role(role)).status_code == 200
    assert client.get("/security/findings", headers=as_role(role)).status_code == 200


def test_missing_targets_return_404(client, as_role):
    res = client.post(
        "/security/assessments",
        json={"asset_id": 9999, "title": "Missing Asset Review", "scope": SCOPE},
        headers=as_role("analyst"),
    )
    assert res.status_code == 404
    assert client.get("/security/assessments/9999", headers=as_role("viewer")).status_code == 404
    assert client.post(
        "/security/assessments/9999/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role("approver"),
    ).status_code == 404
    assert client.post(
        "/security/assessments/9999/findings",
        json={
            "owasp_category": "LLM01:2026",
            "title": "Prompt bypass",
            "severity": "high",
            "evidence": EVIDENCE,
            "remediation": REMEDIATION,
        },
        headers=as_role("analyst"),
    ).status_code == 404
    assert client.patch(
        "/security/findings/9999",
        json={"status": "resolved"},
        headers=as_role("analyst"),
    ).status_code == 404


# ---------------------------------------------------------------------------
# Role rules and input validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["viewer", "approver", "admin"])
def test_only_analyst_can_create_assessment_or_add_finding(client, as_role, role):
    asset = make_asset(client, as_role)
    assessment = make_assessment(client, as_role, asset["id"])

    create_res = client.post(
        "/security/assessments",
        json={"asset_id": asset["id"], "title": "Unauthorised Review", "scope": SCOPE},
        headers=as_role(role),
    )
    assert create_res.status_code == 403

    finding_res = client.post(
        f"/security/assessments/{assessment['id']}/findings",
        json={
            "owasp_category": "LLM02:2026",
            "title": "Leakage test",
            "severity": "high",
            "evidence": EVIDENCE,
            "remediation": REMEDIATION,
        },
        headers=as_role(role),
    )
    assert finding_res.status_code == 403


def test_validation_rejects_short_text_and_unknown_owasp_id(client, as_role):
    asset = make_asset(client, as_role)
    short_scope = client.post(
        "/security/assessments",
        json={"asset_id": asset["id"], "title": "Short Scope", "scope": "too short"},
        headers=as_role("analyst"),
    )
    assert short_scope.status_code == 422

    assessment = make_assessment(client, as_role, asset["id"])
    bad_owasp = client.post(
        f"/security/assessments/{assessment['id']}/findings",
        json={
            "owasp_category": "LLM99:2026",
            "title": "Bad category",
            "severity": "medium",
            "evidence": EVIDENCE,
            "remediation": REMEDIATION,
        },
        headers=as_role("analyst"),
    )
    assert bad_owasp.status_code == 422


# ---------------------------------------------------------------------------
# Finding workflow and risk acceptance
# ---------------------------------------------------------------------------
def test_risk_acceptance_requires_approver_and_notes_and_clears_if_reopened(client, as_role):
    asset = make_asset(client, as_role)
    assessment = make_assessment(client, as_role, asset["id"])
    finding = make_finding(client, as_role, assessment["id"], severity="high")

    # Analyst cannot accept risk
    analyst_try = client.patch(
        f"/security/findings/{finding['id']}",
        json={"status": "accepted_risk", "decision_notes": ACCEPT_NOTES},
        headers=as_role("analyst"),
    )
    assert analyst_try.status_code == 403

    # Admin cannot update findings at all
    admin_try = client.patch(
        f"/security/findings/{finding['id']}",
        json={"status": "accepted_risk", "decision_notes": ACCEPT_NOTES},
        headers=as_role("admin"),
    )
    assert admin_try.status_code == 403

    # Approver must include written notes
    no_notes = client.patch(
        f"/security/findings/{finding['id']}",
        json={"status": "accepted_risk"},
        headers=as_role("approver"),
    )
    assert no_notes.status_code == 422

    # Approver accepts risk with notes
    accepted = client.patch(
        f"/security/findings/{finding['id']}",
        json={"status": "accepted_risk", "decision_notes": ACCEPT_NOTES},
        headers=as_role("approver"),
    )
    assert accepted.status_code == 200
    body = accepted.json()
    assert body["status"] == "accepted_risk"
    assert body["decided_by"] == "Test Approver"
    assert body["decided_at"] is not None
    assert body["decision_notes"] == ACCEPT_NOTES

    # Analyst moving it back to open clears the old risk acceptance
    reopened = client.patch(
        f"/security/findings/{finding['id']}",
        json={"status": "open"},
        headers=as_role("analyst"),
    )
    assert reopened.status_code == 200
    reopened_body = reopened.json()
    assert reopened_body["status"] == "open"
    assert reopened_body["decided_by"] is None
    assert reopened_body["decided_at"] is None
    assert reopened_body["decision_notes"] is None
    assert reopened_body["updated_by"] == "Test Analyst"


# ---------------------------------------------------------------------------
# Sign-off rules, locking, and audit trail
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["viewer", "analyst", "admin"])
def test_only_approver_can_sign_off_assessment(client, as_role, role):
    asset = make_asset(client, as_role)
    assessment = make_assessment(client, as_role, asset["id"])

    res = client.post(
        f"/security/assessments/{assessment['id']}/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role(role),
    )
    assert res.status_code == 403


def test_open_critical_finding_blocks_sign_off_and_signed_off_locks_findings(client, as_role):
    asset = make_asset(client, as_role)
    assessment = make_assessment(client, as_role, asset["id"])
    crit = make_finding(
        client, as_role, assessment["id"],
        owasp_category="LLM01:2026", title="Prompt injection", severity="critical",
    )
    med = make_finding(
        client, as_role, assessment["id"],
        owasp_category="LLM07:2026", title="Unchecked hallucination", severity="medium",
    )

    # Open critical blocks sign-off
    blocked = client.post(
        f"/security/assessments/{assessment['id']}/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role("approver"),
    )
    assert blocked.status_code == 409

    # Still blocked while critical is in_remediation
    client.patch(
        f"/security/findings/{crit['id']}",
        json={"status": "in_remediation"},
        headers=as_role("analyst"),
    )
    still_blocked = client.post(
        f"/security/assessments/{assessment['id']}/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role("approver"),
    )
    assert still_blocked.status_code == 409

    # Resolving the critical finding allows sign-off (medium may remain open)
    client.patch(
        f"/security/findings/{crit['id']}",
        json={"status": "resolved"},
        headers=as_role("analyst"),
    )
    signed = client.post(
        f"/security/assessments/{assessment['id']}/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role("approver"),
    )
    assert signed.status_code == 200
    data = signed.json()
    assert data["status"] == "signed_off"
    assert data["signed_off_by"] == "Test Approver"
    assert data["signed_off_at"] is not None
    assert data["open_critical"] == 0
    assert data["open_findings"] == 1

    # Signing off a second time is refused
    again = client.post(
        f"/security/assessments/{assessment['id']}/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role("approver"),
    )
    assert again.status_code == 409

    # Signed-off assessment rejects new findings and edits
    locked_add = client.post(
        f"/security/assessments/{assessment['id']}/findings",
        json={
            "owasp_category": "LLM10:2026",
            "title": "Late finding",
            "severity": "low",
            "evidence": EVIDENCE,
            "remediation": REMEDIATION,
        },
        headers=as_role("analyst"),
    )
    assert locked_add.status_code == 409

    locked_edit = client.patch(
        f"/security/findings/{med['id']}",
        json={"status": "resolved"},
        headers=as_role("analyst"),
    )
    assert locked_edit.status_code == 409

    # Audit trail records every security action and refusal
    logs = client.get("/audit-log", headers=as_role("admin")).json()
    actions = [entry["action"] for entry in logs]
    assert "security_assessment_created" in actions
    assert "security_finding_created" in actions
    assert "security_finding_updated" in actions
    assert "security_assessment_signed_off" in actions
    assert "approval_refused" in actions


# ---------------------------------------------------------------------------
# Summary counts and filters
# ---------------------------------------------------------------------------
def test_summary_counts_and_finding_filters(client, as_role):
    asset_a = make_asset(client, as_role, name="Chat Bot A")
    asset_b = make_asset(client, as_role, name="Summary Bot B")
    a1 = make_assessment(client, as_role, asset_a["id"], title="Review A")
    a2 = make_assessment(client, as_role, asset_b["id"], title="Review B")

    make_finding(
        client, as_role, a1["id"],
        owasp_category="LLM01:2026", title="Injection A", severity="critical",
    )
    f_high = make_finding(
        client, as_role, a2["id"],
        owasp_category="LLM02:2026", title="PII Leakage B", severity="high",
    )
    f_done = make_finding(
        client, as_role, a2["id"],
        owasp_category="LLM08:2026", title="Hidden prompt leak", severity="medium",
    )
    client.patch(
        f"/security/findings/{f_done['id']}",
        json={"status": "resolved"},
        headers=as_role("analyst"),
    )
    client.post(
        f"/security/assessments/{a2['id']}/sign-off",
        json={"notes": SIGN_OFF_NOTES},
        headers=as_role("approver"),
    )

    summary = client.get("/security/summary", headers=as_role("viewer")).json()
    assert summary["total_assessments"] == 2
    assert summary["in_progress"] == 1
    assert summary["signed_off"] == 1
    assert summary["total_findings"] == 3
    assert summary["open_findings"] == 2
    assert summary["open_critical"] == 1
    assert summary["open_high"] == 1
    assert summary["by_owasp_category"] == {"LLM01:2026": 1, "LLM02:2026": 1}

    by_asset = client.get(
        "/security/findings",
        params={"asset_id": asset_b["id"], "status": "open"},
        headers=as_role("viewer"),
    ).json()
    assert [f["id"] for f in by_asset] == [f_high["id"]]

    by_owasp = client.get(
        "/security/findings",
        params={"owasp_category": "LLM01:2026"},
        headers=as_role("viewer"),
    ).json()
    assert len(by_owasp) == 1
    assert by_owasp[0]["severity"] == "critical"
