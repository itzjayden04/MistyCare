# ==========================================
# AISTYCARE - ALWAYS-ON ASSISTANT TEST (OFFLINE)
# Owner requirements 2026-12-07, items 1-7
# ==========================================
#
# Simulated robot with a fake microphone, fake recognizer, fake companion and
# fake clocks: no robot, model or AI call is used.

import io
import struct
import wave
from datetime import datetime, timedelta, timezone

from assistant import intents
from assistant.misty_assistant import MistyAssistant
from assistant.notifications import NotificationCenter
from assistant.reactions import IDLE_LED, LISTENING_LED, WORKING_LED
from assistant.timeline import TaskTimeline
from robot.simulation import MistySimulation
from speech import SpeechOutputService

LOCAL = timezone(timedelta(hours=8))
T0 = datetime(2026, 12, 7, 10, 0, tzinfo=LOCAL)


def wav():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack("<h", 0) * 1600)
    return buffer.getvalue()


class Robot(MistySimulation):
    def __init__(self):
        super().__init__()
        self.battery = {"charge_percent": 80, "is_charging": False}
        self.led_log = []

    def record_audio(self, seconds):
        return wav()

    def get_battery(self):
        return dict(self.battery)

    def set_led(self, r, g, b):
        self.led_log.append((r, g, b))
        return super().set_led(r, g, b)

    def set_led_pattern(self, rgb, rgb2, pattern, period_ms):
        self.led_log.append(tuple(rgb))
        return super().set_led_pattern(rgb, rgb2, pattern, period_ms)


class Recognizer:
    initialized = True

    def __init__(self):
        self.queue = []

    def transcribe_wav(self, audio):
        text = self.queue.pop(0) if self.queue else ""
        return {"success": True, "transcript": text, "recognition_status": "TRANSCRIBED" if text else "NO_SPEECH_RECOGNIZED"}


class Companion:
    def __init__(self):
        self.chats, self.activities = [], []

    def chat(self, text, conversation_id=None, speak_response=False):
        self.chats.append((text, conversation_id))
        return {"success": True, "conversation_id": 42, "response": "Nice to hear from you!", "speech_text": "Nice to hear from you!"}

    def create_activity(self, activity, topic=None, conversation_id=None, speak_response=False):
        self.activities.append((activity, topic))
        return {"success": True, "response": "Why did the robot cross the road?", "conversation_id": 42}


def build():
    clock = [T0.astimezone(timezone.utc)]
    mono = [0.0]
    robot = Robot()
    robot.connect()
    speech = SpeechOutputService(robot, clock=lambda: mono[0])
    speech.initialize()
    said = []
    original = speech.speak

    def speak(text):
        said.append(text)
        return original(text)

    speech.speak = speak
    timeline = TaskTimeline(clock=lambda: clock[0])
    notes = NotificationCenter()
    recognizer = Recognizer()
    companion = Companion()

    def sleep(seconds):
        mono[0] += seconds

    assistant = MistyAssistant(robot, recognizer, speech, timeline, companion=companion,
                               notifications=notes, clock=lambda: clock[0], monotonic=lambda: mono[0],
                               sleep=sleep)
    return assistant, robot, recognizer, companion, timeline, notes, said, clock, mono


