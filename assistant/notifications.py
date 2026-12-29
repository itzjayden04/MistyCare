"""Notification centre for the dashboard (owner requirement 8).

Short, metadata-level messages from the assistant, timeline, battery monitor,
safety detections and reminders. Kept in memory (bounded); nothing here
contains conversation text.
"""

import itertools
import threading
from collections import deque
from datetime import datetime, timezone

from monitoring.activity import OUT, activity

LEVELS = ("INFO", "SUCCESS", "WARNING", "CRITICAL")


class NotificationCenter:

    def __init__(self, capacity=300, clock=None):
        self._items = deque(maxlen=capacity)
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.announcer = None  # set by the application: speaks notifications that carry `speak`

    def notify(self, title, level="INFO", category="SYSTEM", detail=None, speak=None, moment=None):
        """Record a notification; when ``speak`` is given, Aisty also says it aloud."""
        level = level if level in LEVELS else "INFO"
        item = {
            "id": next(self._ids),
            "timestamp": self._clock().isoformat(),
            "level": level,
            "category": str(category)[:40],
            "title": str(title)[:160],
            "detail": str(detail)[:300] if detail else None,
            "read": False,
            "spoken": bool(speak),
        }
        with self._lock:
            self._items.append(item)
        activity.record(OUT, "notification", item["title"], item["level"].lower())
        if speak and self.announcer is not None:
            self.announcer.announce(speak, moment=moment, priority=level == "CRITICAL")
        return item

    def list(self, limit=50, unread_only=False):
        with self._lock:
            items = [dict(i) for i in reversed(self._items) if not (unread_only and i["read"])]
        return items[:limit]

    def unread_count(self):
        with self._lock:
            return sum(1 for i in self._items if not i["read"])

    def mark_read(self, notification_id=None):
        """Mark one notification (or all, when no id is given) as read."""
        changed = 0
        with self._lock:
            for item in self._items:
                if (notification_id is None or item["id"] == notification_id) and not item["read"]:
                    item["read"] = True
                    changed += 1
        return {"success": True, "marked_read": changed}

    def clear(self):
        with self._lock:
            self._items.clear()
        return {"success": True}

    def get_status(self):
        return {"module": "NotificationCenter", "unread": self.unread_count(), "total": len(self._items)}
