import pytest

ASSET = {
    "name": "Governance Test Assistant",
    "business_purpose": "Used to check the governance rules in tests.",
    "department": "IT",
    "owner_name": "Test Owner",
    "owner_email": "test.owner@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
    "risk_level": "medium",
}
POLICY = {
    "title": "Test Policy for Governance",
    "category": "acceptable_use",
    "body": "A test policy body that is long enough to pass validation.",
    "owner_role": "Head of Testing",
    "applies_to_all": True,
}
NOTES = {"notes": "Reviewed and decided for the test."}
ACCOUNTABLE = {
    "responsibility_type": "accountable",
    "assignee_name": "Tunde Bakare",
    "assignee_title": "Head of Credit Risk",
}


def make_asset(client, as_role, name="Governance Test Assistant"):
    response = client.post(
        "/assets", json=dict(ASSET, name=name), headers=as_role("analyst")
    )
    assert response.status_code == 201, response.text
    return response.json()


def make_policy(client, as_role, **overrides):
    response = client.post(
        "/policies", json=dict(POLICY, **overrides), headers=as_role("analyst")
    )
    assert response.status_code == 201, response.text
    return response.json()


def activate(client, as_role, policy_id):
    return client.post(
        f"/policies/{policy_id}/activate", json=NOTES, headers=as_role("approver")
    )


def assign(client, as_role, **fields):
    return client.post(
        "/responsibilities", json=dict(ACCOUNTABLE, **fields), headers=as_role("analyst")
    )


def gaps(client, as_role):
    response = client.get("/governance/gaps", headers=as_role("viewer"))
    assert response.status_code == 200, response.text
    return response.json()


def names(items):
    return [item["name"] for item in items]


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
    ("get", "/policies"),
    ("post", "/policies"),
    ("get", "/policies/1"),
    ("patch", "/policies/1"),
    ("post", "/policies/1/activate"),
    ("post", "/policies/1/retire"),
    ("put", "/policies/1/assets"),
    ("get", "/responsibilities"),
    ("post", "/responsibilities"),
    ("delete", "/responsibilities/1"),
    ("get", "/governance/gaps"),
]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_every_governance_endpoint_needs_a_login(client, method, path):
    body = None if method in ("get", "delete") else {}
    assert client.request(method.upper(), path, json=body).status_code == 401


def test_viewer_can_read_governance(client, as_role):
    viewer = as_role("viewer")
    assert client.get("/policies", headers=viewer).status_code == 200
    assert client.get("/responsibilities", headers=viewer).status_code == 200
    assert client.get("/governance/gaps", headers=viewer).status_code == 200


def test_viewer_cannot_change_governance(client, as_role):
    viewer = as_role("viewer")
    assert client.post("/policies", json=POLICY, headers=viewer).status_code == 403
    assert client.post(
        "/responsibilities", json=dict(ACCOUNTABLE, asset_id=1), headers=viewer
    ).status_code == 403


def test_analyst_can_draft_but_not_decide(client, as_role):
    policy = make_policy(client, as_role)
    analyst = as_role("analyst")
    assert client.post(
        f"/policies/{policy['id']}/activate", json=NOTES, headers=analyst
    ).status_code == 403
    assert client.post(
        f"/policies/{policy['id']}/retire", json=NOTES, headers=analyst
    ).status_code == 403


def test_approver_can_decide_but_not_write(client, as_role):
    policy = make_policy(client, as_role)
    approver = as_role("approver")
    assert client.post("/policies", json=dict(POLICY, title="Another Policy"), headers=approver).status_code == 403
    assert client.patch(f"/policies/{policy['id']}", json={"owner_role": "Someone Else"}, headers=approver).status_code == 403
    assert client.put(f"/policies/{policy['id']}/assets", json={"asset_ids": []}, headers=approver).status_code == 403
    assert client.post("/responsibilities", json=dict(ACCOUNTABLE, policy_id=policy["id"]), headers=approver).status_code == 403
    assert activate(client, as_role, policy["id"]).status_code == 200


