import json
import logging
import queue
from datetime import datetime, timezone

import httpx
import pytest
from pydantic import SecretStr

from src.core import splunk
from src.core.config import settings
from src.models import AuditLog

HEC_URL = "https://splunk.test:8088/services/collector/event"
FAKE_TOKEN = "00000000-0000-0000-0000-000000000000"  # test-only, not a real token
REAL_ENSURE_WORKER = splunk._ensure_worker


class FakeResponse:
    def __init__(self, error=None):
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error


def patch_post(monkeypatch, calls, raises=None, response_error=None):
    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if raises is not None:
            raise raises
        return FakeResponse(response_error)

    monkeypatch.setattr(splunk.httpx, "post", fake_post)


def make_row(row_id=1, **overrides):
    fields = dict(
        id=row_id, action="login_failed", outcome="failure",
        actor_username="test.analyst", actor_role="analyst",
        target_type="user", target_id=3, detail="wrong password",
        occurred_at=datetime.now(timezone.utc),
    )
    fields.update(overrides)
    return AuditLog(**fields)


@pytest.fixture
def splunk_on(monkeypatch):
    monkeypatch.setattr(settings, "splunk_hec_url", HEC_URL)
    monkeypatch.setattr(settings, "splunk_hec_token", SecretStr(FAKE_TOKEN))
    monkeypatch.setattr(settings, "splunk_index", "aegis_test")
    monkeypatch.setattr(settings, "splunk_verify_tls", False)
    monkeypatch.setattr(splunk, "_queue", queue.Queue(maxsize=splunk.MAX_QUEUE))
    monkeypatch.setattr(splunk, "stats", {"sent": 0, "failed": 0, "dropped": 0})
    monkeypatch.setattr(splunk, "_worker", None)
    monkeypatch.setattr(splunk, "_ensure_worker", lambda: None)


def test_nothing_is_forwarded_during_tests_by_default():
    assert splunk.is_enabled() is False
    assert splunk.enqueue(splunk.audit_event(make_row())) is False


def test_forwarding_needs_both_url_and_token(splunk_on, monkeypatch):
    assert splunk.is_enabled() is True
    monkeypatch.setattr(settings, "splunk_hec_url", "")
    assert splunk.is_enabled() is False
    monkeypatch.setattr(settings, "splunk_hec_url", HEC_URL)
    monkeypatch.setattr(settings, "splunk_hec_token", SecretStr(""))
    assert splunk.is_enabled() is False


def test_audit_event_has_only_the_expected_fields(splunk_on):
    event = splunk.audit_event(make_row())
    assert event["sourcetype"] == "aegis:audit"
    assert event["index"] == "aegis_test"
    assert set(event["event"]) == {
        "audit_id", "action", "outcome", "actor_username", "actor_role",
        "target_type", "target_id", "detail", "product",
    }
    assert FAKE_TOKEN not in json.dumps(event)


def test_long_text_is_clipped(splunk_on):
    event = splunk.audit_event(make_row(detail="x" * 900))
    assert len(event["event"]["detail"]) == splunk.MAX_TEXT


def test_missing_values_are_left_out(splunk_on):
    event = splunk.audit_event(make_row(actor_role=None, target_id=None, detail=None))
    assert "actor_role" not in event["event"]
    assert "target_id" not in event["event"]
    assert "detail" not in event["event"]


def test_send_batch_makes_one_request_with_the_auth_header(splunk_on, monkeypatch):
    calls = []
    patch_post(monkeypatch, calls)
    events = [splunk.audit_event(make_row(1)), splunk.audit_event(make_row(2))]
    assert splunk.send_batch(events) is True
    assert len(calls) == 1
    url, kwargs = calls[0]
    assert url == HEC_URL
    assert kwargs["headers"]["Authorization"] == f"Splunk {FAKE_TOKEN}"
    assert kwargs["verify"] is False
    assert kwargs["timeout"] == settings.splunk_timeout_seconds
    assert kwargs["content"].count('"sourcetype":"aegis:audit"') == 2
    assert splunk.stats["sent"] == 2


