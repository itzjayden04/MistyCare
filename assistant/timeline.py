# ==========================================
# AISTYCARE - TASK TIMELINE
# Owner requirements 2026-12-07, items 4 and 5
# ==========================================

"""A flexible, editable timeline of Aisty's tasks.

- Every task is a *block*: a start time and a duration. Blocks may overlap.
- Every task has an importance *tier*: 1 safety, 2 health, 3 user requests,
  4 background. A lower number is more important.
- Every task holds the body parts it needs (wheels, head, arms, voice; see
  assistant/actuators.py). Tasks that need different parts run at the same
  time (owner request 2026-12-09), e.g. following you while telling a joke.
  When several due tasks need the same part, the most important one runs;
  ties go to the earliest start.
- Interruption ("saliency"): a more important task pauses the running tasks
  it shares a part with, which resume afterwards if still useful. An equal or
  less important task waits for its turn. Background work (tier 4) never
  interrupts. A safety alert (tier 1) needs every part, so everything pauses.
- Tasks can be added, moved, resized, re-tiered, cancelled or completed at
  any time; the plan is re-evaluated on every change.

The timeline is held in memory and mirrored to SQLite through an optional
store, so the plan survives a restart.
"""

import itertools
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

from assistant.actuators import parts_for
from assistant.tiers import DEFAULT_TIER_BY_KIND, TIER_NAMES as TIERS  # full event catalogue
ACTIVE = {"PLANNED", "RUNNING", "PAUSED"}
FINISHED = {"DONE", "CANCELLED", "EXPIRED"}


def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("Times must be timezone-aware datetimes.")
    return value.astimezone(timezone.utc)


@dataclass
class Task:
    id: int
    title: str
    kind: str
    tier: int
    start_at: datetime
    duration_minutes: float
    status: str = "PLANNED"
    interruptible: bool = True
    resume_after_interrupt: bool = True
    payload: dict = field(default_factory=dict)
    started_at: datetime = None
    paused_reason: str = None
    history: list = field(default_factory=list)
    parts: list = field(default_factory=list)  # body parts held while running

    def __post_init__(self):
        if not self.parts:
            self.parts = parts_for(self.kind, self.payload, self.tier)

    @property
    def end_at(self):
        return self.start_at + timedelta(minutes=self.duration_minutes)

    def as_dict(self):
        data = asdict(self)
        for key in ("start_at", "started_at"):
            data[key] = data[key].isoformat() if data[key] else None
        data["end_at"] = self.end_at.isoformat()
        data["tier_name"] = TIERS[self.tier]
        return data


