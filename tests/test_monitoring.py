import pytest

ASSET = {
    "name": "Retail Banking Copilot",
    "business_purpose": "Assists branch staff with policy lookups and account queries.",
    "department": "Retail Operations",
    "owner_name": "Amina Bello",
    "owner_email": "amina.bello@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "high",
}

DETAILS = "WAF flagged repeated prompt override payloads targeting the branch copilot endpoint."
TRIAGE_NOTES = "Confirmed anomalous source IP and isolated session token for further review."
CLOSE_NOTES = "Blocked offending session, patched prompt filter, and verified no data left the network."


def make_asset(client, as_role, name="Retail Banking Copilot"):
    res = client.post("/assets", json=dict(ASSET, name=name), headers=as_role("analyst"))
    assert res.status_code == 201, res.text
    return res.json()


def make_alert(
    client,
    as_role,
    asset_id,
    title="Repeated prompt injection attempts",
    category="prompt_injection",
    severity="critical",
    source="API Gateway WAF",
):
    res = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": asset_id,
            "title": title,
            "category": category,
            "severity": severity,
            "source": source,
            "details": DETAILS,
        },
        headers=as_role("analyst"),
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------------------
# Login and read access
# ---------------------------------------------------------------------------
def test_monitoring_endpoints_require_login(client):
    assert client.get("/monitoring/summary").status_code == 401
    assert client.get("/monitoring/alerts").status_code == 401
    assert client.get("/monitoring/alerts/1").status_code == 401
    assert client.post("/monitoring/alerts", json={}).status_code == 401
    assert client.patch("/monitoring/alerts/1", json={}).status_code == 401


@pytest.mark.parametrize("role", ["viewer", "analyst", "approver", "admin"])
def test_all_roles_can_read_monitoring_data(client, as_role, role):
    asset = make_asset(client, as_role)
    alert = make_alert(client, as_role, asset["id"])

    assert client.get("/monitoring/summary", headers=as_role(role)).status_code == 200
    assert client.get("/monitoring/alerts", headers=as_role(role)).status_code == 200
    assert client.get(f"/monitoring/alerts/{alert['id']}", headers=as_role(role)).status_code == 200


def test_missing_targets_return_404(client, as_role):
    missing_asset = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": 9999,
            "title": "Orphan alert",
            "category": "data_leakage",
            "severity": "high",
            "source": "SIEM",
            "details": DETAILS,
        },
        headers=as_role("analyst"),
    )
    assert missing_asset.status_code == 404
    assert client.get("/monitoring/alerts/9999", headers=as_role("viewer")).status_code == 404
    assert client.patch(
        "/monitoring/alerts/9999",
        json={"status": "investigating"},
        headers=as_role("analyst"),
    ).status_code == 404


# ---------------------------------------------------------------------------
# Role rules and input validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["viewer", "approver", "admin"])
def test_only_analyst_can_create_alert(client, as_role, role):
    asset = make_asset(client, as_role)
    res = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": asset["id"],
            "title": "Unauthorized alert",
            "category": "policy_violation",
            "severity": "medium",
            "source": "SIEM",
            "details": DETAILS,
        },
        headers=as_role(role),
    )
    assert res.status_code == 403


def test_validation_rejects_short_details_and_unknown_category(client, as_role):
    asset = make_asset(client, as_role)
    short_details = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": asset["id"],
            "title": "Short details",
            "category": "cost_spike",
            "severity": "low",
            "source": "Billing",
            "details": "too short",
        },
        headers=as_role("analyst"),
    )
    assert short_details.status_code == 422

    bad_category = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": asset["id"],
            "title": "Bad category",
            "category": "unknown_event",
            "severity": "low",
            "source": "SIEM",
            "details": DETAILS,
        },
        headers=as_role("analyst"),
    )
    assert bad_category.status_code == 422