def run_tests():
    print("TEST: ALWAYS-ON MISTY ASSISTANT")

    # ---------------- intents ----------------
    now = T0
    assert intents.parse("tell me a joke about cats")["payload"] == {"type": "ACTIVITY", "activity": "JOKE", "topic": "cats"}
    r = intents.parse("remind me to take my medicine in 10 minutes", now)
    assert r["kind"] == "MEDICATION" and r["start"] == now + timedelta(minutes=10) and r["payload"]["text"] == "take my medicine"
    assert intents.parse("remind me to call mum at 3 pm", now)["start"].hour == 15
    assert intents.parse("remind me to call mum at 3", now)["start"].hour == 15      # 3 in the afternoon
    assert intents.parse("remind me to wake up at 7 am", now)["start"].day == 8      # tomorrow morning
    assert intents.parse("remind me to drink water in two hours", now)["start"] == now + timedelta(hours=2)
    assert intents.parse("remind me to drink water", now)["control"] == "ASK_TIME"
    assert intents.parse("stop")["control"] == "CANCEL_CURRENT"
    assert intents.parse("what are you doing")["control"] == "DESCRIBE_PLAN"
    assert intents.parse("help me I fell")["kind"] == "HELP_REQUEST"
    assert intents.parse("remind me to drink water in 5 minutes", now)["kind"] == "HEALTH_REMINDER"
    assert intents.parse("remind me to call mum in 5 minutes", now)["kind"] == "REMINDER"
    assert intents.parse("I'm feeling dizzy")["kind"] == "WELLBEING_CHECK"
    assert intents.parse("how is the weather")["kind"] == "CONVERSATION"
    assert intents.parse("")["action"] == "NONE"
    print("Intents passed.")

    # ---------------- wake word -> blue -> task -> green -> done ----------------
    assistant, robot, rec, companion, timeline, notes, said, clock, mono = build()

    rec.queue = ["how are you today"]
    result = assistant.handle_wake()
    assert said[0] == "Hi! What can I do for you?"
    assert LISTENING_LED in robot.led_log  # blue: awake and listening (owner request)
    assert assistant.is_awake()
    assert result["task"]["kind"] == "CONVERSATION" and result["decision"] == "STARTS_NEXT"
    assistant.step()
    assert companion.chats == [("how are you today", None)]
    assert said[-1] == "Nice to hear from you!" and assistant.state == "WORKING"
    assert robot.led_color == dict(zip(("red", "green", "blue"), LISTENING_LED))  # stays blue while a task runs (still takes commands)
    assert robot.expression == "HAPPY" and robot.head != {"pitch": 0.0, "roll": 0.0, "yaw": 0.0}  # reaction (item 6)
    mono[0] += 10
    assistant.step()
    assert timeline.current() is None and assistant.state == "IDLE"
    assert robot.led_color == dict(zip(("red", "green", "blue"), LISTENING_LED))  # still awake: blue
    mono[0] += 601  # 10 minutes without commands -> purple, needs "Hello Aisty" again
    assistant.step()
    assert not assistant.is_awake() and robot.led_color == dict(zip(("red", "green", "blue"), IDLE_LED))
    assert said[-1].startswith("Okay, I'll rest now")
    print("Wake word flow passed.")

    # ---------------- still listening while working; plan described ----------------
    rec.queue = ["tell me a story"]
    assistant.handle_wake()
    assistant.step()
    assert companion.activities == [("STORY", None)] and assistant.state == "WORKING"
    rec.queue = ["what are you doing"]
    assistant.handle_wake()
    assert said[-2].startswith("Yes? I'm working on story")
    assert said[-1].startswith("Right now I'm on story.")
    print("Listening while working passed.")

    # ---------------- saliency: health task interrupts, story resumes ----------------
    rec.queue = ["remind me to take my pills in 1 minutes"]
    out = assistant.handle_wake()
    assert out["decision"] == "SCHEDULED" and said[-1].startswith("Okay, I'll remind you at")
    clock[0] += timedelta(minutes=1)
    assistant.step()
    assert said[-1] == "Here's your reminder: take my pills." and assistant.stats["interruptions"] == 1
    assert any("Paused" in n["title"] for n in notes.list())
    mono[0] += 10
    assistant.step()  # reminder done ...
    assistant.step()  # ... story resumes
    assert said[-1].startswith("Now, back to story. Why did the robot")
    mono[0] += 20
    assistant.step()
    print("Interruption and resume passed.")

    # ---------------- equal importance waits; stop cancels ----------------
    rec.queue = ["tell me a joke"]
    assistant.handle_wake()
    assistant.step()
    rec.queue = ["tell me trivia"]
    assistant.handle_wake()
    assert said[-1] == "Sure, I'll do that right after this."
    rec.queue = ["stop"]
    assistant.handle_wake()
    assert said[-1] == "Okay, stopped."
    assistant.step()
    assert companion.activities[-1][0] == "TRIVIA"  # the waiting task runs next
    mono[0] += 20
    assistant.step()
    print("Waiting and cancelling passed.")

    # ---------------- not understood ----------------
    rec.queue = [""]
    assistant.handle_wake()
    assert said[-1].startswith("Sorry, I didn't catch that")
    print("Not understood passed.")

    # ---------------- charging reminder (item 7) ----------------
    robot.battery = {"charge_percent": 15, "is_charging": False}
    mono[0] += 400
    assistant.step()
    assert "Please put me on my charger soon" in said[-1]
    assert notes.list()[0]["level"] == "WARNING"
    mono[0] += 400
    assistant.step()
    count = sum("charger" in s for s in said)
    mono[0] += 400
    assistant.step()  # within 30 minutes: no repeat
    assert sum("charger" in s for s in said) == count
    robot.battery = {"charge_percent": 5, "is_charging": True}
    clock[0] += timedelta(hours=1)
    mono[0] += 400
    assistant.step()
    assert sum("charger" in s for s in said) == count  # charging: no reminder
    print("Charging reminder passed.")

    # ---------------- help request is top priority ----------------
    rec.queue = ["help me I fell"]
    assistant.handle_wake()
    assistant.step()
    assert "call 999" in said[-1] and notes.list()[0]["level"] == "CRITICAL"
    print("Help request passed.")

    # A camera/audio safety detection becomes a tier-1 task that interrupts.
    mono[0] += 30
    assistant.step()  # help request finishes
    rec.queue = ["tell me a story"]
    assistant.handle_wake()
    assistant.step()
    task = assistant.raise_detection("SMOKE_ALARM", "CRITICAL", 7)
    assert task["tier"] == 1 and task["kind"] == "SMOKE_ALARM"
    assistant.step()
    assert "smoke alarm" in said[-1] and "994" in said[-1]
    assert assistant.raise_detection("SMOKE_ALARM", "LOW", 8) is None
    print("Detection alert passed.")

    # Continuous listening: clips are transcribed in the background; the wake
    # phrase in one clip leads straight to the question, and the request is heard.
    assistant2, robot2, rec2, companion2, timeline2, notes2, said2, clock2, mono2 = build()
    rec2.queue = ["", "background chatter", "hello aisty", "tell me a joke"]
    clips = []
    original_record = robot2.record_audio

    def record(seconds):
        clips.append(seconds)
        if len(clips) > 6:
            assistant2._stop.set()
        return original_record(seconds)

    robot2.record_audio = record
    assistant2._listen_loop()
    assert "Hi! What can I do for you?" in said2
    assert timeline2.view()["tasks"][0]["title"] == "Joke"
    assert 7 in clips  # the request clip is longer than the wake clips

    # ---------------- awake session: filters against false commands ----------------
    from assistant import command_filter as cf
    C, I, S = "COMMAND", "IGNORE", "SLEEP"
    assert cf.classify("", status="NO_SPEECH_RECOGNIZED")[0] == I
    assert cf.classify("tell me a joke", confidence=0.3)[0] == I                      # unclear sound
    assert cf.classify("the", confidence=0.9) == (I, "filler noise")                  # noise word
    assert cf.classify("banana", confidence=0.9) == (I, "too short")
    assert cf.classify("I think the bus comes at five", confidence=0.9) == (I, "not addressed to Aisty")
    assert cf.classify("aisty what time is it", confidence=0.9)[0] == C              # says "Aisty"
    assert cf.classify("remind me to call mum in ten minutes", confidence=0.9)[0] == C  # command
    assert cf.classify("stop", confidence=0.9)[0] == C
    assert cf.classify("go to sleep", confidence=0.9)[0] == S
    assert cf.classify("I am fine thank you", confidence=0.9, last_question_at=100, now=110)[0] == C  # answer
    assert cf.classify("I am fine thank you", confidence=0.9, last_question_at=100, now=160)[0] == I
    echo = cf.classify("why did the robot cross the road", confidence=0.9,
                       last_spoken="Why did the robot cross the road? To charge!", last_spoken_at=100, now=105)
    assert echo == (I, "Aisty's own voice")

    assistant3, robot3, rec3, companion3, timeline3, notes3, said3, clock3, mono3 = build()
    assistant3._wake_up()
    for heard in ("I think the bus comes at five", "the", "aisty tell me a joke"):
        assistant3._on_heard({"success": True, "transcript": heard, "recognition_status": "TRANSCRIBED"})
    assert [t["title"] for t in timeline3.view()["tasks"]] == ["Joke"]
    assert assistant3.ignored == {"not addressed to Aisty": 1, "filler noise": 1}
    assistant3._on_heard({"success": True, "transcript": "that's all thanks", "recognition_status": "TRANSCRIBED"})
    assert not assistant3.is_awake() and said3[-1].startswith("Okay, I'll rest now")
    # Asleep: commands without "Hello Aisty" are ignored.
    assert assistant3._on_heard({"success": True, "transcript": "aisty tell me a story",
                                 "recognition_status": "TRANSCRIBED"}) is False
    print("Awake session and false-command filters passed.")

    # ---------------- start refuses without a microphone or a model ----------------
    sim = MistySimulation()
    sim.connect()
    no_mic = MistyAssistant(sim, Recognizer(), SpeechOutputService(sim), TaskTimeline())
    assert no_mic.start()["success"] is False

    class NoModel(Recognizer):
        initialized = False

    assert MistyAssistant(robot, NoModel(), SpeechOutputService(robot), TaskTimeline()).start()["success"] is False
    # ---------------- pet-like behaviour (2026-12-08) ----------------
    from assistant.motion import MotionController
    from assistant.pet_behaviour import PetBehaviour, SimulatedSensors
    import threading as _threading
    assistant, robot, rec, companion, timeline, notes, said, clock, mono = build()
    sensors = SimulatedSensors()
    motion = MotionController(robot, charging_provider=lambda: False, alert_provider=lambda: False,
                              sleep=lambda s: None)
    pet = PetBehaviour(robot, sensors, motion=motion, say=assistant._say, sleep=lambda s: None)
    assistant.motion, assistant.pet = motion, pet
    assistant.reactions.yaw_provider = lambda: pet.head_yaw
    sensors.speech = 90 + 20  # "Hello Aisty" from 20 deg left: Aisty looks there and keeps looking
    rec.queue = ["look at me"]
    started = []
    original_thread = _threading.Thread

    class InlineThread:  # run pet behaviours inline so the test is deterministic
        def __init__(self, target=None, args=(), daemon=None, **kw):
            self.target, self.args = target, args

        def start(self):
            started.append(self.target.__name__)
            self.target(*self.args)

    import assistant.misty_assistant as _module
    _module.threading.Thread = InlineThread
    try:
        result = assistant.handle_wake()
        assert robot.head["yaw"] == 20.0, robot.head  # greeting gesture kept the head on the caller
        assert {k: v for k, v in result["task"]["payload"].items() if k != "trace_id"} == \
            {"type": "PET", "behaviour": "face_person"}
        assistant.step()
        assert "_run_pet" in started and said[-1] == "I'm looking at you."
        # "shake my hand" -> handshake, arm forward then down.
        rec.queue = ["shake my hand"]
        mono[0] += 30
        assistant.handle_wake()
        assistant.step()  # "look at me" finishes
        assistant.step()  # handshake starts
        assert robot.arms == {"left": 90.0, "right": 90.0} and any("Nice to meet you" in t for t in said)
        # Charging: Aisty explains instead of driving.
        mono[0] += 30
        assistant.step()
        motion.charging_provider = lambda: True
        rec.queue = ["come here"]
        assistant.handle_wake()
        assistant.step()
        assert said[-1] == "Sorry, I can't do that right now: Aisty is on its charger.", said[-1]
        motion.charging_provider = lambda: False
        # "stay" while following -> Aisty stops and says so.
        pet.mode = "FOLLOW"
        rec.queue = ["stay"]
        assistant.handle_wake()
        assert pet.mode == "IDLE" and said[-1] == "Okay, I'll stay here."
    finally:
        _module.threading.Thread = original_thread
    print("Pet behaviour in the assistant passed.")

    # Patrol gate (2026-12-08 fix: patrol mode was on but Aisty never roamed).
    assistant, robot, rec, companion, timeline, notes, said, clock, mono = build()
    sensors = SimulatedSensors()
    motion = MotionController(robot, enabled=True, sleep=lambda s: None)
    assistant.motion = motion
    assistant.pet = PetBehaviour(robot, sensors, motion=motion, say=lambda t: None, sleep=lambda s: None)

    class Alive:
        def is_alive(self):
            return True

    assistant._threads = [Alive()]
    assistant.state = "IDLE"  # resting after start()
    assistant.awake_until = 0
    assistant._battery_cache = None  # Aisty didn't answer the battery question: still roam
    assert assistant.patrol_allowed() is True
    assistant._battery_cache = {"charge_percent": None, "is_charging": False}
    assert assistant.patrol_allowed() is True
    assistant._battery_cache = {"charge_percent": 10, "is_charging": False}
    assert assistant.patrol_allowed() is False  # known low battery
    assistant._battery_cache = {"charge_percent": 80, "is_charging": True}
    assert assistant.patrol_allowed() is False  # on the charger
    assert assistant.patrol_waiting_for() == "Aisty is on its charger"
    # Awake (blue) only holds patrol back for 45 s after the last conversation.
    assistant._battery_cache = None
    assistant._wake_up()
    assert assistant.patrol_waiting_for().startswith("Aisty just talked"), assistant.patrol_waiting_for()
    mono[0] += 46
    assert assistant.is_awake() and assistant.patrol_allowed() is True
    assistant.awake_until = 0
    assistant._battery_cache = {"charge_percent": 80, "is_charging": True}
    pet_status = assistant.pet
    pet_status.start_patrol(lambda: False, interval=60, waiting_for=assistant.patrol_waiting_for)
    assert pet_status.get_status()["patrol_waiting_for"] == "Aisty is on its charger"
    pet_status.stop_patrol()
    # Battery pushed by Aisty's sensor feed is used first, without asking Aisty's web server.
    import time as _time
    sensors.battery = {"charge_percent": 55, "is_charging": False, "time": _time.monotonic()}
    robot.battery = {"charge_percent": 99, "is_charging": False}
    assert assistant._battery() == {"charge_percent": 55, "is_charging": False}
    sensors.battery["time"] -= 600  # stale feed reading -> ask Aisty
    assert assistant._battery()["charge_percent"] == 99
    # A failed battery read is retried after 30 s, not 5 minutes.
    robot.get_battery = lambda: None
    sensors.battery = None
    assistant._last_battery_check = -1e9
    assistant._check_battery()
    first = assistant._last_battery_check
    assert assistant._battery_cache is None and mono[0] - first >= 270
    print("Patrol gate passed.")

    # Voice: "go into patrol mode" / "stop patrol" / "what do you see" (2026-12-09).
    from assistant.perception import PerceptionService
    assistant, robot, rec, companion, timeline, notes, said, clock, mono = build()
    sensors = SimulatedSensors()
    motion = MotionController(robot, enabled=False, sleep=lambda s: None)
    pet = PetBehaviour(robot, sensors, motion=motion, say=lambda t: None, sleep=lambda s: None)
    assistant.motion, assistant.pet = motion, pet
    assistant._battery_cache = {"charge_percent": 80, "is_charging": False}
    rec.queue = ["can you go into patrol mode"]
    assistant.handle_wake()
    assert motion.enabled is True and "patrol mode is on" in said[-1], said[-1]
    assert pet._phase == "ROAM" and assistant._last_activity < 0  # wanders straight away
    assistant._threads = [Alive()]
    assert assistant.patrol_allowed() is True  # even though Aisty is still awake
    rec.queue = ["stop patrol"]
    assistant.handle_wake()
    assert motion.enabled is False and "patrol mode is off" in said[-1]
    assistant._battery_cache = {"charge_percent": 80, "is_charging": True}
    rec.queue = ["start patrolling"]
    assistant.handle_wake()
    assert motion.enabled is True and "charger" in said[-1]
    sensors.objects = {"person": {"confidence": 0.9, "bearing": 0}, "chair": {"confidence": 0.8}}
    assistant.perception = PerceptionService(sensors, robot=robot, pet=pet, motion=motion)
    rec.queue = ["what do you see"]
    assistant.handle_wake()
    assert said[-1].startswith("I can see a person and a chair"), said[-1]
    print("Patrol and perception by voice passed.")

    # Start-up: awake and blue straight away; purple only after 10 quiet minutes (2026-12-09).
    import assistant.misty_assistant as _module2
    from assistant import led_scheme as _leds

    class Idle:
        def __init__(self, *a, **k):
            pass

        def start(self):
            pass

        def is_alive(self):
            return True

        def join(self, timeout=None):
            pass

    assistant, robot, rec, companion, timeline, notes, said, clock, mono = build()
    real_thread = _module2.threading.Thread
    _module2.threading.Thread = Idle
    try:
        assert assistant.start()["success"]
    finally:
        _module2.threading.Thread = real_thread
    blue, purple = _leds.SCHEME["LISTENING"][0], _leds.SCHEME["IDLE"][0]
    assert assistant.is_awake() and robot.led_log[-1] == tuple(blue), robot.led_log[-1]
    motion = MotionController(robot, enabled=True, sleep=lambda s: None)
    assistant.motion = motion
    assistant._battery_cache = {"charge_percent": 80, "is_charging": False}
    assert assistant.patrol_allowed() is True  # patrols while blue
    mono[0] += 9 * 60
    assistant.step()
    assert assistant.is_awake() and robot.led_log[-1] == tuple(blue)
    mono[0] += 61
    assistant.step()
    assert not assistant.is_awake() and robot.led_log[-1] == tuple(purple)
    print("Starts awake (blue) passed.")

    # Several tasks at once (2026-12-09): follow (wheels + head) while telling a joke (voice).
    assistant, robot, rec, companion, timeline, notes, said, clock, mono = build()
    sensors = SimulatedSensors()
    motion = MotionController(robot, enabled=True, sleep=lambda s: None)
    pet = PetBehaviour(robot, sensors, motion=motion, say=lambda t: None, sleep=lambda s: None)
    assistant.motion, assistant.pet = motion, pet
    jobs = []

    class Later:  # pet behaviours "run" until the test ends them
        def __init__(self, target=None, args=(), daemon=None, **kw):
            self.target, self.args = target, args

        def start(self):
            jobs.append(self)

    _module2.threading.Thread = Later
    try:
        rec.queue = ["follow me"]
        assistant.handle_wake()
        assistant.step()
        follow = timeline.current()
        assert follow["title"] == "Follow me" and assistant._task_until[follow["id"]] == float("inf")
        pet.mode = "FOLLOW"
        rec.queue = ["tell me a joke"]
        result = assistant.handle_wake()
        assert result["decision"] == "RUNS_ALONGSIDE", result["decision"]
        head_before = dict(robot.head)
        assistant.step()
        running = {t["title"] for t in timeline.running()}
        assert running == {"Follow me", "Joke"}, running
        assert said[-1] == "Why did the robot cross the road?"
        assert robot.head == head_before  # the joke's gesture left the head to the following
        assistant._threads, assistant._last_activity = [Alive()], -1e9
        assert assistant.patrol_waiting_for() == "Aisty is doing a task that needs its wheels", assistant.patrol_waiting_for()
        mono[0] += 30
        assistant.step()  # the joke is over, following goes on
        assert [t["title"] for t in timeline.running()] == ["Follow me"]
        pet.mode = "IDLE"
        follow_job = next(j for j in jobs if j.target.__name__ == "_run_pet")
        pet.run = lambda behaviour, requested=True: {"success": True, "reason": "lost"}
        follow_job.target(*follow_job.args)  # following ends
        assistant.step()
        assert timeline.running() == []
    finally:
        _module2.threading.Thread = real_thread
    print("Several tasks at once passed.")
    print("ALL ASSISTANT TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
