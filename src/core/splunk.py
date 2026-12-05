"""Forward Aegis events to Splunk's HTTP Event Collector (HEC).

Three rules:
1. Never slow a request down: events go into a small queue and a background
   thread sends them.
2. Never break Aegis: a Splunk problem is counted and logged, never raised.
3. Never send secrets: only a fixed list of fields leaves Aegis, and long
   text is clipped.
"""
import json
import logging
import queue
import threading
import time
from datetime import datetime, timezone

import httpx

from src.core.config import settings

logger = logging.getLogger("aegis.splunk")

MAX_QUEUE = 1000  # events waiting to be sent; beyond this we drop instead of blocking
MAX_BATCH = 50    # events sent in one request
MAX_TEXT = 500    # longest text value we forward
SOURCE = "aegis-ai-governance"
SOURCETYPE_AUDIT = "aegis:audit"

_queue = queue.Queue(maxsize=MAX_QUEUE)
_worker = None
_lock = threading.Lock()
stats = {"sent": 0, "failed": 0, "dropped": 0}


def is_enabled() -> bool:
    return bool(settings.splunk_hec_url and settings.splunk_hec_token.get_secret_value())


def _clip(value):
    return value[:MAX_TEXT] if isinstance(value, str) else value


def build_event(sourcetype, fields, when=None):
    stamp = (when or datetime.now(timezone.utc)).timestamp()
    return {
        "time": round(stamp, 3),
        "host": "aegis",
        "source": SOURCE,
        "sourcetype": sourcetype,
        "index": settings.splunk_index,
        "event": {k: _clip(v) for k, v in fields.items() if v is not None},
    }


def audit_event(row):
    """One audit-log row as a Splunk event. Only these fields ever leave Aegis."""
    return build_event(
        SOURCETYPE_AUDIT,
        {
            "audit_id": row.id,
            "action": row.action,
            "outcome": row.outcome,
            "actor_username": row.actor_username,
            "actor_role": row.actor_role,
            "target_type": row.target_type,
            "target_id": row.target_id,
            "detail": row.detail,
            "product": "aegis",
        },
        when=row.occurred_at,
    )


def send_batch(events) -> bool:
    """Send events to Splunk. Returns True on success. Never raises."""
    if not events or not is_enabled():
        return False
    body = "".join(json.dumps(e, separators=(",", ":")) for e in events)
    try:
        response = httpx.post(
            settings.splunk_hec_url,
            content=body,
            headers={"Authorization": f"Splunk {settings.splunk_hec_token.get_secret_value()}"},
            timeout=settings.splunk_timeout_seconds,
            verify=settings.splunk_verify_tls,
        )
        response.raise_for_status()
    except Exception as exc:  # Splunk trouble must never reach the app
        stats["failed"] += len(events)
        # Error type only: the message can contain the URL.
        logger.warning("splunk forward failed: %s", type(exc).__name__)
        return False
    stats["sent"] += len(events)
    return True


def _run():
    while True:
        batch = [_queue.get()]
        while len(batch) < MAX_BATCH:
            try:
                batch.append(_queue.get_nowait())
            except queue.Empty:
                break
        try:
            send_batch(batch)
        finally:
            for _ in batch:
                _queue.task_done()


def _ensure_worker():
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="aegis-splunk", daemon=True)
            _worker.start()


def enqueue(event) -> bool:
    """Queue one event for sending. Returns at once; never blocks."""
    if not is_enabled():
        return False
    try:
        _queue.put_nowait(event)
    except queue.Full:
        stats["dropped"] += 1
        return False
    _ensure_worker()
    return True


def flush(timeout: float = 5.0) -> bool:
    """Wait until everything queued has been sent (used by tests and shutdown)."""
    deadline = time.monotonic() + timeout
    while _queue.unfinished_tasks and time.monotonic() < deadline:
        time.sleep(0.05)
    return _queue.unfinished_tasks == 0


SOURCETYPE_ALERT = "aegis:alert"
_hooks_registered = False


def _val(v):
    return v.value if hasattr(v, "value") else v


def alert_event(row):
    """One security-alert row as a Splunk event."""
    return build_event(
        SOURCETYPE_ALERT,
        {
            "alert_id": row.id,
            "asset_id": row.asset_id,
            "title": row.title,
            "category": _val(row.category),
            "severity": _val(row.severity),
            "status": _val(row.status),
            "source": row.source,
            "reported_by": row.reported_by,
            "updated_by": row.updated_by,
            "closed_by": row.closed_by,
            "product": "aegis",
        },
        when=row.updated_at or row.reported_at,
    )


def register_hooks() -> None:
    """Attach SQLAlchemy session hooks so events only leave Aegis after commit."""
    global _hooks_registered
    if _hooks_registered:
        return
    import atexit
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from src.models import AuditLog, SecurityAlert

    @event.listens_for(Session, "after_flush")
    def _collect(session, flush_context):
        try:
            _collect_unsafe(session, flush_context)
        except Exception as exc:  # Splunk code must never break a request
            logger.warning("splunk collect failed: %s", type(exc).__name__)

    def _collect_unsafe(session, flush_context):
        if not is_enabled():
            return
        pending = session.info.setdefault("_splunk_pending", [])
        for obj in session.new:
            if isinstance(obj, AuditLog):
                pending.append(audit_event(obj))
            elif isinstance(obj, SecurityAlert):
                pending.append(alert_event(obj))
        for obj in session.dirty:
            if isinstance(obj, SecurityAlert) and session.is_modified(obj, include_collections=False):
                pending.append(alert_event(obj))

    @event.listens_for(Session, "after_commit")
    def _dispatch(session):
        try:
            _dispatch_unsafe(session)
        except Exception as exc:  # the commit already happened; never turn it into an error
            logger.warning("splunk dispatch failed: %s", type(exc).__name__)

    def _dispatch_unsafe(session):
        for ev in session.info.pop("_splunk_pending", ()):
            enqueue(ev)

    @event.listens_for(Session, "after_rollback")
    def _discard(session):
        session.info.pop("_splunk_pending", None)

    atexit.register(flush)
    _hooks_registered = True