def test_admin_can_read_but_cannot_activate(client, as_role):
    policy = make_policy(client, as_role)
    admin = as_role("admin")
    assert client.get("/policies", headers=admin).status_code == 200
    assert client.post(f"/policies/{policy['id']}/activate", json=NOTES, headers=admin).status_code == 403
    assert client.post(f"/policies/{policy['id']}/retire", json=NOTES, headers=admin).status_code == 403
    assert client.post("/policies", json=dict(POLICY, title="Admin Policy"), headers=admin).status_code == 403
    after = client.get(f"/policies/{policy['id']}", headers=admin).json()
    assert after["status"] == "draft"


# ---------------------------------------------------------------------------
# Policy lifecycle
# ---------------------------------------------------------------------------
def test_new_policy_starts_as_draft(client, as_role):
    policy = make_policy(client, as_role)
    assert policy["status"] == "draft"
    assert policy["version"] == 1
    assert policy["created_by"] == "Test Analyst"
    assert policy["decided_by"] is None
    assert policy["asset_ids"] == []


def test_duplicate_title_is_refused(client, as_role):
    make_policy(client, as_role)
    response = client.post("/policies", json=POLICY, headers=as_role("analyst"))
    assert response.status_code == 409


def test_missing_policy_returns_404(client, as_role):
    assert client.get("/policies/999", headers=as_role("viewer")).status_code == 404
    assert client.post("/policies/999/activate", json=NOTES, headers=as_role("approver")).status_code == 404


def test_activation_needs_written_notes(client, as_role):
    policy = make_policy(client, as_role)
    response = client.post(
        f"/policies/{policy['id']}/activate", json={"notes": "ok"}, headers=as_role("approver")
    )
    assert response.status_code == 422


def test_policy_that_covers_nothing_cannot_be_activated(client, as_role):
    policy = make_policy(client, as_role, applies_to_all=False)
    assert activate(client, as_role, policy["id"]).status_code == 409


def test_activation_records_the_logged_in_human(client, as_role):
    policy = make_policy(client, as_role)
    response = activate(client, as_role, policy["id"])
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "active"
    assert body["version"] == 1
    assert body["decided_by"] == "Test Approver"
    assert body["decided_at"] is not None
    assert body["decision_notes"] == NOTES["notes"]


def test_decider_name_cannot_be_typed_into_the_request(client, as_role):
    policy = make_policy(client, as_role)
    response = client.post(
        f"/policies/{policy['id']}/activate",
        json=dict(NOTES, decided_by="Chinedu Obi (CISO)"),
        headers=as_role("approver"),
    )
    assert response.status_code == 422
    after = client.get(f"/policies/{policy['id']}", headers=as_role("viewer")).json()
    assert after["status"] == "draft"


def test_cannot_activate_twice(client, as_role):
    policy = make_policy(client, as_role)
    assert activate(client, as_role, policy["id"]).status_code == 200
    assert activate(client, as_role, policy["id"]).status_code == 409


def test_retire_an_active_policy(client, as_role):
    policy = make_policy(client, as_role)
    activate(client, as_role, policy["id"])
    response = client.post(
        f"/policies/{policy['id']}/retire", json=NOTES, headers=as_role("approver")
    )
    assert response.status_code == 200
    assert response.json()["status"] == "retired"
    assert response.json()["decided_by"] == "Test Approver"


def test_draft_policy_cannot_be_retired(client, as_role):
    policy = make_policy(client, as_role)
    response = client.post(
        f"/policies/{policy['id']}/retire", json=NOTES, headers=as_role("approver")
    )
    assert response.status_code == 409


def test_retired_policy_cannot_be_edited(client, as_role):
    policy = make_policy(client, as_role)
    activate(client, as_role, policy["id"])
    client.post(f"/policies/{policy['id']}/retire", json=NOTES, headers=as_role("approver"))
    analyst = as_role("analyst")
    assert client.patch(f"/policies/{policy['id']}", json={"owner_role": "Someone Else"}, headers=analyst).status_code == 409
    assert client.put(f"/policies/{policy['id']}/assets", json={"asset_ids": []}, headers=analyst).status_code == 409


