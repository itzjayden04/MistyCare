# ==========================================
# AISTYCARE - HOMECARE TEST (OFFLINE)
# Owner request 2026-12-30, points 7 and 8
# ==========================================
#
# Water, check-ins, readings, exercise, games, lists, family messages,
# briefings, routines and the emergency card. Scratch database, simulated
# robot, fake clocks: no AI, microphone or real robot is used.

import random
from datetime import datetime, timedelta, timezone

from assistant.misty_assistant import MistyAssistant
from assistant.timeline import TaskTimeline
from database import DatabaseManager
from homecare import CareCompanion, CareService
from homecare.numbers import digits_in, numbers_in
from memory.retention_service import DataRetentionService
from robot.simulation import MistySimulation
from speech import SpeechOutputService

T0 = datetime(2026, 12, 30, 10, 0).astimezone()


class Reminders:
    def list_reminders(self, limit=100, status=None):
        at = lambda h: T0.replace(hour=h).astimezone(timezone.utc).isoformat()  # noqa: E731
        return {"success": True, "reminders": [{"title": "Blood pressure tablet", "scheduled_at": at(20)},
                                               {"title": "Already past", "scheduled_at": at(8)}]}


def build():
    clock, mono, said, notes = [T0], [1000.0], [], []
    robot = MistySimulation()
    robot.connect()
    speech = SpeechOutputService(robot, clock=lambda: mono[0])
    speech.initialize()
    original = speech.speak
    speech.speak = lambda text: (said.append(text), original(text))[1]
    timeline = TaskTimeline(clock=lambda: clock[0].astimezone(timezone.utc))

    def sleep(seconds):
        mono[0] += seconds

    assistant = MistyAssistant(robot, None, speech, timeline, clock=lambda: clock[0], monotonic=lambda: mono[0],
                               sleep=sleep)
    service = CareService(clock=lambda: clock[0], reminders=Reminders())
    assistant.care = CareCompanion(service, robot=robot, say=assistant._say, add_task=timeline.add,
                                   notify=lambda title, level="INFO": notes.append((level, title)),
                                   monotonic=lambda: mono[0], sleep=sleep, rng=random.Random(4))
    return assistant, service, robot, timeline, said, notes, clock, mono


