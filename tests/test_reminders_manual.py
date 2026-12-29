# ==========================================
# AISTYCARE - SMART REMINDER SYSTEM TEST
# Roadmap 5.1 - 5.7
# ==========================================
#
# Offline, against a SCRATCH database only: this test deletes every
# reminder at the start, so it refuses to run on data/mistycare.db.
# Robot output is the simulation; spoken text is captured in memory.

from datetime import datetime, timedelta, timezone

from config import BASE_DIR, Config
from database import DatabaseManager
from database.schema import Reminder
from database.session_manager import transactional_session
from reminders import ReminderNotificationService, ReminderScheduler, ReminderService
from robot.simulation import MistySimulation
from speech import SpeechOutputService


def guard_scratch_database():
    real = (BASE_DIR / "data" / "mistycare.db").resolve()
    if Config.DATABASE_PATH.resolve() == real:
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")


class Harness:
    def __init__(self, **service_kwargs):
        self.robot = MistySimulation()
        assert self.robot.connect()
        self.spoken = []
        self.speech_works = True
        original = self.robot.speak

        def speak(text):
            if not self.speech_works:
                return False
            self.spoken.append(text)
            return original(text)

        self.robot.speak = speak
        self.speech = SpeechOutputService(self.robot)
        self.speech.initialize()
        self.notifications = ReminderNotificationService(self.robot)
        self.service = ReminderService(speech_output=self.speech, notification_service=self.notifications,
                                       retry_delay_seconds=60, **service_kwargs)


def clear_reminders():
    with transactional_session() as session:
        for reminder in session.query(Reminder).all():
            session.delete(reminder)