def test_policy_filters(client, as_role):
    first = make_policy(client, as_role, title="First Test Policy")
    make_policy(client, as_role, title="Second Test Policy", category="data_protection")
    activate(client, as_role, first["id"])
    viewer = as_role("viewer")
    active = client.get("/policies", params={"status": "active"}, headers=viewer).json()
    by_category = client.get("/policies", params={"category": "data_protection"}, headers=viewer).json()
    assert [p["title"] for p in active] == ["First Test Policy"]
    assert [p["title"] for p in by_category] == ["Second Test Policy"]


# ---------------------------------------------------------------------------
# Reset rules
# ---------------------------------------------------------------------------
def test_editing_the_text_of_an_active_policy_resets_it(client, as_role):
    policy = make_policy(client, as_role)
    activate(client, as_role, policy["id"])
    response = client.patch(
        f"/policies/{policy['id']}",
        json={"body": "A rewritten rule that changes what the policy requires."},
        headers=as_role("analyst"),
    )
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "draft"
    assert body["version"] == 2
    assert body["decided_by"] is None
    assert body["decision_notes"] is None


def test_editing_a_detail_keeps_the_activation(client, as_role):
    policy = make_policy(client, as_role)
    activate(client, as_role, policy["id"])
    response = client.patch(
        f"/policies/{policy['id']}",
        json={"owner_role": "Head of Something Else"},
        headers=as_role("analyst"),
    )
    body = response.json()
    assert body["status"] == "active"
    assert body["version"] == 1
    assert body["decided_by"] == "Test Approver"


def test_changing_covered_systems_resets_an_active_policy(client, as_role):
    asset = make_asset(client, as_role)
    policy = make_policy(client, as_role, applies_to_all=False)
    linked = client.put(
        f"/policies/{policy['id']}/assets",
        json={"asset_ids": [asset["id"]]},
        headers=as_role("analyst"),
    )
    assert linked.status_code == 200
    assert linked.json()["asset_ids"] == [asset["id"]]
    assert activate(client, as_role, policy["id"]).status_code == 200
    changed = client.put(
        f"/policies/{policy['id']}/assets", json={"asset_ids": []}, headers=as_role("analyst")
    )
    body = changed.json()
    assert body["status"] == "draft"
    assert body["version"] == 2
    assert body["asset_ids"] == []


def test_same_covered_systems_keep_the_activation(client, as_role):
    asset = make_asset(client, as_role)
    policy = make_policy(client, as_role, applies_to_all=False)
    ids = {"asset_ids": [asset["id"]]}
    client.put(f"/policies/{policy['id']}/assets", json=ids, headers=as_role("analyst"))
    activate(client, as_role, policy["id"])
    again = client.put(f"/policies/{policy['id']}/assets", json=ids, headers=as_role("analyst"))
    assert again.json()["status"] == "active"
    assert again.json()["version"] == 1


