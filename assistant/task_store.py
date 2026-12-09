"""SQLite persistence for the task timeline."""

import json
from datetime import datetime, timedelta, timezone

from assistant.timeline import FINISHED, Task
from database.schema import AssistantTaskRecord
from database.session_manager import transactional_session


class TaskStore:
    """Save every task change; on start-up load unfinished tasks and the last day of history."""

    def save(self, task):
        data = task.as_dict()
        with transactional_session() as session:
            row = session.query(AssistantTaskRecord).filter_by(task_id=task.id).one_or_none()
            if row is None:
                row = AssistantTaskRecord(task_id=task.id, status=task.status, task_json="")
                session.add(row)
            row.status = task.status
            row.task_json = json.dumps(data, default=str)

    def load(self):
        cutoff = datetime.now(timezone.utc) - timedelta(days=1)
        tasks = []
        with transactional_session() as session:
            for row in session.query(AssistantTaskRecord).all():
                data = json.loads(row.task_json)
                task = Task(
                    id=data["id"], title=data["title"], kind=data["kind"], tier=data["tier"],
                    start_at=datetime.fromisoformat(data["start_at"]),
                    duration_minutes=data["duration_minutes"], status=data["status"],
                    interruptible=data["interruptible"], resume_after_interrupt=data["resume_after_interrupt"],
                    payload=data.get("payload") or {},
                    started_at=datetime.fromisoformat(data["started_at"]) if data.get("started_at") else None,
                    paused_reason=data.get("paused_reason"),
                    history=[tuple(h) for h in data.get("history", [])],
                    parts=list(data.get("parts") or []),  # older rows: worked out from the task
                )
                if task.status in FINISHED and task.end_at < cutoff:
                    continue
                tasks.append(task)
        return tasks