def run_tests():

    print("\n==========================================")
    print("TEST: SMART REMINDER SYSTEM (5.1 - 5.7)")
    print("==========================================\n")

    guard_scratch_database()
    assert DatabaseManager.initialize()
    clear_reminders()
    base = datetime.now(timezone.utc).replace(microsecond=0)
    due = base - timedelta(minutes=1)

    # ------------------------------------------
    # 5.1 Scheduled reminders
    # ------------------------------------------
    print("[5.1] Scheduled reminders...")
    h = Harness()
    svc = h.service
    one = svc.create_reminder("Call", "Call your daughter.", base + timedelta(hours=1))
    assert one["success"] and one["reminder"]["status"] == "ACTIVE"
    rid = one["reminder"]["id"]
    for bad in (
        dict(title="", message="m", scheduled_at=base),
        dict(title="t", message="m", scheduled_at=datetime(2026, 1, 1)),  # no timezone
        dict(title="t", message="m", scheduled_at=base, recurrence="HOURLY"),
        dict(title="t", message="m", scheduled_at=base, priority=0),
        dict(title="t", message="x" * 4001, scheduled_at=base),
        dict(title="t", message="m", scheduled_at=base, requires_presence="yes"),
    ):
        assert svc.create_reminder(**bad)["success"] is False, bad
    updated = svc.update_reminder(rid, title="Call Mei", priority=2)
    assert updated["reminder"]["title"] == "Call Mei" and updated["reminder"]["priority"] == 2
    assert svc.update_reminder(rid, colour="red")["success"] is False
    assert svc.get_reminder(rid)["reminder"]["title"] == "Call Mei"  # persisted
    assert svc.delete_reminder(rid)["deleted"] is True
    assert svc.get_reminder(rid)["success"] is False
    daily = svc.create_reminder("Walk", "Time for a short walk.", due, recurrence="daily")
    assert daily["reminder"]["recurrence"] == "DAILY"
    assert len(svc.list_reminders()["reminders"]) == 1
    print("Scheduled reminders passed.")

    # ------------------------------------------
    # 5.2 Presence-aware delivery and retries
    # ------------------------------------------
    print("\n[5.2] Presence-aware delivery...")
    clear_reminders()
    h = Harness()
    svc = h.service
    needs = svc.create_reminder("Pills", "Evening tablets.", due, requires_presence=True)["reminder"]["id"]
    result = svc.deliver_due_reminders(now=base, presence_available=False)
    assert result["claimed_count"] == 0 and result["deferred_for_presence"] == 1
    result = svc.deliver_due_reminders(now=base, presence_available=True)
    assert result["claimed_count"] == 1 and result["outcomes"][0]["delivery_status"] == "DISPATCHED"
    assert h.spoken == ["Evening tablets."]

    h.speech_works = False
    flaky = svc.create_reminder("Water", "Drink some water.", due)["reminder"]["id"]
    first = svc.deliver_due_reminders(now=base)
    assert first["outcomes"][0]["delivery_status"] == "RETRY"
    assert svc.deliver_due_reminders(now=base + timedelta(seconds=30))["claimed_count"] == 0  # waits
    second = svc.deliver_due_reminders(now=base + timedelta(seconds=61))
    assert second["outcomes"][0]["delivery_status"] == "RETRY"
    third = svc.deliver_due_reminders(now=base + timedelta(minutes=5))
    assert third["outcomes"][0]["delivery_status"] == "FAILED"
    h.speech_works = True
    events = [e["event_type"] for e in svc.get_reminder_events(flaky)["events"]]
    assert events.count("DELIVERY_RETRY_SCHEDULED") == 2 and "DELIVERY_FAILED" in events
    print("Presence-aware delivery passed.")

    # ------------------------------------------
    # 5.3 Multi-modal escalation
    # ------------------------------------------
    print("\n[5.3] Multi-modal escalation...")
    clear_reminders()
    h = Harness(escalation_repeat_minutes=10, max_escalations=2)
    svc = h.service
    urgent = svc.create_reminder("Doctor", "Leave for the clinic.", due, priority=2)["reminder"]["id"]
    svc.deliver_due_reminders(now=base)
    state = h.robot.get_status()
    assert state["led_color"] == dict(zip(("red", "green", "blue"), ReminderNotificationService.COLORS_BY_PRIORITY[2]))
    assert state["expression"] == "CURIOUS"
    assert svc.deliver_due_reminders(now=base + timedelta(minutes=5))["escalations"] == []
    first = svc.deliver_due_reminders(now=base + timedelta(minutes=11))["escalations"]
    print(first)
    assert first == [{"reminder_id": urgent, "level": 1, "spoken": True, "visual_notification": True}]
    assert h.spoken[-1] == "Reminder again: Leave for the clinic."
    # The escalated notice uses a more urgent colour (priority 2 -> 1).
    assert h.robot.get_status()["led_color"]["red"] == ReminderNotificationService.COLORS_BY_PRIORITY[1][0]
    assert svc.deliver_due_reminders(now=base + timedelta(minutes=15))["escalations"] == []
    assert svc.deliver_due_reminders(now=base + timedelta(minutes=22))["escalations"][0]["level"] == 2
    assert svc.deliver_due_reminders(now=base + timedelta(minutes=60))["escalations"] == []  # max reached
    ack = svc.acknowledge_reminder(urgent, now=base + timedelta(minutes=61))
    assert ack["success"] and h.robot.get_status()["led_color"] == {"red": 0, "green": 0, "blue": 0}
    for bad in ((True, 0, 2), (True, 10, 9), ("yes", 10, 2)):
        assert svc.configure_escalation(*bad)["success"] is False, bad
    assert svc.configure_escalation(False, 10, 2)["success"]
    quiet = svc.create_reminder("Tea", "Tea time.", due)["reminder"]["id"]
    svc.deliver_due_reminders(now=base)
    assert svc.deliver_due_reminders(now=base + timedelta(hours=1))["escalations"] == []  # disabled
    print("Escalation passed.")

    # ------------------------------------------
    # 5.4 Context-aware timing and prioritization
    # ------------------------------------------
    print("\n[5.4] Context-aware timing...")
    clear_reminders()
    h = Harness()
    svc = h.service
    low = svc.create_reminder("Plants", "Water the plants.", due, priority=4)["reminder"]["id"]
    high = svc.create_reminder("Insulin", "Insulin dose now.", due, priority=1)["reminder"]["id"]
    quiet_run = svc.deliver_due_reminders(now=base, quiet_hours_active=True)
    assert quiet_run["claimed_count"] == 0 and quiet_run["deferred_for_quiet_hours"] == 2
    busy_run = svc.deliver_due_reminders(now=base, busy=True)
    assert [o["reminder_id"] for o in busy_run["outcomes"]] == [high]  # urgent still delivered
    assert busy_run["deferred_while_busy"] == 1
    free_run = svc.deliver_due_reminders(now=base)
    assert [o["reminder_id"] for o in free_run["outcomes"]] == [low]
    assert h.spoken == ["Insulin dose now.", "Water the plants."]

    clear_reminders()
    a = svc.create_reminder("A", "Third.", due, priority=5)["reminder"]["id"]
    b = svc.create_reminder("B", "First.", due, priority=1)["reminder"]["id"]
    c = svc.create_reminder("C", "Second.", due, priority=3)["reminder"]["id"]
    order = [o["reminder_id"] for o in svc.deliver_due_reminders(now=base)["outcomes"]]
    assert order == [b, c, a]  # highest priority first

    snoozed = svc.snooze_reminder(b, minutes=15, now=base)
    assert snoozed["success"] and snoozed["reminder"]["delivery_status"] == "PENDING"
    assert svc.deliver_due_reminders(now=base + timedelta(minutes=10))["claimed_count"] == 0
    assert svc.deliver_due_reminders(now=base + timedelta(minutes=16))["claimed_count"] == 1
    print("Context-aware timing passed.")

    # ------------------------------------------
    # 5.5 Reminder + micro-interaction
    # ------------------------------------------
    print("\n[5.5] Micro-interaction...")
    clear_reminders()
    h = Harness()
    svc = h.service
    rid = svc.create_reminder("Stretch", "Time to stretch.", due)["reminder"]["id"]
    assert svc.acknowledge_reminder(rid)["success"] is False  # not dispatched yet
    svc.deliver_due_reminders(now=base)
    result = svc.acknowledge_reminder(rid, speak_follow_up=True, now=base)
    assert result["follow_up"]["success"] and h.spoken[-1] == "Would you like help with anything else?"
    assert result["reminder"]["status"] == "COMPLETED"
    print("Micro-interaction passed.")

    # ------------------------------------------
    # 5.6 Medication adherence tracking
    # ------------------------------------------
    print("\n[5.6] Medication adherence...")
    clear_reminders()
    h = Harness()
    svc = h.service
    general = svc.create_reminder("Walk", "Walk.", due)["reminder"]["id"]
    svc.deliver_due_reminders(now=base)
    assert svc.acknowledge_reminder(general, "TAKEN", now=base)["success"] is False  # medication only

    med = svc.create_reminder("Metformin", "Take metformin with breakfast.", due,
                              recurrence="DAILY", kind="MEDICATION", priority=2)["reminder"]["id"]
    svc.deliver_due_reminders(now=base)
    taken = svc.acknowledge_reminder(med, "TAKEN", now=base + timedelta(minutes=2))
    assert taken["user_reported_acknowledgement"] == "TAKEN"
    next_at = taken["reminder"]["scheduled_at"]
    next_at = next_at if next_at.tzinfo else next_at.replace(tzinfo=timezone.utc)
    assert next_at == due + timedelta(days=1)  # rescheduled for tomorrow

    # Day 2: delivered but never acknowledged -> missed, rolled forward on day 3.
    day2 = due + timedelta(days=1, minutes=1)
    assert svc.deliver_due_reminders(now=day2)["claimed_count"] == 1
    day3 = due + timedelta(days=2, minutes=1)
    rolled = svc.deliver_due_reminders(now=day3)
    print({k: rolled[k] for k in ("missed_rolled_forward", "claimed_count")})
    assert rolled["missed_rolled_forward"] == 1 and rolled["claimed_count"] == 1  # day 3 delivered
    svc.acknowledge_reminder(med, "SKIPPED", now=day3)
    events = [e["event_type"] for e in svc.get_reminder_events(med)["events"]]
    assert "MISSED" in events

    adherence = svc.get_adherence_summary(days=30)
    print(adherence)
    totals = adherence["totals"]
    assert totals["TAKEN"] == 1 and totals["SKIPPED"] == 1 and totals["MISSED"] == 1
    assert adherence["user_reported_taken_rate"] == round(1 / 3, 3)
    assert adherence["reminders"][0]["title"] == "Metformin"
    assert "does not verify" in adherence["note"]
    assert svc.get_adherence_summary(days=0)["success"] is False
    print("Medication adherence passed.")

    # ------------------------------------------
    # 5.7 Reminder management interface (API)
    # ------------------------------------------
    print("\n[5.7] Reminder API...")
    from fastapi.testclient import TestClient
    from backend.api import create_app

    class Runtime:
        running = True
        services = {"reminders": svc}
        proactive_scheduler = None

    token = "r" * 40
    client = TestClient(create_app(runtime=Runtime(), api_token=token))
    headers = {"Authorization": "Bearer " + token}
    created = client.post("/api/v1/reminders", headers=headers, json={
        "title": "API", "message": "Secret message text", "scheduled_at": (base + timedelta(hours=2)).isoformat(),
        "priority": 2,
    })
    assert created.status_code == 200, created.text
    api_id = created.json()["reminder"]["id"]
    assert client.get("/api/v1/reminders", headers=headers).status_code == 200
    assert client.patch(f"/api/v1/reminders/{api_id}", headers=headers, json={"priority": 1}).status_code == 200
    feed = client.get("/api/v1/reminder-events", headers=headers).json()
    assert "Secret message text" not in str(feed)  # event feed carries no reminder text
    assert client.get("/api/v1/reminders/escalation", headers=headers).json()["escalation"]["repeat_minutes"] == 10
    assert client.put("/api/v1/reminders/escalation", headers=headers,
                      json={"enabled": True, "repeat_minutes": 5, "max_escalations": 1}).status_code == 200
    assert client.put("/api/v1/reminders/escalation", headers=headers,
                      json={"enabled": True, "repeat_minutes": 0}).status_code == 422
    assert client.get("/api/v1/reminders/adherence?days=30", headers=headers).json()["totals"]["TAKEN"] == 1
    assert client.post(f"/api/v1/reminders/{api_id}/cancel", headers=headers).json()["status"] == "CANCELLED"
    assert client.get("/api/v1/reminders/999999", headers=headers).status_code == 404

    # Scheduler wiring: busy provider reaches the service.
    seen = {}

    class Spy:
        def deliver_due_reminders(self, **kwargs):
            seen.update(kwargs)
            return {"success": True}

    scheduler = ReminderScheduler(Spy(), interval_seconds=1, quiet_hours_provider=lambda: False,
                                  busy_provider=lambda: True)
    scheduler.start()
    import time
    deadline = time.time() + 3
    while "busy" not in seen and time.time() < deadline:
        time.sleep(0.05)
    scheduler.stop()
    assert seen.get("busy") is True and seen.get("quiet_hours_active") is False
    print("Reminder API passed.")

    clear_reminders()
    print("\nALL SMART REMINDER TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