# ---------------------------------------------------------------------------
# Triage, critical closure gate, reopening, and audit trail
# ---------------------------------------------------------------------------
def test_critical_alert_requires_approver_to_close_and_reopen_clears_closure(client, as_role):
    asset = make_asset(client, as_role)
    crit = make_alert(client, as_role, asset["id"], severity="critical")
    high = make_alert(
        client, as_role, asset["id"],
        title="Token usage spike", category="cost_spike", severity="high",
    )

    # Analyst can triage a critical alert
    triaged = client.patch(
        f"/monitoring/alerts/{crit['id']}",
        json={"status": "investigating", "triage_notes": TRIAGE_NOTES},
        headers=as_role("analyst"),
    )
    assert triaged.status_code == 200
    assert triaged.json()["status"] == "investigating"
    assert triaged.json()["triage_notes"] == TRIAGE_NOTES

    # Analyst cannot close a critical alert
    analyst_close_crit = client.patch(
        f"/monitoring/alerts/{crit['id']}",
        json={"status": "resolved", "closing_notes": CLOSE_NOTES},
        headers=as_role("analyst"),
    )
    assert analyst_close_crit.status_code == 403

    # Admin cannot update or close alerts
    admin_try = client.patch(
        f"/monitoring/alerts/{crit['id']}",
        json={"status": "resolved", "closing_notes": CLOSE_NOTES},
        headers=as_role("admin"),
    )
    assert admin_try.status_code == 403

    # Closing requires written notes
    no_notes = client.patch(
        f"/monitoring/alerts/{crit['id']}",
        json={"status": "resolved"},
        headers=as_role("approver"),
    )
    assert no_notes.status_code == 422

    # Approver closes the critical alert
    closed_crit = client.patch(
        f"/monitoring/alerts/{crit['id']}",
        json={"status": "resolved", "closing_notes": CLOSE_NOTES},
        headers=as_role("approver"),
    )
    assert closed_crit.status_code == 200
    body = closed_crit.json()
    assert body["status"] == "resolved"
    assert body["closed_by"] == "Test Approver"
    assert body["closed_at"] is not None
    assert body["closing_notes"] == CLOSE_NOTES

    # Analyst can close a non-critical alert with written notes
    closed_high = client.patch(
        f"/monitoring/alerts/{high['id']}",
        json={"status": "false_positive", "closing_notes": CLOSE_NOTES},
        headers=as_role("analyst"),
    )
    assert closed_high.status_code == 200
    assert closed_high.json()["closed_by"] == "Test Analyst"

    # Reopening a closed alert clears the old closure record
    reopened = client.patch(
        f"/monitoring/alerts/{crit['id']}",
        json={"status": "open"},
        headers=as_role("analyst"),
    )
    assert reopened.status_code == 200
    reopened_body = reopened.json()
    assert reopened_body["status"] == "open"
    assert reopened_body["closed_by"] is None
    assert reopened_body["closed_at"] is None
    assert reopened_body["closing_notes"] is None

    # Audit log captures creation, updates, closure, and denied critical close
    logs = client.get("/audit-log", headers=as_role("admin")).json()
    actions = [entry["action"] for entry in logs]
    assert "security_alert_created" in actions
    assert "security_alert_updated" in actions
    assert "security_alert_closed" in actions
    assert "access_denied" in actions


# ---------------------------------------------------------------------------
# Summary counts and filters
# ---------------------------------------------------------------------------
def test_monitoring_summary_and_filters(client, as_role):
    asset_a = make_asset(client, as_role, name="Copilot A")
    asset_b = make_asset(client, as_role, name="Fraud Model B")

    a_crit = make_alert(
        client, as_role, asset_a["id"],
        title="Prompt leak A", category="prompt_injection", severity="critical",
    )
    a_high = make_alert(
        client, as_role, asset_b["id"],
        title="PII output B", category="data_leakage", severity="high",
    )
    a_res = make_alert(
        client, as_role, asset_b["id"],
        title="Drift warning B", category="model_drift", severity="medium",
    )
    a_fp = make_alert(
        client, as_role, asset_a["id"],
        title="Benign spike A", category="cost_spike", severity="low",
    )

    client.patch(
        f"/monitoring/alerts/{a_res['id']}",
        json={"status": "resolved", "closing_notes": CLOSE_NOTES},
        headers=as_role("analyst"),
    )
    client.patch(
        f"/monitoring/alerts/{a_fp['id']}",
        json={"status": "false_positive", "closing_notes": CLOSE_NOTES},
        headers=as_role("analyst"),
    )

    summary = client.get("/monitoring/summary", headers=as_role("viewer")).json()
    assert summary["total_alerts"] == 4
    assert summary["open_alerts"] == 2
    assert summary["open_critical"] == 1
    assert summary["open_high"] == 1
    assert summary["resolved_alerts"] == 1
    assert summary["false_positives"] == 1
    assert summary["by_category"] == {"prompt_injection": 1, "data_leakage": 1}
    assert summary["by_severity"] == {"critical": 1, "high": 1}

    by_asset = client.get(
        "/monitoring/alerts",
        params={"asset_id": asset_b["id"], "status": "open"},
        headers=as_role("viewer"),
    ).json()
    assert [a["id"] for a in by_asset] == [a_high["id"]]

    by_cat = client.get(
        "/monitoring/alerts",
        params={"category": "prompt_injection", "severity": "critical"},
        headers=as_role("viewer"),
    ).json()
    assert [a["id"] for a in by_cat] == [a_crit["id"]]