def test_linking_a_missing_asset_is_refused(client, as_role):
    policy = make_policy(client, as_role)
    response = client.put(
        f"/policies/{policy['id']}/assets", json={"asset_ids": [999]}, headers=as_role("analyst")
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Responsibilities
# ---------------------------------------------------------------------------
def test_assign_responsibility_to_an_asset(client, as_role):
    asset = make_asset(client, as_role)
    response = assign(client, as_role, asset_id=asset["id"])
    body = response.json()
    assert response.status_code == 201
    assert body["responsibility_type"] == "accountable"
    assert body["assignee_name"] == "Tunde Bakare"
    assert body["assigned_by"] == "Test Analyst"
    assert body["asset_id"] == asset["id"]
    assert body["policy_id"] is None


def test_assign_responsibility_to_a_policy(client, as_role):
    policy = make_policy(client, as_role)
    response = assign(client, as_role, policy_id=policy["id"])
    assert response.status_code == 201
    assert response.json()["policy_id"] == policy["id"]
    assert response.json()["asset_id"] is None


def test_must_name_exactly_one_target(client, as_role):
    asset = make_asset(client, as_role)
    policy = make_policy(client, as_role)
    both = assign(client, as_role, asset_id=asset["id"], policy_id=policy["id"])
    neither = assign(client, as_role)
    assert both.status_code == 422
    assert neither.status_code == 422


def test_target_must_exist(client, as_role):
    assert assign(client, as_role, asset_id=999).status_code == 404
    assert assign(client, as_role, policy_id=999).status_code == 404


def test_only_one_accountable_person_per_target(client, as_role):
    asset = make_asset(client, as_role)
    policy = make_policy(client, as_role)
    assert assign(client, as_role, asset_id=asset["id"]).status_code == 201
    second = assign(client, as_role, asset_id=asset["id"], assignee_name="Another Person")
    assert second.status_code == 409
    helper = assign(
        client, as_role, asset_id=asset["id"],
        responsibility_type="responsible", assignee_name="Bisi Alabi",
    )
    assert helper.status_code == 201
    assert assign(client, as_role, policy_id=policy["id"]).status_code == 201


def test_remove_responsibility(client, as_role):
    asset = make_asset(client, as_role)
    created = assign(client, as_role, asset_id=asset["id"]).json()
    path = f"/responsibilities/{created['id']}"
    assert client.delete(path, headers=as_role("viewer")).status_code == 403
    assert client.delete(path, headers=as_role("analyst")).status_code == 200
    assert client.get("/responsibilities", headers=as_role("viewer")).json() == []
    assert client.delete(path, headers=as_role("analyst")).status_code == 404
    assert assign(client, as_role, asset_id=asset["id"], assignee_name="New Owner").status_code == 201


def test_list_responsibilities_filters_by_target(client, as_role):
    first = make_asset(client, as_role, "Asset One")
    second = make_asset(client, as_role, "Asset Two")
    assign(client, as_role, asset_id=first["id"])
    assign(client, as_role, asset_id=second["id"], assignee_name="Ngozi Eze")
    rows = client.get(
        "/responsibilities", params={"asset_id": second["id"]}, headers=as_role("viewer")
    ).json()
    assert [r["assignee_name"] for r in rows] == ["Ngozi Eze"]


# ---------------------------------------------------------------------------
# Gaps report
# ---------------------------------------------------------------------------
def test_gaps_start_with_everything_missing(client, as_role):
    make_asset(client, as_role, "Asset A")
    make_asset(client, as_role, "Asset B")
    report = gaps(client, as_role)
    assert names(report["assets_without_accountable"]) == ["Asset A", "Asset B"]
    assert names(report["assets_without_active_policy"]) == ["Asset A", "Asset B"]
    assert report["active_policies"] == 0


def test_an_accountable_person_closes_that_gap(client, as_role):
    first = make_asset(client, as_role, "Asset A")
    second = make_asset(client, as_role, "Asset B")
    assign(client, as_role, asset_id=first["id"])
    assign(
        client, as_role, asset_id=second["id"],
        responsibility_type="responsible", assignee_name="Bisi Alabi",
    )
    # A responsible person does not count: only the accountable one closes the gap.
    assert names(gaps(client, as_role)["assets_without_accountable"]) == ["Asset B"]


def test_an_active_all_systems_policy_covers_everything(client, as_role):
    make_asset(client, as_role, "Asset A")
    policy = make_policy(client, as_role)
    assert names(gaps(client, as_role)["assets_without_active_policy"]) == ["Asset A"]  # still a draft
    activate(client, as_role, policy["id"])
    report = gaps(client, as_role)
    assert report["assets_without_active_policy"] == []
    assert report["active_policies"] == 1


def test_a_named_policy_covers_only_its_systems(client, as_role):
    first = make_asset(client, as_role, "Asset A")
    make_asset(client, as_role, "Asset B")
    policy = make_policy(client, as_role, applies_to_all=False)
    client.put(
        f"/policies/{policy['id']}/assets",
        json={"asset_ids": [first["id"]]},
        headers=as_role("analyst"),
    )
    activate(client, as_role, policy["id"])
    assert names(gaps(client, as_role)["assets_without_active_policy"]) == ["Asset B"]


def test_overdue_review_is_reported_only_for_active_policies(client, as_role):
    policy = make_policy(client, as_role, review_due="2020-01-01")
    assert gaps(client, as_role)["policies_overdue_review"] == []
    activate(client, as_role, policy["id"])
    overdue = gaps(client, as_role)["policies_overdue_review"]
    assert [p["title"] for p in overdue] == [POLICY["title"]]


# ---------------------------------------------------------------------------
# Audit trail
# ---------------------------------------------------------------------------
def test_governance_actions_are_audited(client, as_role):
    policy = make_policy(client, as_role)
    client.patch(
        f"/policies/{policy['id']}",
        json={"owner_role": "Head of Something Else"},
        headers=as_role("analyst"),
    )
    assert activate(client, as_role, policy["id"]).status_code == 200
    client.post(f"/policies/{policy['id']}/retire", json=NOTES, headers=as_role("approver"))
    created = assign(client, as_role, policy_id=policy["id"]).json()
    client.delete(f"/responsibilities/{created['id']}", headers=as_role("analyst"))

    rows = audit_rows(client, as_role)
    assert find(rows, "policy_created", actor_username="test.analyst", target_id=policy["id"])
    updated = find(rows, "policy_updated", actor_username="test.analyst")
    assert updated and "owner_role" in updated[0]["detail"]
    activated = find(rows, "policy_activated", actor_username="test.approver", actor_role="approver")
    assert activated and "version 1" in activated[0]["detail"]
    assert find(rows, "policy_retired", actor_username="test.approver")
    assigned = find(rows, "responsibility_assigned", actor_username="test.analyst")
    assert assigned and "Tunde Bakare" in assigned[0]["detail"]
    removed = find(rows, "responsibility_removed", actor_username="test.analyst")
    assert removed and "Tunde Bakare" in removed[0]["detail"]


def test_resets_and_refusals_are_audited(client, as_role):
    policy = make_policy(client, as_role)
    client.post(
        f"/policies/{policy['id']}/activate", json=NOTES, headers=as_role("analyst")
    )  # refused: analysts cannot activate
    activate(client, as_role, policy["id"])
    client.patch(
        f"/policies/{policy['id']}",
        json={"body": "A rewritten rule that changes what the policy requires."},
        headers=as_role("analyst"),
    )
    rows = audit_rows(client, as_role)
    denied = find(rows, "access_denied", actor_username="test.analyst", outcome="denied")
    assert denied and f"/policies/{policy['id']}/activate" in denied[0]["detail"]
    updates = find(rows, "policy_updated", actor_username="test.analyst")
    assert any("approval reset: True" in r["detail"] for r in updates)


def test_refused_policy_decisions_are_audited(client, as_role):
    covers_nothing = make_policy(client, as_role, applies_to_all=False)
    assert activate(client, as_role, covers_nothing["id"]).status_code == 409
    draft = make_policy(client, as_role, title="A Draft Nobody Can Retire")
    retire = client.post(
        f"/policies/{draft['id']}/retire", json=NOTES, headers=as_role("approver")
    )
    assert retire.status_code == 409

    rows = audit_rows(client, as_role)
    refused = find(
        rows, "approval_refused", actor_username="test.approver",
        outcome="denied", target_type="policy",
    )
    details = " ".join(r["detail"] for r in refused)
    assert len(refused) == 2
    assert "activate refused" in details and "retire refused" in details
    # A refusal changes nothing.
    after = client.get(f"/policies/{covers_nothing['id']}", headers=as_role("viewer")).json()
    assert after["status"] == "draft"