def test_connection_failure_is_swallowed_and_never_logs_the_token(splunk_on, monkeypatch, caplog):
    calls = []
    boom = httpx.ConnectError(f"cannot reach {HEC_URL} using {FAKE_TOKEN}")
    patch_post(monkeypatch, calls, raises=boom)
    with caplog.at_level(logging.WARNING, logger="aegis.splunk"):
        assert splunk.send_batch([splunk.audit_event(make_row())]) is False
    assert splunk.stats["failed"] == 1
    assert "ConnectError" in caplog.text
    assert FAKE_TOKEN not in caplog.text
    assert HEC_URL not in caplog.text


def test_rejected_by_splunk_counts_as_a_failure(splunk_on, monkeypatch):
    error = httpx.HTTPStatusError(
        "bad", request=httpx.Request("POST", HEC_URL), response=httpx.Response(403)
    )
    patch_post(monkeypatch, [], response_error=error)
    assert splunk.send_batch([splunk.audit_event(make_row())]) is False
    assert splunk.stats["failed"] == 1


def test_unexpected_errors_never_reach_the_caller(splunk_on, monkeypatch):
    patch_post(monkeypatch, [], raises=RuntimeError("boom"))
    assert splunk.send_batch([splunk.audit_event(make_row())]) is False


def test_nothing_is_sent_when_disabled(splunk_on, monkeypatch):
    calls = []
    patch_post(monkeypatch, calls)
    monkeypatch.setattr(settings, "splunk_hec_url", "")
    assert splunk.send_batch([splunk.audit_event(make_row())]) is False
    assert calls == []


def test_full_queue_drops_instead_of_blocking(splunk_on, monkeypatch):
    monkeypatch.setattr(splunk, "_queue", queue.Queue(maxsize=2))
    event = splunk.audit_event(make_row())
    assert splunk.enqueue(event) is True
    assert splunk.enqueue(event) is True
    assert splunk.enqueue(event) is False
    assert splunk.stats["dropped"] == 1


def test_background_worker_sends_everything_queued(splunk_on, monkeypatch):
    calls = []
    patch_post(monkeypatch, calls)
    monkeypatch.setattr(splunk, "_ensure_worker", REAL_ENSURE_WORKER)
    for number in range(3):
        assert splunk.enqueue(splunk.audit_event(make_row(number + 1))) is True
    assert splunk.flush(5.0) is True
    sent = sum(kwargs["content"].count('"sourcetype"') for _, kwargs in calls)
    assert sent == 3
    assert splunk.stats["sent"] == 3


def test_failed_login_forwards_audit_event_after_commit(client, splunk_on, monkeypatch):
    calls = []
    patch_post(monkeypatch, calls)
    monkeypatch.setattr(splunk, "_ensure_worker", REAL_ENSURE_WORKER)

    res = client.post("/auth/login", json={"username": "nobody", "password": "wrong"})
    assert res.status_code == 401
    assert splunk.flush(5.0) is True
    payload = "".join(kwargs["content"] for _, kwargs in calls)
    assert '"sourcetype":"aegis:audit"' in payload
    assert '"action":"login_failed"' in payload


def test_creating_alert_forwards_audit_and_alert_events(client, as_role, splunk_on, monkeypatch):
    calls = []
    patch_post(monkeypatch, calls)
    monkeypatch.setattr(splunk, "_ensure_worker", REAL_ENSURE_WORKER)

    asset = client.post(
        "/assets",
        json={
            "name": "Splunk Hook Copilot",
            "business_purpose": "Tests alert forwarding to Splunk HEC.",
            "department": "Security",
            "owner_name": "Amina Bello",
            "owner_email": "amina.bello@meridiantrust.example",
            "model_name": "llama3.2:3b",
            "model_provider": "Meta",
            "deployment_environment": "on-premises",
            "risk_level": "high",
        },
        headers=as_role("analyst"),
    ).json()

    res = client.post(
        "/monitoring/alerts",
        json={
            "asset_id": asset["id"],
            "title": "Prompt override burst",
            "category": "prompt_injection",
            "severity": "critical",
            "source": "API Gateway WAF",
            "details": "Blocked repeated prompt injection payloads from staging client.",
        },
        headers=as_role("analyst"),
    )
    assert res.status_code == 201
    assert splunk.flush(5.0) is True
    payload = "".join(kwargs["content"] for _, kwargs in calls)
    assert '"sourcetype":"aegis:alert"' in payload
    assert '"title":"Prompt override burst"' in payload


