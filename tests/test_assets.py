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


def register(client, **overrides):
    response = client.post("/assets", json=make_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def decision(**overrides):
    body = {
        "decision": "approved",
        "approved_by": "Funke Adeyemi (Head of Model Risk)",
        "notes": "Reviewed controls and testing evidence.",
    }
    body.update(overrides)
    return body


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_new_asset_starts_pending_review(client):
    asset = register(client)
    assert asset["approval_status"] == "pending_review"
    assert asset["approved_by"] is None


def test_duplicate_name_rejected(client):
    register(client)
    response = client.post("/assets", json=make_payload())
    assert response.status_code == 409


def test_bad_email_rejected(client):
    response = client.post("/assets", json=make_payload(owner_email="not-an-email"))
    assert response.status_code == 422


def test_unknown_environment_rejected(client):
    response = client.post("/assets", json=make_payload(deployment_environment="moon"))
    assert response.status_code == 422


def test_cannot_set_approval_fields_at_registration(client):
    response = client.post(
        "/assets", json=make_payload(approval_status="approved", approved_by="Me")
    )
    assert response.status_code == 422


def test_get_missing_asset_returns_404(client):
    assert client.get("/assets/999").status_code == 404


def test_list_filters(client):
    register(client, name="Asset One", department="IT", risk_level="low")
    register(client, name="Asset Two", department="Compliance", risk_level="high")
    by_dept = client.get("/assets", params={"department": "IT"}).json()
    by_risk = client.get("/assets", params={"risk_level": "high"}).json()
    assert [a["name"] for a in by_dept] == ["Asset One"]
    assert [a["name"] for a in by_risk] == ["Asset Two"]


def test_patch_cannot_change_approval_fields(client):
    asset = register(client)
    response = client.patch(f"/assets/{asset['id']}", json={"approval_status": "approved"})
    assert response.status_code == 422


def test_approval_records_named_human_and_time(client):
    asset = register(client)
    response = client.post(f"/assets/{asset['id']}/approval", json=decision())
    body = response.json()
    assert response.status_code == 200
    assert body["approval_status"] == "approved"
    assert body["approved_by"] == "Funke Adeyemi (Head of Model Risk)"
    assert body["approved_at"] is not None


def test_approval_requires_notes(client):
    asset = register(client)
    response = client.post(f"/assets/{asset['id']}/approval", json=decision(notes="ok"))
    assert response.status_code == 422


def test_pending_is_not_a_decision(client):
    asset = register(client)
    response = client.post(
        f"/assets/{asset['id']}/approval", json=decision(decision="pending_review")
    )
    assert response.status_code == 422


def test_critical_risk_cannot_be_fully_approved(client):
    asset = register(client, risk_level="critical")
    blocked = client.post(f"/assets/{asset['id']}/approval", json=decision())
    allowed = client.post(
        f"/assets/{asset['id']}/approval", json=decision(decision="conditionally_approved")
    )
    assert blocked.status_code == 409
    assert allowed.status_code == 200


def test_material_change_resets_approval(client):
    asset = register(client)
    client.post(f"/assets/{asset['id']}/approval", json=decision())
    response = client.patch(f"/assets/{asset['id']}", json={"data_sensitivity": "restricted"})
    body = response.json()
    assert body["approval_status"] == "pending_review"
    assert body["approved_by"] is None


def test_non_material_change_keeps_approval(client):
    asset = register(client)
    client.post(f"/assets/{asset['id']}/approval", json=decision())
    response = client.patch(f"/assets/{asset['id']}", json={"owner_name": "Bisi Alabi"})
    assert response.json()["approval_status"] == "approved"


def test_summary_counts(client):
    register(client, name="Asset One", risk_level="low")
    register(client, name="Asset Two", risk_level="high")
    summary = client.get("/assets/summary").json()
    assert summary["total"] == 2
    assert summary["by_risk_level"] == {"low": 1, "high": 1}
