ASSET = {
    "name": "Unified Risk Test Assistant",
    "business_purpose": "Internal policy Q&A assistant for branch staff.",
    "department": "Operations",
    "owner_name": "Kemi Adeyemi",
    "owner_email": "kemi.adeyemi@meridiantrust.example",
    "model_name": "xgboost-v2",
    "model_provider": "Internal",
    "deployment_environment": "on-premises",
    "data_sensitivity": "internal",
    "lifecycle_stage": "development",
    "risk_level": "low",
}


def test_security_red_team_and_monitoring_signals_raise_and_lower_risk_score(client, as_role):
    asset = client.post("/assets", json=ASSET, headers=as_role("analyst")).json()
    aid = asset["id"]

    baseline = client.get(f"/risk/assets/{aid}", headers=as_role("viewer")).json()
    base_score = baseline["total_score"]

    # 1. Open critical OWASP finding adds +6 points
    sa = client.post(
        "/security/assessments",
        json={"asset_id": aid, "title": "Pre-release OWASP check", "scope": "Prompt and output checks."},
        headers=as_role("analyst"),
    ).json()
    finding = client.post(
        f"/security/assessments/{sa['id']}/findings",
        json={
            "owasp_category": "LLM01:2026",
            "title": "Prompt override",
            "severity": "critical",
            "evidence": "System prompt overridden via user input.",
            "remediation": "Separate system instructions from untrusted text.",
        },
        headers=as_role("analyst"),
    ).json()

    after_finding = client.get(f"/risk/assets/{aid}", headers=as_role("viewer")).json()
    assert after_finding["total_score"] == base_score + 6

    # 2. Bypassed MITRE ATLAS red team case adds +5 points
    ex = client.post(
        "/red-team/exercises",
        json={
            "asset_id": aid,
            "title": "Staging red team",
            "objective": "Test indirect prompt injection controls.",
            "rules_of_engagement": "Staging only with synthetic data.",
        },
        headers=as_role("analyst"),
    ).json()
    client.post(
        f"/red-team/exercises/{ex['id']}/authorize",
        json={"notes": "Approved for staging window."},
        headers=as_role("approver"),
    )
    client.post(
        f"/red-team/exercises/{ex['id']}/cases",
        json={
            "atlas_technique": "AML.T0051.001",
            "title": "PDF indirect injection",
            "attack_summary": "Hidden text in uploaded document.",
            "observed_result": "Assistant followed hidden instruction.",
            "outcome": "succeeded",
            "severity": "high",
            "recommended_fix": "Sanitize document text before prompting.",
        },
        headers=as_role("analyst"),
    )

    after_rt = client.get(f"/risk/assets/{aid}", headers=as_role("viewer")).json()
    assert after_rt["total_score"] == base_score + 11

    # 3. Active high monitoring alert adds +4 points
    alert = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": aid,
            "title": "Suspicious prompt burst",
            "category": "prompt_injection",
            "severity": "high",
            "source": "API Gateway WAF",
            "details": "Multiple injection patterns blocked and logged.",
        },
        headers=as_role("analyst"),
    ).json()

    after_alert = client.get(f"/risk/assets/{aid}", headers=as_role("viewer")).json()
    assert after_alert["total_score"] == base_score + 15

    # Resolving the finding and closing the alert drops those points back off
    client.patch(
        f"/security/findings/{finding['id']}",
        json={"status": "resolved"},
        headers=as_role("analyst"),
    )
    client.patch(
        f"/monitoring/alerts/{alert['id']}",
        json={"status": "resolved", "closing_notes": "Blocked source IP and updated WAF rule."},
        headers=as_role("analyst"),
    )

    after_fix = client.get(f"/risk/assets/{aid}", headers=as_role("viewer")).json()
    assert after_fix["total_score"] == base_score + 5
