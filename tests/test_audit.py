import pytest
from sqlalchemy import select

from src.models import AuditLog, AuditLogImmutable

PAYLOAD = {
    "name": "Audit Test Assistant",
    "business_purpose": "Used to check that actions are written to the audit log.",
    "department": "IT",
    "owner_name": "Test Owner",
    "owner_email": "test.owner@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "high",
}
APPROVAL = {"decision": "approved", "notes": "Approved for the audit test."}
NEW_USER = {
    "username": "new.person",
    "full_name": "New Person",
    "role": "viewer",
    "password": "a-long-enough-password",
}


def make_asset(client, as_role, **overrides):
    response = client.post(
        "/assets", json=dict(PAYLOAD, **overrides), headers=as_role("analyst")
    )
    assert response.status_code == 201, response.text
    return response.json()


def audit_rows(client, as_role, **params):
    response = client.get(
        "/audit-log", params={"limit": 500, **params}, headers=as_role("admin")
    )
    assert response.status_code == 200, response.text
    return response.json()


def find(rows, action, **match):
    return [
        r for r in rows
        if r["action"] == action and all(r[k] == v for k, v in match.items())
    ]


def test_logins_good_and_bad_are_logged(client, as_role):
    as_role("analyst")  # this logs in
    client.post("/auth/login", json={"username": "ghost.user", "password": "whatever-password"})
    client.post("/auth/login", json={"username": "test.analyst", "password": "wrong-password-1"})
    rows = audit_rows(client, as_role)
    assert find(rows, "login_success", actor_username="test.analyst")
    assert find(rows, "login_failed", actor_username="ghost.user", outcome="failure")
    assert find(rows, "login_failed", actor_username="test.analyst", outcome="failure")


def test_a_password_typed_into_the_username_box_never_reaches_the_log(client, as_role):
    typed = "Pass1 Secret Typed Here"
    client.post("/auth/login", json={"username": typed, "password": "x-wrong-password"})
    rows = audit_rows(client, as_role)
    assert find(rows, "login_failed", actor_username="(invalid format)")
    assert "secret typed" not in str(rows).lower()


def test_register_update_and_approval_are_logged_with_the_actor(client, as_role):
    asset = make_asset(client, as_role)
    client.patch(
        f"/assets/{asset['id']}", json={"owner_name": "Bisi Alabi"},
        headers=as_role("analyst"),
    )
    client.post(f"/assets/{asset['id']}/approval", json=APPROVAL, headers=as_role("approver"))
    rows = audit_rows(client, as_role)
    assert find(rows, "asset_registered", actor_username="test.analyst", target_id=asset["id"])
    updated = find(rows, "asset_updated", actor_username="test.analyst", target_id=asset["id"])
    assert updated and "owner_name" in updated[0]["detail"]
    assert find(
        rows, "approval_recorded", actor_username="test.approver",
        actor_role="approver", outcome="success",
    )


def test_refused_approvals_and_denied_access_are_logged(client, as_role):
    critical = make_asset(client, as_role, risk_level="critical")
    client.post(f"/assets/{critical['id']}/approval", json=APPROVAL, headers=as_role("approver"))
    client.post(f"/assets/{critical['id']}/approval", json=APPROVAL, headers=as_role("admin"))
    rows = audit_rows(client, as_role)
    assert find(rows, "approval_refused", actor_username="test.approver", outcome="denied")
    denied = find(rows, "access_denied", actor_username="test.admin", outcome="denied")
    assert denied and f"/assets/{critical['id']}/approval" in denied[0]["detail"]


def test_logout_and_user_creation_are_logged(client, as_role):
    client.post("/auth/logout", headers=as_role("analyst"))
    client.post("/users", json=NEW_USER, headers=as_role("admin"))
    rows = audit_rows(client, as_role)
    assert find(rows, "logout", actor_username="test.analyst")
    created = find(rows, "user_created", actor_username="test.admin")
    assert created and "new.person" in created[0]["detail"]


def test_only_admin_can_read_the_audit_log(client, as_role):
    assert client.get("/audit-log").status_code == 401
    for role in ("viewer", "analyst", "approver"):
        assert client.get("/audit-log", headers=as_role(role)).status_code == 403
    assert client.get("/audit-log", headers=as_role("admin")).status_code == 200


def test_audit_log_is_newest_first_and_can_be_filtered(client, as_role):
    as_role("analyst")
    as_role("viewer")
    rows = audit_rows(client, as_role)
    ids = [r["id"] for r in rows]
    assert ids == sorted(ids, reverse=True)
    only_logins = audit_rows(client, as_role, action="login_success")
    assert only_logins and all(r["action"] == "login_success" for r in only_logins)
    bad = client.get("/audit-log", params={"action": "nonsense"}, headers=as_role("admin"))
    assert bad.status_code == 422


def test_audit_rows_cannot_be_changed_or_deleted(client, as_role, session_factory):
    as_role("admin")  # logging in writes a row
    with session_factory() as db:
        row = db.scalars(select(AuditLog)).first()
        row.detail = "tampered"
        with pytest.raises(AuditLogImmutable):
            db.commit()
    with session_factory() as db:
        row = db.scalars(select(AuditLog)).first()
        db.delete(row)
        with pytest.raises(AuditLogImmutable):
            db.commit()


def test_there_is_no_endpoint_to_edit_or_delete_the_log(client, as_role):
    as_role("analyst")
    admin = as_role("admin")
    assert client.delete("/audit-log", headers=admin).status_code == 405
    assert client.post("/audit-log", json={}, headers=admin).status_code == 405
    assert client.patch("/audit-log/1", json={}, headers=admin).status_code in (404, 405)
    assert client.delete("/audit-log/1", headers=admin).status_code in (404, 405)
