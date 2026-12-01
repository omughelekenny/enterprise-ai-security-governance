def make_payload(**overrides):
    payload = {
        "name": "Customer Support Assistant",
        "business_purpose": "Answers retail customer questions about accounts and cards.",
        "department": "Customer Service",
        "owner_name": "Adaeze Okafor",
        "owner_email": "adaeze.okafor@meridiantrust.example",
        "model_name": "llama3.2:3b",
        "model_provider": "Meta (via Ollama)",
        "deployment_environment": "on-premises",
        "data_sensitivity": "confidential",
        "risk_level": "high",
        "lifecycle_stage": "testing",
    }
    payload.update(overrides)
    return payload


def register(client, as_role, **overrides):
    response = client.post(
        "/assets", json=make_payload(**overrides), headers=as_role("analyst")
    )
    assert response.status_code == 201, response.text
    return response.json()


def decision(**overrides):
    body = {
        "decision": "approved",
        "notes": "Reviewed controls and testing evidence.",
    }
    body.update(overrides)
    return body


def approve(client, as_role, asset_id, **overrides):
    return client.post(
        f"/assets/{asset_id}/approval",
        json=decision(**overrides),
        headers=as_role("approver"),
    )


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_new_asset_starts_pending_review(client, as_role):
    asset = register(client, as_role)
    assert asset["approval_status"] == "pending_review"
    assert asset["approved_by"] is None


def test_duplicate_name_rejected(client, as_role):
    register(client, as_role)
    response = client.post("/assets", json=make_payload(), headers=as_role("analyst"))
    assert response.status_code == 409


def test_bad_email_rejected(client, as_role):
    response = client.post(
        "/assets", json=make_payload(owner_email="not-an-email"),
        headers=as_role("analyst"),
    )
    assert response.status_code == 422


def test_unknown_environment_rejected(client, as_role):
    response = client.post(
        "/assets", json=make_payload(deployment_environment="moon"),
        headers=as_role("analyst"),
    )
    assert response.status_code == 422


def test_cannot_set_approval_fields_at_registration(client, as_role):
    response = client.post(
        "/assets",
        json=make_payload(approval_status="approved", approved_by="Me"),
        headers=as_role("analyst"),
    )
    assert response.status_code == 422


def test_get_missing_asset_returns_404(client, as_role):
    assert client.get("/assets/999", headers=as_role("viewer")).status_code == 404


def test_list_filters(client, as_role):
    register(client, as_role, name="Asset One", department="IT", risk_level="low")
    register(client, as_role, name="Asset Two", department="Compliance", risk_level="high")
    viewer = as_role("viewer")
    by_dept = client.get("/assets", params={"department": "IT"}, headers=viewer).json()
    by_risk = client.get("/assets", params={"risk_level": "high"}, headers=viewer).json()
    assert [a["name"] for a in by_dept] == ["Asset One"]
    assert [a["name"] for a in by_risk] == ["Asset Two"]


def test_patch_cannot_change_approval_fields(client, as_role):
    asset = register(client, as_role)
    response = client.patch(
        f"/assets/{asset['id']}", json={"approval_status": "approved"},
        headers=as_role("analyst"),
    )
    assert response.status_code == 422


def test_approval_records_the_logged_in_human_and_time(client, as_role):
    asset = register(client, as_role)
    response = approve(client, as_role, asset["id"])
    body = response.json()
    assert response.status_code == 200
    assert body["approval_status"] == "approved"
    assert body["approved_by"] == "Test Approver"  # taken from the login
    assert body["approved_at"] is not None


def test_approver_name_cannot_be_typed_into_the_request(client, as_role):
    asset = register(client, as_role)
    response = client.post(
        f"/assets/{asset['id']}/approval",
        json=decision(approved_by="Chinedu Obi (CISO)"),
        headers=as_role("approver"),
    )
    assert response.status_code == 422
    after = client.get(f"/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert after["approval_status"] == "pending_review"


def test_approval_requires_notes(client, as_role):
    asset = register(client, as_role)
    assert approve(client, as_role, asset["id"], notes="ok").status_code == 422


def test_pending_is_not_a_decision(client, as_role):
    asset = register(client, as_role)
    response = approve(client, as_role, asset["id"], decision="pending_review")
    assert response.status_code == 422


def test_critical_risk_cannot_be_fully_approved(client, as_role):
    asset = register(client, as_role, risk_level="critical")
    blocked = approve(client, as_role, asset["id"])
    allowed = approve(client, as_role, asset["id"], decision="conditionally_approved")
    assert blocked.status_code == 409
    assert allowed.status_code == 200


def test_material_change_resets_approval(client, as_role):
    asset = register(client, as_role)
    approve(client, as_role, asset["id"])
    response = client.patch(
        f"/assets/{asset['id']}", json={"data_sensitivity": "restricted"},
        headers=as_role("analyst"),
    )
    body = response.json()
    assert body["approval_status"] == "pending_review"
    assert body["approved_by"] is None


def test_non_material_change_keeps_approval(client, as_role):
    asset = register(client, as_role)
    approve(client, as_role, asset["id"])
    response = client.patch(
        f"/assets/{asset['id']}", json={"owner_name": "Bisi Alabi"},
        headers=as_role("analyst"),
    )
    assert response.json()["approval_status"] == "approved"


def test_summary_counts(client, as_role):
    register(client, as_role, name="Asset One", risk_level="low")
    register(client, as_role, name="Asset Two", risk_level="high")
    summary = client.get("/assets/summary", headers=as_role("viewer")).json()
    assert summary["total"] == 2
    assert summary["by_risk_level"] == {"low": 1, "high": 1}