def run_tests():
    print("TEST: HOMECARE")
    assert DatabaseManager.initialize()

    # ---------------- numbers as the recogniser writes them ----------------
    for text, expected in (("one twenty over eighty", [120, 80]), ("a hundred and thirty five over ninety", [135, 90]),
                           ("thirty six point five", [36.5]), ("seven and a half hours", [7.5]), ("98", [98]),
                           ("six point two", [6.2]), ("i have a dog", []), ("two glasses", [2])):
        assert numbers_in(text) == expected, (text, numbers_in(text))
    assert digits_in("four seven two") == [4, 7, 2] and digits_in("472") == [4, 7, 2]
    print("Numbers passed.")

    assistant, service, robot, timeline, said, notes, clock, mono = build()
    ask = lambda text: (assistant.handle_request(text), said[-1])[1]  # noqa: E731

    # ---------------- records by voice ----------------
    assert "1 of 8" in ask("I just drank a glass of water")
    assert "3 of 8" in ask("I had two glasses of water")
    assert service.water()["glasses"] == 3
    assert "3 of 8" in ask("how much water have I had today")
    ask("my blood pressure is one twenty over eighty")
    ask("my temperature is thirty six point five")
    ask("I slept seven hours")
    ask("I had rice and fish for lunch")
    shown = {e["kind"]: e["shown"] for e in service.today()}
    assert shown["BLOOD_PRESSURE"] == "120/80 mmHg" and shown["TEMPERATURE"] == "36.5 °C" and shown["SLEEP"] == "7 hours"
    assert "lunch" in shown["MEAL"] and "fish" in shown["MEAL"], shown["MEAL"]
    count = len(service.today())
    care = assistant.care
    for text in ("I haven't drunk any water", "should I drink water", "tell me about blood pressure", "how are you"):
        assert care.parse(text) is None, text
    assert "doesn't look right" in ask("my temperature is ninety")  # impossible numbers are not stored
    assert len(service.today()) == count
    assert "999" in ask("my pain is nine") and notes[-1][0] == "WARNING"
    assert not service.log("BLOOD_PRESSURE", 80, 120)["success"] and not service.log("WATER", float("nan"))["success"]
    print("Records passed.")

    # ---------------- lists, family, card, time ----------------
    assert "milk and eggs" in ask("add milk and eggs to my shopping list")
    assert "milk, eggs" in ask("what's on my shopping list")
    assert "ticked milk" in ask("remove milk from my shopping list")
    assert "eggs" in ask("read my shopping list") and "milk" not in said[-1]
    ask("clear my shopping list")
    assert "empty" in ask("what's on my shopping list")
    ask("add call the clinic to my to do list")
    assert service.notes("TODO", open_only=True)[0]["text"] == "call the clinic"
    assert "daughter" in ask("tell my daughter that I am fine")
    assert service.notes("TO_FAMILY")[0]["text"] == "i am fine"
    assert "empty" in ask("who is my emergency contact") and "999" in said[-1]
    service.update_card({"contact_name": "Test Person", "contact_phone": "012-000 0000"})
    assert "Test Person" in ask("read my emergency card")
    assert "10:00 AM" in ask("what time is it") and "30 December 2026" in ask("what's the date")
    print("Lists, family and card passed.")

    def step_until_idle(limit=60):
        for _ in range(limit):
            assistant.step()
            if not timeline.running():
                return
            mono[0] += 5
            clock[0] += timedelta(seconds=5)
        raise AssertionError("still running")

    # ---------------- daily check-in ----------------
    assistant.handle_request("daily check in")
    assistant.step()
    assert "How are you feeling" in said[-1] and care.expecting() and assistant.is_awake()
    assert "hours did you sleep" in ask("feeling pretty bad today")
    assert "pain" in ask("about six and a half")
    assert "didn't get that" in ask("the weather is nice")
    assert "water" in ask("two")
    assert "everything for today" in ask("four")
    assert not care.expecting() and service.water()["glasses"] == 4  # a total, not four more
    assert notes[-1][0] == "WARNING" and "not so good" in notes[-1][1]
    step_until_idle()

    # Leaving in the middle: a clear command wins; "stop" ends it; silence ends it.
    care.run({"what": "CHECK_IN"})
    assistant.handle_request("turn left")
    assert not care.expecting()
    care.run({"what": "CHECK_IN"})
    ask("stop")
    assert not care.expecting()
    care.run({"what": "CHECK_IN"})
    mono[0] += 100
    assert not care.expecting()
    step_until_idle()
    print("Check-in passed.")

    # ---------------- games ----------------
    for phrase, name in (("let's play a number game", "Number game"), ("memory game", "Memory game"),
                         ("play the opposites game", "Opposites game")):
        assistant.handle_request(phrase)
        assistant.step()
        for turn in range(5):
            expected = care._session["expected"]
            answer = str(expected) if isinstance(expected, int) else \
                " ".join(map(str, expected)) if isinstance(expected[0], int) else expected[0]
            ask(answer if turn else "banana")
        assert "4 out of 5" in said[-1], said[-1]
        assert service.entries("GAME")[0]["text"] == name and service.entries("GAME")[0]["value"] == 80
        step_until_idle()
    print("Games passed.")

    # ---------------- exercise with movement ----------------
    arms = []
    move_arms = robot.move_arms
    robot.move_arms = lambda left, right: (arms.append((left, right)), move_arms(left, right))[1]
    text, moment, job = care.run({"what": "EXERCISE", "routine": "STRETCH"})
    job()
    assert (-25, -25) in arms and said[-1].startswith("Well done")
    assert service.entries("EXERCISE")[0]["text"] == "Gentle stretch"
    before = len(service.entries("EXERCISE"))
    _, _, job = care.run({"what": "EXERCISE", "routine": "BREATHING"})
    care.pause()
    job()  # stopped before the first step: nothing said, nothing recorded
    assert len(service.entries("EXERCISE")) == before and care.exercising is None
    assert care.parse("let's stretch")["task"]["payload"]["routine"] == "STRETCH"
    assert care.parse("breathe with me")["task"]["payload"]["routine"] == "BREATHING"
    # "Stop" (voice or the red dashboard button) ends a running exercise and its task.
    assistant.handle_request("let's stretch")
    timeline.tick()
    running, _ = assistant.stop_current()
    assert running and not timeline.running() and care._stop_job.is_set()
    print("Exercise passed.")

    # ---------------- briefings and messages ----------------
    text = care.run({"what": "BRIEFING", "part": "morning"})[0]
    assert "Blood pressure tablet" in text and "Already past" not in text and "Wednesday, 30 December" in text
    assert "4 of 8" in care.run({"what": "BRIEFING", "part": "evening"})[0]
    service.add_note("FROM_FAMILY", "See you on Sunday", sender="Mei")
    assert "1 new message" in service.briefing("morning")
    assert "Message from Mei: See you on Sunday" in care.run({"what": "MESSAGES"})[0]
    assert "no new messages" in care.run({"what": "MESSAGES"})[0]
    print("Briefings and messages passed.")

    # ---------------- routines: off by default, then on time, once, never in quiet hours ----------------
    def tick(minutes=1):
        mono[0] += 60
        clock[0] += timedelta(minutes=minutes)
        return care.tick()

    assert tick() == []
    assert not service.update_settings({"water": {"goal": 99}})["success"]
    assert not service.update_settings({"checkin": {"at": "25:00"}})["success"]
    assert not service.update_settings({"water": {"start": "22:00"}})["success"]
    assert service.update_settings({"water": {"remind": True, "every_minutes": 60}, "checkin": {"remind": True, "at": "13:00"}})["success"]
    clock[0] = T0.replace(hour=13, minute=1)
    care._quiet = lambda: True
    assert tick() == []
    care._quiet = lambda: False
    due = tick()
    assert set(due) == {"checkin", "water"}, (due, service.fired(), service.water(), clock[0])
    assert tick() == [] and "water" in tick(61)  # once a day; water again an hour later
    service.log("WATER", 4)
    assert tick(120) == []  # goal reached
    service.add_note("FROM_FAMILY", "Hello", sender="Mei")
    assert tick() == ["messages"] and tick() == []
    assert any("new message from Mei" in str(t.payload) for t in timeline._tasks.values())
    print("Routines passed.")

    # ---------------- summary and retention ----------------
    today = service.summary(7)[-1]
    assert today["water"] == 8 and today["mood"] == 2 and today["games"] == 3 and len(service.summary(7)) == 7
    service.log("WATER", 1, occurred_at=T0 - timedelta(days=200))
    result = DataRetentionService().apply_standard_policy(dry_run=False, now=T0.astimezone(timezone.utc))
    assert result["deleted"]["care_records"] == 1 and service.water()["glasses"] == 8
    assert service.delete_entry(service.today()[0]["id"])["success"] and not service.delete_entry(99999)["success"]
    print("Summary and retention passed.")

    DatabaseManager.shutdown()
    print("ALL HOMECARE TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
