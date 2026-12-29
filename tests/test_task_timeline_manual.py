# ==========================================
# AISTYCARE - TASK TIMELINE TEST
# Owner requirements 2026-12-07 (items 4, 5)
# ==========================================

from datetime import datetime, timedelta, timezone

from assistant.timeline import TaskTimeline

T0 = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)


def run_tests():
    print("TEST: TASK TIMELINE")
    now = [T0]
    tl = TaskTimeline(clock=lambda: now[0])

    # Validation
    assert tl.add("")["success"] is False
    assert tl.add("x", kind="DANCE_PARTY")["success"] is False
    assert tl.add("x", tier=7)["success"] is False
    assert tl.add("x", duration_minutes=0)["success"] is False
    assert tl.add("x", start_at=datetime(2026, 1, 1))["success"] is False  # no timezone

    # Blocks may overlap; the view marks overlaps.
    story = tl.add("Tell a story", kind="ACTIVITY", duration_minutes=10)["task"]
    walk = tl.add("Walk reminder", kind="HEALTH_REMINDER", start_at=T0 + timedelta(minutes=5), duration_minutes=5)["task"]
    later = tl.add("Ambient glow", kind="AMBIENT", start_at=T0 + timedelta(minutes=30), duration_minutes=5)["task"]
    view = tl.view()
    by_id = {t["id"]: t for t in view["tasks"]}
    assert by_id[story["id"]]["overlaps_with"] == [walk["id"]]
    assert by_id[later["id"]]["overlaps_with"] == []
    assert story["tier"] == 3 and walk["tier"] == 2 and later["tier"] == 4

    # Story starts; at 09:05 the more important reminder interrupts it.
    assert [(e, t.id) for e, t in tl.tick()] == [("STARTED", story["id"])]
    assert tl.tick() == []  # nothing new
    now[0] = T0 + timedelta(minutes=5)
    events = [(e, t.id) for e, t in tl.tick()]
    assert events == [("PAUSED", story["id"]), ("STARTED", walk["id"])], events
    assert tl.get(story["id"])["paused_reason"] == "INTERRUPTED_BY_TIER_2"

    # A new request of equal or lower importance waits.
    decision = tl.add("Joke", kind="ACTIVITY")["decision"]
    assert decision == "WAITS_FOR_CURRENT"
    assert tl.tick() == []

    # When the reminder finishes, the paused story resumes before the newer joke.
    tl.complete(walk["id"])
    events = [(e, t.id) for e, t in tl.tick()]
    assert events == [("RESUMED", story["id"])], events

    # Safety interrupts anything; background never interrupts.
    alarm = tl.add("Check smoke alarm", kind="SAFETY", duration_minutes=2)
    assert alarm["decision"] == "INTERRUPTS_CURRENT"
    assert [e for e, _ in tl.tick()] == ["PAUSED", "STARTED"]
    tl.complete(alarm["task"]["id"])
    tl.tick()
    assert tl.current()["id"] == story["id"]
    glow = tl.add("Glow", kind="AMBIENT")
    assert glow["decision"] == "WAITS_FOR_CURRENT" and tl.tick() == []

    # Non-interruptible tasks are never paused.
    tl.complete(story["id"])
    tl.tick()
    tl.complete(tl.current()["id"])
    tl.tick()  # glow or joke runs; finish whatever is running
    while tl.current():
        tl.complete(tl.current()["id"])
        tl.tick()
    call = tl.add("Video call", kind="CONVERSATION", interruptible=False)["task"]
    tl.tick()
    tl.add("Medicine", kind="MEDICATION")
    assert tl.tick() == [] and tl.current()["id"] == call["id"]
    tl.complete(call["id"])
    assert tl.tick()[0][1].title == "Medicine"

    # Editing: move, resize, re-tier, cancel.
    plan = tl.add("Stretch", kind="ROUTINE", start_at=T0 + timedelta(hours=2))["task"]
    moved = tl.update(plan["id"], start_at=T0 + timedelta(hours=3), duration_minutes=15, tier=2, title="Stretch!")
    assert moved["success"] and moved["task"]["tier"] == 2 and moved["task"]["duration_minutes"] == 15
    assert tl.update(plan["id"], tier=9)["success"] is False
    assert tl.cancel(plan["id"])["task"]["status"] == "CANCELLED"
    assert tl.cancel(plan["id"])["success"] is False

    # Missed low-importance blocks expire; health and safety never expire silently.
    now[0] = T0 + timedelta(hours=1)
    stale = tl.add("Old chat", kind="ACTIVITY", start_at=T0 + timedelta(minutes=10), duration_minutes=5)["task"]
    pill = tl.add("Late pill", kind="MEDICATION", start_at=T0 + timedelta(minutes=10), duration_minutes=5)["task"]
    events = [(e, t.id) for e, t in tl.tick()]
    assert ("EXPIRED", stale["id"]) in events
    assert tl.get(pill["id"])["status"] in ("PLANNED", "RUNNING")

    # Persistence: the plan survives a restart; a running task comes back paused.
    from config import BASE_DIR, Config
    if Config.DATABASE_PATH.resolve() != (BASE_DIR / "data" / "mistycare.db").resolve():
        from assistant.task_store import TaskStore
        from database import DatabaseManager
        from database.schema import AssistantTaskRecord
        from database.session_manager import transactional_session
        assert DatabaseManager.initialize()
        with transactional_session() as s:
            s.query(AssistantTaskRecord).delete()
        real_now = [datetime.now(timezone.utc)]
        first = TaskTimeline(clock=lambda: real_now[0], store=TaskStore())
        chat = first.add("Chat", kind="CONVERSATION", duration_minutes=30)["task"]
        later = first.add("Later", kind="ROUTINE", start_at=real_now[0] + timedelta(hours=1))["task"]
        first.tick()
        second = TaskTimeline(clock=lambda: real_now[0], store=TaskStore())
        assert second.get(chat["id"])["status"] == "PAUSED" and second.get(chat["id"])["paused_reason"] == "RESTART"
        assert second.get(later["id"])["status"] == "PLANNED"
        new = second.add("New", kind="CUSTOM")["task"]
        assert new["id"] > later["id"]  # ids keep counting after a restart
        with transactional_session() as s:
            s.query(AssistantTaskRecord).delete()
        print("Persistence passed.")

    # Every event kind belongs to exactly one of the four tiers.
    from assistant.tiers import CATALOGUE, DETECTION_KIND, catalogue
    from surveillance.detection_pipeline import PROFILES
    assert {t for t, _ in CATALOGUE.values()} == {1, 2, 3, 4}
    assert set(PROFILES) <= set(DETECTION_KIND)  # every safety detection maps to a timeline kind
    assert all(kind in CATALOGUE for kind in DETECTION_KIND.values())
    assert [e["tier"] for e in catalogue()] == sorted(e["tier"] for e in catalogue())
    for kind, tier in (("SMOKE_ALARM", 1), ("CHARGING", 1), ("MEDICATION", 2), ("HEALTH_REMINDER", 2),
                       ("REMINDER", 3), ("CONVERSATION", 3), ("CHECK_IN", 4), ("PATROL", 4)):
        assert CATALOGUE[kind][0] == tier, kind
    print("Tier catalogue passed.")

    # Several tasks at once, by body part (owner request 2026-12-09).
    now = [T0]
    tl = TaskTimeline(clock=lambda: now[0])
    follow = tl.add("Follow me", kind="ROUTINE", payload={"type": "PET", "behaviour": "follow"})
    assert follow["task"]["parts"] == ["WHEELS", "HEAD"]
    tl.tick()
    joke = tl.add("Joke", kind="ACTIVITY", payload={"type": "ACTIVITY", "activity": "JOKE"})
    assert joke["decision"] == "RUNS_ALONGSIDE"
    wave = tl.add("Wave", kind="ROUTINE", payload={"type": "MOVE", "action": "wave"})
    events = tl.tick()
    assert [(e, t.title) for e, t in events] == [("STARTED", "Joke"), ("STARTED", "Wave")]
    assert {t["title"] for t in tl.running()} == {"Follow me", "Joke", "Wave"}
    # Same part: waits its turn (two things to say).
    story = tl.add("Story", kind="ACTIVITY", payload={"type": "ACTIVITY", "activity": "STORY"})
    assert story["decision"] == "WAITS_FOR_CURRENT" and tl.tick() == []
    # A more important spoken task pauses only the spoken one; following carries on.
    pill = tl.add("Pill reminder", kind="MEDICATION", payload={"type": "REMINDER", "text": "pill"})
    assert pill["decision"] == "INTERRUPTS_CURRENT"
    events = [(e, t.title) for e, t in tl.tick()]
    assert ("PAUSED", "Joke") in events and ("STARTED", "Pill reminder") in events
    assert {t["title"] for t in tl.running()} == {"Follow me", "Wave", "Pill reminder"}
    # A safety alert needs everything: all of it pauses.
    alarm = tl.add("Smoke alarm", kind="SMOKE_ALARM", payload={"type": "SAFETY_ALERT"})
    assert alarm["task"]["parts"] == ["WHEELS", "HEAD", "ARMS", "VOICE"]
    events = [(e, t.title) for e, t in tl.tick()]
    assert {t for e, t in events if e == "PAUSED"} == {"Follow me", "Wave", "Pill reminder"}
    assert [t["title"] for t in tl.running()] == ["Smoke alarm"] and tl.current()["title"] == "Smoke alarm"
    tl.complete(alarm["task"]["id"])
    events = [(e, t.title) for e, t in tl.tick()]
    assert ("RESUMED", "Pill reminder") in events and ("RESUMED", "Follow me") in events
    assert tl.current()["title"] == "Pill reminder"  # most important running task
    print("Several tasks at once passed.")

    print("ALL TASK TIMELINE TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