def test_rolled_back_transaction_never_forwards(splunk_on, monkeypatch):
    from src.database.database import SessionLocal

    calls = []
    patch_post(monkeypatch, calls)
    monkeypatch.setattr(splunk, "_ensure_worker", REAL_ENSURE_WORKER)

    db = SessionLocal()
    try:
        db.add(make_row(row_id=None))
        db.flush()
        db.rollback()
    finally:
        db.close()

    assert splunk.flush(2.0) is True
    assert calls == []


# ---------------------------------------------------------------------------
# The database hooks: when events leave Aegis, and what happens when things break
# ---------------------------------------------------------------------------
from src.core.audit import record_audit  # noqa: E402
from src.models import AuditAction  # noqa: E402


def queued_events():
    items = []
    while True:
        try:
            items.append(splunk._queue.get_nowait())
        except queue.Empty:
            return items


def test_hook_queues_an_event_only_after_the_commit(splunk_on, session_factory):
    with session_factory() as db:
        record_audit(
            db, AuditAction.LOGIN_FAILED, "failure",
            username="ghost.user", detail="unknown username",
        )
        db.flush()
        assert splunk._queue.qsize() == 0  # written to the database, not yet committed
        db.commit()
    events = queued_events()
    assert len(events) == 1
    assert events[0]["sourcetype"] == "aegis:audit"
    assert events[0]["event"]["action"] == "login_failed"
    assert events[0]["event"]["actor_username"] == "ghost.user"


def test_rolled_back_changes_are_never_sent(splunk_on, session_factory):
    with session_factory() as db:
        record_audit(db, AuditAction.LOGIN_FAILED, "failure", username="ghost.user")
        db.flush()
        db.rollback()
        db.commit()
    assert splunk._queue.qsize() == 0


def test_hook_does_nothing_when_splunk_is_off(session_factory):
    before = splunk._queue.qsize()
    with session_factory() as db:
        record_audit(db, AuditAction.LOGIN_FAILED, "failure", username="ghost.user")
        db.commit()
    assert splunk._queue.qsize() == before


def test_a_failed_login_through_the_api_is_forwarded_without_the_password(splunk_on, client):
    typed_password = "Totally-Secret-Typed-Password-1"
    response = client.post(
        "/auth/login", json={"username": "ghost.user", "password": typed_password}
    )
    assert response.status_code == 401
    events = queued_events()
    assert len(events) == 1
    assert events[0]["event"]["action"] == "login_failed"
    assert events[0]["event"]["outcome"] == "failure"
    assert typed_password not in json.dumps(events[0])


def test_a_splunk_outage_does_not_change_api_responses(splunk_on, client, as_role, monkeypatch):
    calls = []
    patch_post(monkeypatch, calls, raises=httpx.ConnectError("splunk is down"))
    monkeypatch.setattr(splunk, "_ensure_worker", REAL_ENSURE_WORKER)
    headers = as_role("analyst")  # a real login, which queues an event
    assert client.get("/auth/me", headers=headers).status_code == 200
    assert splunk.flush(5.0) is True
    assert splunk.stats["failed"] >= 1


def test_a_bug_in_event_building_never_breaks_a_request(splunk_on, client, monkeypatch):
    def boom(row):
        raise RuntimeError("bad event")

    monkeypatch.setattr(splunk, "audit_event", boom)
    response = client.post(
        "/auth/login", json={"username": "nobody.here", "password": "wrong-password-1"}
    )
    assert response.status_code == 401  # the normal answer, not a 500
    assert splunk._queue.qsize() == 0
