import pytest

from src.ai_engine import ollama_client

PAYLOAD = {
    "name": "Role Test Assistant",
    "business_purpose": "Used to check who is allowed to do what.",
    "department": "IT",
    "owner_name": "Test Owner",
    "owner_email": "test.owner@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "high",
}
APPROVAL = {"decision": "approved", "notes": "Trying to approve this system."}
GOOD_OUTPUT = {
    "summary": "A test summary that is long enough to pass validation.",
    "risk_observations": ["Observation one."],
    "recommended_mitigations": ["Mitigation one."],
    "suggested_risk_level": "medium",
}

PROTECTED = [
    ("get", "/assets"),
    ("get", "/assets/summary"),
    ("get", "/assets/1"),
    ("post", "/assets"),
    ("patch", "/assets/1"),
    ("post", "/assets/1/approval"),
    ("get", "/assets/1/advisories"),
    ("post", "/assets/1/advisories"),
    ("get", "/system/ai-status"),
    ("get", "/audit-log"),
    ("get", "/users"),
    ("post", "/users"),
]


def make_asset(client, as_role):
    response = client.post("/assets", json=PAYLOAD, headers=as_role("analyst"))
    assert response.status_code == 201, response.text
    return response.json()


def forbidden(response):
    assert response.status_code == 403, response.text


@pytest.mark.parametrize("method,path", PROTECTED)
def test_every_protected_endpoint_needs_a_login(client, method, path):
    body = None if method == "get" else {}
    response = client.request(method.upper(), path, json=body)
    assert response.status_code == 401


def test_viewer_can_read(client, as_role, monkeypatch):
    monkeypatch.setattr(ollama_client, "check_status", lambda: {"reachable": False})
    asset = make_asset(client, as_role)
    viewer = as_role("viewer")
    assert client.get("/assets", headers=viewer).status_code == 200
    assert client.get("/assets/summary", headers=viewer).status_code == 200
    assert client.get(f"/assets/{asset['id']}", headers=viewer).status_code == 200
    assert client.get(f"/assets/{asset['id']}/advisories", headers=viewer).status_code == 200
    assert client.get("/system/ai-status", headers=viewer).status_code == 200


def test_viewer_cannot_change_anything(client, as_role):
    asset = make_asset(client, as_role)
    viewer = as_role("viewer")
    forbidden(client.post("/assets", json=dict(PAYLOAD, name="Another One"), headers=viewer))
    forbidden(client.patch(f"/assets/{asset['id']}", json={"owner_name": "Someone"}, headers=viewer))
    forbidden(client.post(f"/assets/{asset['id']}/approval", json=APPROVAL, headers=viewer))
    forbidden(client.post(f"/assets/{asset['id']}/advisories", headers=viewer))


def test_analyst_can_register_and_update(client, as_role):
    asset = make_asset(client, as_role)
    response = client.patch(
        f"/assets/{asset['id']}", json={"owner_name": "Bisi Alabi"},
        headers=as_role("analyst"),
    )
    assert response.status_code == 200


def test_analyst_cannot_approve_or_administer(client, as_role):
    asset = make_asset(client, as_role)
    analyst = as_role("analyst")
    forbidden(client.post(f"/assets/{asset['id']}/approval", json=APPROVAL, headers=analyst))
    forbidden(client.get("/audit-log", headers=analyst))
    forbidden(client.get("/users", headers=analyst))


def test_approver_can_approve_and_ask_for_advice(client, as_role, monkeypatch):
    monkeypatch.setattr(ollama_client, "generate_json", lambda prompt: GOOD_OUTPUT)
    asset = make_asset(client, as_role)
    approver = as_role("approver")
    assert client.post(f"/assets/{asset['id']}/advisories", headers=approver).status_code == 201
    assert client.post(f"/assets/{asset['id']}/approval", json=APPROVAL, headers=approver).status_code == 200


def test_approver_cannot_register_or_update(client, as_role):
    asset = make_asset(client, as_role)
    approver = as_role("approver")
    forbidden(client.post("/assets", json=dict(PAYLOAD, name="Another One"), headers=approver))
    forbidden(client.patch(f"/assets/{asset['id']}", json={"owner_name": "Someone"}, headers=approver))


def test_admin_can_read_and_manage_users(client, as_role):
    make_asset(client, as_role)
    admin = as_role("admin")
    assert client.get("/assets", headers=admin).status_code == 200
    assert client.get("/users", headers=admin).status_code == 200
    assert client.get("/audit-log", headers=admin).status_code == 200


def test_admin_cannot_approve_separation_of_duties(client, as_role):
    asset = make_asset(client, as_role)
    response = client.post(
        f"/assets/{asset['id']}/approval", json=APPROVAL, headers=as_role("admin")
    )
    forbidden(response)
    after = client.get(f"/assets/{asset['id']}", headers=as_role("viewer")).json()
    assert after["approval_status"] == "pending_review"
    assert after["approved_by"] is None


def test_admin_cannot_register_or_update_assets(client, as_role):
    asset = make_asset(client, as_role)
    admin = as_role("admin")
    forbidden(client.post("/assets", json=dict(PAYLOAD, name="Another One"), headers=admin))
    forbidden(client.patch(f"/assets/{asset['id']}", json={"owner_name": "Someone"}, headers=admin))
