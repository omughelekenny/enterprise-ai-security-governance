from datetime import datetime

import pytest

from src.database.types import UTCDateTime

PAYLOAD = {
    "name": "Time Test Assistant",
    "business_purpose": "Used to check that timestamps are labelled as UTC.",
    "department": "IT",
    "owner_name": "Test Owner",
    "owner_email": "test.owner@meridiantrust.example",
    "model_name": "llama3.2:3b",
    "model_provider": "Meta (via Ollama)",
    "deployment_environment": "on-premises",
}


def is_utc_label(text: str) -> bool:
    return text.endswith("Z") or text.endswith("+00:00")


def test_created_at_is_labelled_utc(client, as_role):
    body = client.post("/assets", json=PAYLOAD, headers=as_role("analyst")).json()
    assert is_utc_label(body["created_at"])
    assert is_utc_label(body["updated_at"])


def test_approved_at_is_labelled_utc(client, as_role):
    asset = client.post("/assets", json=PAYLOAD, headers=as_role("analyst")).json()
    decision = {"decision": "approved", "notes": "Checked the timestamp label."}
    body = client.post(
        f"/assets/{asset['id']}/approval", json=decision, headers=as_role("approver")
    ).json()
    assert is_utc_label(body["approved_at"])


def test_timestamp_without_timezone_is_refused():
    with pytest.raises(ValueError):
        UTCDateTime().process_bind_param(datetime(2026, 11, 28, 8, 0), None)