class TaskTimeline:

    MAX_TASKS = 500

    def __init__(self, clock=None, store=None, on_change=None):
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._store = store
        self._on_change = on_change
        self._lock = threading.RLock()
        self._tasks = {}
        self._ids = itertools.count(1)
        self.running_ids = set()
        if store is not None:
            for task in store.load():
                self._tasks[task.id] = task
                if task.status == "RUNNING":
                    task.status = "PAUSED"  # a restart interrupted it
                    task.paused_reason = "RESTART"
            if self._tasks:
                self._ids = itertools.count(max(self._tasks) + 1)

    # ------------------------------------------------------------------
    # Editing the plan
    # ------------------------------------------------------------------

    def add(self, title, kind="CUSTOM", start_at=None, duration_minutes=5, tier=None,
            interruptible=True, resume_after_interrupt=True, payload=None):
        title = str(title or "").strip()
        if not 1 <= len(title) <= 200:
            return {"success": False, "error": "title must be 1-200 characters."}
        kind = str(kind).strip().upper()
        if kind not in DEFAULT_TIER_BY_KIND:
            return {"success": False, "error": f"kind must be one of {sorted(DEFAULT_TIER_BY_KIND)}."}
        tier = DEFAULT_TIER_BY_KIND[kind] if tier is None else tier
        error = self._check(tier=tier, duration_minutes=duration_minutes)
        if error:
            return {"success": False, "error": error}
        try:
            start = _utc(start_at) if start_at is not None else self._clock()
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        with self._lock:
            if len([t for t in self._tasks.values() if t.status in ACTIVE]) >= self.MAX_TASKS:
                return {"success": False, "error": "The timeline is full."}
            task = Task(next(self._ids), title, kind, int(tier), start, float(duration_minutes),
                        interruptible=bool(interruptible), resume_after_interrupt=bool(resume_after_interrupt),
                        payload=dict(payload or {}))
            task.history.append(("CREATED", self._clock().isoformat()))
            self._tasks[task.id] = task
            self._changed(task)
            return {"success": True, "task": task.as_dict(), "decision": self._decision_for(task)}

    def update(self, task_id, start_at=None, duration_minutes=None, tier=None, title=None):
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.status in FINISHED:
                return {"success": False, "error": "Task was not found or is finished."}
            error = self._check(tier=tier, duration_minutes=duration_minutes)
            if error:
                return {"success": False, "error": error}
            if start_at is not None:
                try:
                    task.start_at = _utc(start_at)
                except ValueError as exc:
                    return {"success": False, "error": str(exc)}
            if duration_minutes is not None:
                task.duration_minutes = float(duration_minutes)
            if tier is not None:
                task.tier = int(tier)
            if title is not None:
                if not 1 <= len(str(title).strip()) <= 200:
                    return {"success": False, "error": "title must be 1-200 characters."}
                task.title = str(title).strip()
            task.history.append(("UPDATED", self._clock().isoformat()))
            self._changed(task)
            return {"success": True, "task": task.as_dict()}

    def cancel(self, task_id):
        return self._finish(task_id, "CANCELLED")

    def complete(self, task_id):
        return self._finish(task_id, "DONE")

    def _finish(self, task_id, status):
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.status in FINISHED:
                return {"success": False, "error": "Task was not found or is finished."}
            task.status = status
            task.history.append((status, self._clock().isoformat()))
            self.running_ids.discard(task_id)
            self._changed(task)
            return {"success": True, "task": task.as_dict()}

    # ------------------------------------------------------------------
    # Deciding what runs (saliency)
    # ------------------------------------------------------------------

    @staticmethod
    def _rank(task):
        return (task.tier, task.start_at, task.id)

    @property
    def running_id(self):
        """The most important running task (several may run at once)."""
        running = self._running()
        return min(running, key=self._rank).id if running else None

    def _running(self):
        return [self._tasks[i] for i in self.running_ids if i in self._tasks]

    @staticmethod
    def _can_interrupt(task, others):
        return task.tier != 4 and all(task.tier < o.tier and o.interruptible for o in others)

    def _decision_for(self, task):
        """Explain what a new or changed task will do right now."""
        if task.start_at > self._clock():
            return "SCHEDULED"
        running = self._running()
        if not running:
            return "STARTS_NEXT"
        conflicts = [r for r in running if set(r.parts) & set(task.parts)]
        if not conflicts:
            return "RUNS_ALONGSIDE"
        if self._can_interrupt(task, conflicts):
            return "INTERRUPTS_CURRENT"
        return "WAITS_FOR_CURRENT"

    def tick(self):
        """Advance the plan. Returns a list of events (started/paused/resumed/expired)."""
        events = []
        with self._lock:
            now = self._clock()
            for task in self._tasks.values():
                # A block whose window passed without ever starting is expired,
                # except safety and health tasks, which are never silently dropped.
                if task.status == "PLANNED" and task.end_at < now and task.tier > 2:
                    task.status = "EXPIRED"
                    task.history.append(("EXPIRED", now.isoformat()))
                    events.append(("EXPIRED", task))
            due = [t for t in self._tasks.values()
                   if t.status in ("PLANNED", "PAUSED") and t.start_at <= now
                   and (t.status == "PAUSED" or t.end_at >= now or t.tier <= 2)
                   and (t.status != "PAUSED" or t.resume_after_interrupt)]
            # Most important first; each starts if its body parts are free, or if it
            # may interrupt every running task that holds one of them.
            held_back = set()  # parts wanted by a more important due task that is waiting
            for task in sorted(due, key=self._rank):
                parts = set(task.parts)
                conflicts = [r for r in self._running() if set(r.parts) & parts]
                if parts & held_back or (conflicts and not self._can_interrupt(task, conflicts)):
                    held_back |= parts
                    continue
                for running in conflicts:
                    running.status = "PAUSED"
                    running.paused_reason = f"INTERRUPTED_BY_TIER_{task.tier}"
                    running.history.append(("PAUSED", now.isoformat()))
                    self.running_ids.discard(running.id)
                    events.append(("PAUSED", running))
                    self._changed(running, notify=False)
                resumed = task.status == "PAUSED"
                task.status = "RUNNING"
                task.started_at = task.started_at or now
                task.paused_reason = None
                task.history.append(("RESUMED" if resumed else "STARTED", now.isoformat()))
                self.running_ids.add(task.id)
                events.append(("RESUMED" if resumed else "STARTED", task))
                self._changed(task)
        return events

    # ------------------------------------------------------------------
    # Reading the plan
    # ------------------------------------------------------------------

    def get(self, task_id):
        task = self._tasks.get(task_id)
        return task.as_dict() if task else None

    def current(self):
        """The most important running task, or None."""
        task = self._tasks.get(self.running_id)
        return task.as_dict() if task else None

    def running(self):
        """Every running task, most important first."""
        with self._lock:
            return [t.as_dict() for t in sorted(self._running(), key=self._rank)]

    def view(self, hours=24, include_finished=False):
        """Tasks overlapping the next ``hours`` hours, with overlap groups marked."""
        now = self._clock()
        until = now + timedelta(hours=hours)
        with self._lock:
            tasks = sorted(
                (t for t in self._tasks.values()
                 if (include_finished or t.status in ACTIVE) and t.start_at <= until
                 and (t.end_at >= now - timedelta(hours=1) or t.status in ("RUNNING", "PAUSED"))),
                key=lambda t: (t.start_at, t.tier, t.id))
            items = [t.as_dict() for t in tasks]
        for item, task in zip(items, tasks):
            item["overlaps_with"] = [other.id for other in tasks if other is not task
                                     and other.start_at < task.end_at and task.start_at < other.end_at]
        return {"now": now.isoformat(), "running_task_id": self.running_id,
                "running_task_ids": sorted(self.running_ids), "tasks": items}

    # ------------------------------------------------------------------
    def _check(self, tier=None, duration_minutes=None):
        if tier is not None and (not isinstance(tier, int) or isinstance(tier, bool) or tier not in TIERS):
            return "tier must be 1 (safety), 2 (health), 3 (user request) or 4 (background)."
        if duration_minutes is not None and (
                not isinstance(duration_minutes, (int, float)) or isinstance(duration_minutes, bool)
                or not 0.1 <= duration_minutes <= 24 * 60):
            return "duration_minutes must be from 0.1 to 1440."
        return None

    def _changed(self, task, notify=True):
        if self._store is not None:
            self._store.save(task)
        if notify and self._on_change is not None:
            try:
                self._on_change(task.as_dict())
            except Exception:
                pass
