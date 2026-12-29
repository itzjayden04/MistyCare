# ==========================================
# AISTYCARE - BACKEND SECURITY HELPERS
# Roadmap 9.7
# ==========================================

"""Authorization roles, failed-login lockout and metadata-only API audit.

- Two bearer tokens: ADMIN (BACKEND_API_TOKEN, full access) and an optional
  VIEWER (BACKEND_VIEWER_TOKEN) that may only use read-only methods, e.g. for
  a family member who should see status but not change anything.
- Repeated failed authentication from one client is locked out for a while.
- Every authenticated API call is recorded as metadata only: time, role,
  method, route template, status code and duration. No bodies, query values,
  tokens or personal data are recorded.
"""

import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

READ_ONLY_METHODS = {"GET", "HEAD", "OPTIONS"}


class TokenAuthorizer:
    MIN_LENGTH = 32

    def __init__(self, admin_token, viewer_token=None):
        self.admin_token = admin_token if isinstance(admin_token, str) else ""
        viewer = viewer_token if isinstance(viewer_token, str) else ""
        # A viewer token equal to the admin token would be ambiguous; ignore it.
        self.viewer_token = viewer if viewer and viewer != self.admin_token else ""

    @property
    def configured(self):
        return len(self.admin_token) >= self.MIN_LENGTH

    def role_for(self, presented):
        """Return "ADMIN", "VIEWER" or None. Uses constant-time comparison."""
        if not isinstance(presented, str) or not presented:
            return None
        if secrets.compare_digest(presented, self.admin_token):
            return "ADMIN"
        if len(self.viewer_token) >= self.MIN_LENGTH and secrets.compare_digest(presented, self.viewer_token):
            return "VIEWER"
        return None

    @staticmethod
    def allowed(role, method):
        if role == "ADMIN":
            return True
        return role == "VIEWER" and method.upper() in READ_ONLY_METHODS


class FailedAuthLimiter:
    """Lock a client out after too many failed attempts within a window."""

    def __init__(self, max_failures=10, window_seconds=300, lockout_seconds=300, clock=None):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._failures = defaultdict(deque)
        self._locked_until = {}

    def is_locked(self, client):
        with self._lock:
            until = self._locked_until.get(client)
            if until is None:
                return False
            if self._clock() >= until:
                del self._locked_until[client]
                self._failures.pop(client, None)
                return False
            return True

    def record_failure(self, client):
        with self._lock:
            now = self._clock()
            failures = self._failures[client]
            failures.append(now)
            while failures and now - failures[0] > self.window_seconds:
                failures.popleft()
            if len(failures) >= self.max_failures:
                self._locked_until[client] = now + self.lockout_seconds

    def record_success(self, client):
        with self._lock:
            self._failures.pop(client, None)

    def status(self):
        with self._lock:
            return {"locked_clients": len(self._locked_until), "max_failures": self.max_failures,
                    "window_seconds": self.window_seconds, "lockout_seconds": self.lockout_seconds}


class ApiAuditLog:
    """Bounded, metadata-only record of API calls."""

    def __init__(self, capacity=1000):
        self._entries = deque(maxlen=capacity)
        self._lock = threading.Lock()
        self._next_id = 1

    def record(self, role, method, route, status_code, duration_ms):
        with self._lock:
            self._entries.append({
                "id": self._next_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "role": role or "UNAUTHENTICATED",
                "method": method,
                "route": route,
                "status_code": status_code,
                "duration_ms": duration_ms,
            })
            self._next_id += 1

    def recent(self, limit=100):
        with self._lock:
            return list(reversed(self._entries))[:limit]

    def summary(self):
        with self._lock:
            entries = list(self._entries)
        by_status = defaultdict(int)
        for entry in entries:
            by_status[f"{entry['status_code'] // 100}xx"] += 1
        return {"recorded_calls": len(entries), "by_status_class": dict(by_status)}


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
