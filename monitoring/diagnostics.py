"""Privacy-safe in-memory system diagnostics."""

from collections import deque
from datetime import datetime, timezone
import re
from threading import Lock


class DiagnosticEventStore:
    """Keep bounded module/error metadata and exclude free-form messages."""

    ALLOWED_KINDS = {"MODULE_STATUS", "MODULE_ERROR"}
    ALLOWED_STATUSES = {"HEALTHY", "WARNING", "ERROR", "UNHEALTHY", "UNKNOWN"}

    def __init__(self, capacity=500):
        if not isinstance(capacity, int) or isinstance(capacity, bool) or capacity < 1:
            raise ValueError("capacity must be a positive integer.")
        self._events = deque(maxlen=capacity)
        self._lock = Lock()
        self._next_id = 1
        self._persistence_sink = None
        self._pending_events = deque(maxlen=capacity)
        self._persistence_lock = Lock()

    def configure_persistence(self, sink):
        """Attach a best-effort metadata sink after the database is ready."""
        self._persistence_sink = sink if callable(sink) else None
        if self._persistence_sink is not None:
            with self._lock:
                self._pending_events.extend(dict(event) for event in self._events)
            self._persist_pending()

    @staticmethod
    def _safe_module(module):
        if not isinstance(module, str):
            return "UNKNOWN"
        normalized = re.sub(r"[^A-Za-z0-9_.-]", "_", module.strip())[:80]
        return normalized or "UNKNOWN"

    def record_status(self, module, status):
        normalized = status.upper() if isinstance(status, str) else "UNKNOWN"
        if normalized not in self.ALLOWED_STATUSES:
            normalized = "UNKNOWN"
        return self._record("MODULE_STATUS", module, normalized, None)

    def record_error(self, module, error):
        error_type = type(error).__name__ if isinstance(error, BaseException) else "Exception"
        error_type = re.sub(r"[^A-Za-z0-9_.]", "", error_type)[:80] or "Exception"
        return self._record("MODULE_ERROR", module, "ERROR", error_type)

    def _record(self, kind, module, status, error_type):
        if kind not in self.ALLOWED_KINDS:
            raise ValueError("Unsupported diagnostic event type.")
        with self._lock:
            event = {
                "id": self._next_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "kind": kind,
                "module": self._safe_module(module),
                "status": status,
                "error_type": error_type,
            }
            self._next_id += 1
            self._events.append(event)
        snapshot = dict(event)
        if self._persistence_sink is not None:
            with self._lock:
                self._pending_events.append(snapshot)
            self._persist_pending()
        return snapshot

    def _persist_pending(self):
        """Retry recent records without allowing persistence errors to recurse."""
        sink = self._persistence_sink
        if sink is None or not self._persistence_lock.acquire(blocking=False):
            return
        try:
            with self._lock:
                pending = [dict(event) for event in self._pending_events]
            persisted_ids = set()
            for event in pending:
                try:
                    if sink(event) is True:
                        persisted_ids.add(event["id"])
                except Exception:
                    continue
            if persisted_ids:
                with self._lock:
                    self._pending_events = deque(
                        (event for event in self._pending_events if event["id"] not in persisted_ids),
                        maxlen=self._events.maxlen,
                    )
        finally:
            self._persistence_lock.release()

    def list_recent(self, limit=100, module=None, kind=None):
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer from 1 to 500.")
        safe_module = self._safe_module(module) if module else None
        if kind is not None and kind not in self.ALLOWED_KINDS:
            raise ValueError("Unsupported diagnostic event type.")
        with self._lock:
            events = list(self._events)
        events.reverse()
        if safe_module:
            events = [event for event in events if event["module"] == safe_module]
        if kind:
            events = [event for event in events if event["kind"] == kind]
        return events[:limit]

    def get_status(self):
        with self._lock:
            count = len(self._events)
        return {
            "module": "DiagnosticEventStore",
            "available": True,
            "retained_event_count": count,
            "capacity": self._events.maxlen,
            "persistent": self._persistence_sink is not None,
            "persistence_configured": self._persistence_sink is not None,
            "free_form_messages_stored": False,
        }


diagnostic_events = DiagnosticEventStore()
