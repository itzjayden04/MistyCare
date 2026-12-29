# ==========================================
# AISTYCARE - ALWAYS-ON MISTY ASSISTANT
# Owner requirements 2026-12-07, items 1-7
# ==========================================

"""Always listening for "Hello Aisty", planning work on the task timeline.

Two background threads:
- listener: records short clips from Aisty's microphone and waits for the
  wake phrase. After "Hello Aisty" it asks what to do (blue light), hears
  the request, and turns it into a task on the timeline. It keeps listening
  while tasks run (green light), except while Aisty itself is speaking.
- executor: advances the timeline every half second, runs the task that
  should run now, pauses it when something more important arrives, resumes
  it afterwards, and watches the battery.

Privacy: clips before the wake phrase are never shown, saved or sent.
Only the user's request after "Hello Aisty" goes to the AI.
"""

import threading
import time
from datetime import datetime, timedelta, timezone

from assistant import actuators, command_filter, identity, intents, led_scheme
from assistant.reactions import ReactionEngine
from assistant.tiers import ALERT_MOMENT, ALERT_SPEECH, DETECTION_KIND
from monitoring.activity import IN, THINK, activity
from monitoring.error_handler import handle_error
from monitoring.logger import setup_logger
from speech.audio_convert import to_mono_pcm16

logger = setup_logger("AIstyCARE.Assistant")

WAKE_SECONDS = 4
AWAKE_CLIP_SECONDS = 5
AWAKE_MINUTES = 10  # owner request: back to purple after 10 minutes without commands
REQUEST_SECONDS = 7
# Aisty's text-to-speech starts about a second after the request is accepted;
# without this allowance the microphone opened while Aisty was still talking.
SPEECH_START_LATENCY = 1.2
LOW_BATTERY = 20
CRITICAL_BATTERY = 10
BATTERY_CHECK_SECONDS = 300
PATROL_AFTER_TALK_S = 45  # while awake, patrol waits this long after the last conversation
BATTERY_REMIND_MINUTES = 30


class _Transcription:
    """Transcribe one clip on a worker thread; result() returns the recognizer's result dict."""

    def __init__(self, assistant, recording):
        self._assistant = assistant
        self._recording = recording
        self._value = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            recording = self._recording() if callable(self._recording) else self._recording  # may download first
            if not recording:
                self._value = None
                return
            result = self._assistant.recognizer.transcribe_wav(to_mono_pcm16(recording))
            self._value = result if result.get("success") else None
        except Exception:
            self._value = None

    def result(self, timeout=10):
        self._thread.join(timeout)
        return self._value


class MistyAssistant:

    def __init__(self, robot, recognizer, speech, timeline, companion=None, notifications=None,
                 movements=None, wake_matcher=None, clock=None, monotonic=None, sleep=None, motion=None,
                 pet=None):
        self.robot = robot
        self.recognizer = recognizer
        self.speech = speech
        self.timeline = timeline
        self.companion = companion
        self.notifications = notifications
        self.movements = movements
        self.motion = motion
        self.care = None  # homecare features: water, check-ins, exercise, games, lists (2026-12-30)
        self.pet = pet  # pet-like behaviour: turn to the voice, look at people, follow
        self.perception = None  # everything Aisty senses, put together (2026-12-09)
        self._last_activity = -1e9
        self.is_wake = wake_matcher or identity.is_wake_phrase
        self.reactions = ReactionEngine(robot, charging_provider=self._is_charging, led_override=self._led_for)
        self.reactions.held_parts_provider = self._held_parts
        self.reactions.speaking_provider = self._speaking
        self.typed_only = False  # simulation: plan and run tasks, but no microphone
        self.awake_until = 0.0
        self.last_spoken, self.last_spoken_at, self.last_question_at = None, None, None
        self.ignored = {}
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._mono = monotonic or time.monotonic
        self._sleep = sleep or time.sleep
        self._stop = threading.Event()
        self._threads = []
        self._lock = threading.RLock()
        self.state = "STOPPED"
        self.busy_until = 0.0  # end of the latest speech line
        self._task_until = {}  # task id -> when it is done (several tasks can run at once)
        self.conversation_id = None
        self._last_battery_check = -1e9
        self._last_battery_task = None
        self.stats = {"wake_words": 0, "requests": 0, "not_understood": 0, "tasks_done": 0, "interruptions": 0}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self):
        if self._threads and any(t.is_alive() for t in self._threads):
            return {"success": True, "message": "Assistant is already running."}
        can_listen = callable(getattr(self.robot, "record_audio", None))
        if not self.typed_only:
            if not can_listen:
                return {"success": False, "error": "This robot has no microphone access (use ROBOT_MODE=REAL)."}
            if not getattr(self.recognizer, "initialized", False):
                return {"success": False, "error": "Speech recognition is unavailable; check SPEECH_MODEL_PATH."}
        self._stop.clear()
        self._threads = [threading.Thread(target=self._execute_loop, name="AistyExecutor", daemon=True)]
        if not self.typed_only:
            self._threads.append(threading.Thread(target=self._listen_loop, name="AistyListener", daemon=True))
        for thread in self._threads:
            thread.start()
        self._set_state("IDLE")
        # Owner 2026-12-09: Aisty starts awake (blue, listening for requests) and only goes
        # purple ("Hello Aisty" only) after 10 minutes without a spoken command, patrolling or not.
        self._wake_up()
        self._last_activity = -1e9  # nobody has talked yet: patrol may start straight away
        self.reactions.react("IDLE")  # shown blue while awake
        if self.notifications is not None:
            self.notifications.notify(
                "Aisty is ready (simulation, typed requests)." if self.typed_only
                else "Aisty is awake and listening (blue).", level="SUCCESS", category="ASSISTANT",
                speak="I'm ready." if self.typed_only else "I'm ready and listening.")
        return {"success": True, "message": "Assistant started."}

    def stop(self, timeout=8):
        self._stop.set()
        self.reactions.cancel()
        if self.care is not None:
            self.care.cancel()
        for thread in self._threads:
            thread.join(timeout=timeout)
        self._threads = []
        self.state = "STOPPED"
        try:
            self.speech.stop()
            self.robot.set_led(0, 0, 0)
        except Exception:
            pass
        return {"success": True, "message": "Assistant stopped."}

    def get_status(self):
        alive = any(t.is_alive() for t in self._threads)
        return {
            "module": "MistyAssistant",
            "running": alive,
            "worker_running": alive,
            "state": self.state if alive else "STOPPED",
            "current_task": self.timeline.current(),
            "running_tasks": self.timeline.running(),  # several at once when they use different parts
            "awake": self.is_awake(),
            "awake_seconds_left": max(0, round(self.awake_until - self._mono())) if self.is_awake() else 0,
            "ignored_sounds": dict(self.ignored),
            "statistics": dict(self.stats),
        }

    # ------------------------------------------------------------------
    # Listening (items 1-3)
    # ------------------------------------------------------------------

    def _listen_loop(self):
        failures = 0
        pending = None  # transcription of the previous clip, running in the background
        while not self._stop.is_set():
            try:
                if self._speaking() or self.state in ("GREETING", "LISTENING"):
                    pending = None
                    self._sleep(0.3)  # do not hear ourselves
                    continue
                awake = self.is_awake()
                recording = self._record(AWAKE_CLIP_SECONDS if awake else WAKE_SECONDS)
                heard = pending.result() if pending is not None else None
                pending = None
                if heard is not None and self._on_heard(heard):
                    continue  # acted on it; drop the clip recorded meanwhile
                if recording:
                    failures = 0
                    pending = _Transcription(self, recording)
                else:
                    failures += 1
                    if failures in (3, 30):
                        self._notify("Aisty's microphone is not responding.", "WARNING")
                    self._sleep(min(10, 1 + failures))
            except Exception as exc:
                handle_error("Assistant.Listener", exc)
                self._sleep(2)

    def _record(self, seconds):
        """Record a clip; keep AIstyCARE's light colour on the whole time.

        Aisty switches its own recording light on and off with every clip, so the
        colour is put back both when a clip starts and when it stops, and the next
        clip starts straight away while the last one downloads in the background:
        the light stays blue (or purple) and Aisty keeps listening (2026-12-09)."""
        state = self.reactions.led_state or ("LISTENING" if self.is_awake() else "IDLE")
        show = lambda: led_scheme.apply(self.robot, state)  # noqa: E731
        try:
            return self.robot.record_audio(seconds, on_started=show, on_stopped=show, fetch_later=True)
        except TypeError:  # robots without those options
            try:
                return self.robot.record_audio(seconds, on_started=show)
            except TypeError:
                return self.robot.record_audio(seconds)

    def is_awake(self):
        return self._mono() < self.awake_until

    def _wake_up(self):
        self.awake_until = self._mono() + AWAKE_MINUTES * 60
        self._last_activity = self._mono()

    def go_to_sleep(self, announce=True):
        self.awake_until = 0.0
        if announce:
            self._say_and_wait("Okay, I'll rest now. Say Hello Aisty when you need me.")
            self.reactions.react("BEDTIME")
            self._sleep(2.5)  # let it lie down before the light goes back to resting
        self._back_to_rest()
        self._notify("Aisty is resting (purple). Say \"Hello Aisty\" to wake it.", "INFO")

    def _led_for(self, led_state):
        """While awake, Aisty stays blue (still listening), except for alerts."""
        if self.is_awake() and led_state in ("IDLE", "THINKING", "WORKING", "REMINDER", "PAUSED"):
            return "LISTENING"
        return led_state

    def _on_heard(self, heard):
        """Handle one transcribed clip. Returns True if Aisty acted on it."""
        text = heard.get("transcript", "")
        if not self.is_awake():
            if self.is_wake(text):
                activity.record(IN, "voice", f"Heard the wake phrase \"{identity.WAKE_PHRASE}\"")
                with activity.thinking("Woken by voice"):
                    activity.step("Heard", f"\"{identity.WAKE_PHRASE}\", so I wake up and ask what you need.")
                    self.handle_wake()
                return True
            if text:  # privacy: only the fact, never the words
                activity.record(IN, "voice", "Heard talking before the wake phrase", "Not kept and not shown.",
                                every=10.0)
            return False
        if self.is_wake(text) and len(text.split()) <= 4:
            activity.record(IN, "voice", f"Heard \"{identity.WAKE_PHRASE}\" again")
            self._wake_up()
            self._turn_to_caller()
            self.reactions.react("WAKE_GREET")
            self._say_and_wait("Yes? I'm listening.")
            self.reactions.react("LISTENING")
            return True
        decision, reason = command_filter.classify(
            text, heard.get("confidence"), heard.get("recognition_status"),
            self.last_spoken, self.last_spoken_at, self.last_question_at, self._mono(),
            expecting=self.care is not None and self.care.expecting())
        if decision == "IGNORE":
            self.ignored[reason] = self.ignored.get(reason, 0) + 1
            if reason != "silence":  # privacy: the reason only, never other people's words
                activity.record(IN, "voice", "Ignored a sound", reason, every=5.0, key=f"ignored:{reason}")
            return False
        text = identity.normalise(text)
        activity.record(IN, "voice", "Heard you", text)
        if decision == "SLEEP":
            self.go_to_sleep()
            return True
        self._wake_up()
        self.stats["requests"] += 1
        with activity.thinking("Heard a command", text):
            activity.step("Heard", f"\"{text}\""
                          + (f" (recognition {round(heard['confidence'] * 100)}% sure)" if heard.get("confidence") else ""))
            activity.step("Is it for me?", f"Yes: {reason}.")
            self.reactions.react("THINKING")
            self.handle_request(text)
        self._back_to_rest()
        return True

    def _speaking(self):
        try:
            return self.speech.get_playback_state().get("state") == "SPEAKING"
        except Exception:
            return False

    def _hear(self, seconds):
        recording = self.robot.record_audio(seconds)
        if not recording:
            return None
        try:
            result = self.recognizer.transcribe_wav(to_mono_pcm16(recording))
        except ValueError:
            return None
        if not result.get("success"):
            return None
        if result.get("recognition_status") == "LOW_CONFIDENCE":
            return ""
        return result.get("transcript", "")

    def handle_wake(self):
        """Item 2: greet, ask what to do (blue light), hear the request, plan it."""
        self.stats["wake_words"] += 1
        self._wake_up()
        current = self.timeline.current()
        self._set_state("GREETING")  # wake-word listening pauses until the request is heard
        self._turn_to_caller()
        self.reactions.react("WAKE_GREET")  # happy face + wave, cyan: "I heard you, I'm answering"
        prompt = (f"Yes? I'm working on {current['title'].lower()}. What do you need?"
                  if current else "Hi! What can I do for you?")
        try:
            self._say_and_wait(prompt)
            # Blue only now, exactly when the microphone opens.
            self._set_state("LISTENING")
            self.reactions.react("LISTENING")
            request = self._hear(REQUEST_SECONDS)
            self.reactions.react("THINKING")
            if not request:
                self.stats["not_understood"] += 1
                activity.step("Heard", "Nothing I could understand.", ok=False)
                self.reactions.react("NOT_UNDERSTOOD")
                self._say_and_wait("Sorry, I didn't catch that. I'm still listening.")
                return {"handled": False}
            self.stats["requests"] += 1
            request = identity.normalise(request)
            activity.record(IN, "voice", "Heard you", request)
            activity.step("Heard", f"\"{request}\"")
            self.reactions.react("THINKING")
            return self.handle_request(request)
        finally:
            # Always back to rest, even if a request failed, or patrol would wait forever.
            self._back_to_rest()

    def handle_request(self, request, source="voice"):
        """Turn a request into a control action or a timeline task."""
        with activity.thinking("Typed request" if source == "typed" else "Request", request, source=source):
            result = self._handle_request(request)
            if result.get("task"):
                activity.result(f"Planned: {result['task']['title']}")
            return result

    DECISIONS = {"SCHEDULED": "it is for later, so I put it on the timeline",
                 "STARTS_NEXT": "nothing else is running, so I start now",
                 "RUNS_ALONGSIDE": "it needs other body parts than my current task, so I do both",
                 "INTERRUPTS_CURRENT": "it is more important than my current task, so I pause that one",
                 "WAITS_FOR_CURRENT": "I finish my current task first"}

    def _handle_request(self, request):
        now_local = self._clock().astimezone()
        request = identity.normalise(request)
        intent = intents.parse(request, now_local)
        if self.care is not None:
            # An open question (check-in, brain game) gets the answer, unless this is a clear command.
            answered = self.care.answer(request, intent)
            if answered:
                activity.step("Understood", "An answer to my question.")
                activity.step("Decision", f"I reply: {answered}")
                self._say_and_wait(answered)
                return {"handled": True, "care": True}
            # "Read my emergency card" asks for information; it is not a call for help.
            if intent.get("kind") == "HELP_REQUEST" and self.care.asks_for_card(request):
                intent = {"action": "TASK", "kind": "CONVERSATION"}
            if intent.get("kind") in (None, "CONVERSATION", "GAME") \
                    and intent.get("control") in (None, "DESCRIBE_PLAN"):
                care = self.care.parse(request)
                if care and care.get("say"):
                    activity.step("Understood", "A homecare request I can answer from my own records.")
                    activity.step("Decision", f"I reply: {care['say']}")
                    self._say_and_wait(care["say"])
                    return {"handled": True, "care": True}
                if care:
                    intent = {"action": "TASK", "duration": 2, **care["task"]}
        action = intent["action"]
        activity.step("Understood", self._explain_intent(intent))
        if action == "CONTROL":
            return self._control(intent)
        if action != "TASK":
            return {"handled": False}
        start = intent.get("start")
        added = self.timeline.add(
            intent["title"], kind=intent["kind"],
            start_at=start.astimezone(timezone.utc) if start else None,
            duration_minutes=intent["duration"],
            payload=dict(intent["payload"], trace_id=activity.current_trace()),
        )
        if not added.get("success"):
            self._say_and_wait("Sorry, I couldn't plan that.")
            return {"handled": False, "error": added.get("error")}
        task, decision = added["task"], added["decision"]
        activity.step("Priority", f"Tier {task['tier']} ({task['tier_name'].replace('_', ' ').lower()}), needs: "
                                  f"{', '.join(p.lower() for p in task['parts'])}.")
        activity.step("Decision", f"{self.DECISIONS.get(decision, decision)}.")
        if decision == "SCHEDULED":
            self._say_and_wait(f"Okay, I'll remind you at {start.strftime('%I:%M %p').lstrip('0')}.")
            self._notify(f"Scheduled: {task['title']} at {start.strftime('%H:%M')}", "INFO", "TIMELINE")
        elif decision == "WAITS_FOR_CURRENT":
            self._say_and_wait("Sure, I'll do that right after this.")
        return {"handled": True, "task": task, "decision": decision}

    @staticmethod
    def _explain_intent(intent):
        if intent["action"] == "CONTROL":
            return f"A direct command: {intent['control'].replace('_', ' ').lower()}."
        if intent["action"] != "TASK":
            return "Nothing to do."
        if intent["kind"] == "CONVERSATION":
            return "No fixed command matches, so this is a conversation for the AI."
        return f"A task: {intent['title']}."

    def stop_current(self):
        """Stop everything Aisty is doing now: (tasks stopped, was it moving). Planned tasks stay."""
        asking = self.care is not None and self.care.cancel()
        running = self.timeline.running()
        moving = self.pet is not None and self.pet.mode != "IDLE"
        if moving:
            self.pet.cancel()
        if running:
            self.speech.stop()
            for task in running:
                self._stop_parts(task.get("parts"))
                self.timeline.cancel(task["id"])
                self._task_until.pop(task["id"], None)
            self.busy_until = 0
            if self.state == "WORKING":
                self._set_state("IDLE")
        return bool(running) or asking, moving

    def _control(self, intent):
        control = intent["control"]
        activity.step("Decision", "I can do this straight away, without the AI.")
        if control == "CANCEL_CURRENT":
            running, moving = self.stop_current()
            if running:
                self._say_and_wait("Okay, I'll stay here." if moving else "Okay, stopped.")
            elif moving:
                self._say_and_wait("Okay, I'll stay here.")
            else:
                self._say_and_wait("There's nothing to stop.")
        elif control == "DESCRIBE_PLAN":
            self._say_and_wait(self.describe_plan())
        elif control == "BATTERY":
            battery = self._battery()
            self._say_and_wait(f"My battery is at {battery['charge_percent']} percent."
                               if battery and battery.get("charge_percent") is not None
                               else "I can't read my battery right now.")
        elif control == "PATROL_ON":
            self._patrol(True)
        elif control == "PATROL_OFF":
            self._patrol(False)
        elif control == "DESCRIBE_SEEN":
            self._say_and_wait(self.perception.describe() if self.perception is not None
                               else "I can't use my sensors right now.")
        elif control == "ASK_TIME":
            self._say_and_wait("When should I remind you? Say Hello Aisty and include a time, "
                               "like in ten minutes, or at three p m.")
        return {"handled": True, "control": control}

    def _patrol(self, on):
        """Voice switch for patrol mode (owner 2026-12-09: "go into patrol mode")."""
        if self.motion is None:
            self._say_and_wait("I can't drive right now.")
            return
        self.motion.set_enabled(on)
        if not on:
            if self.pet is not None:
                self.pet.pause_patrol()
            self._say_and_wait("Okay, patrol mode is off. I'll stay here unless you ask me to move.")
            return
        if self._is_charging():
            self._say_and_wait("Patrol mode is on. I'm on my charger, so I'll start wandering "
                               "once I'm taken off it.")
            return
        self._say_and_wait("Okay, patrol mode is on. I'll wander around and keep an eye on things. "
                           "Say Hello Aisty, stop patrol, when you want me to stay.")
        self._last_activity, self._roam_after_reply = -1e9, True  # start now, not 45 s after the talk
        if self.pet is not None:
            self.pet.roam_now()

    def describe_plan(self):
        view = self.timeline.view(hours=12)
        current = self.timeline.current()
        upcoming = [t for t in view["tasks"] if t["status"] == "PLANNED"][:3]
        parts = [f"Right now I'm on {current['title'].lower()}." if current else "I'm free right now."]
        for task in upcoming:
            when = datetime.fromisoformat(task["start_at"]).astimezone()
            parts.append(f"At {when.strftime('%I:%M %p').lstrip('0')}, {task['title'].lower()}.")
        if not upcoming:
            parts.append("Nothing else is planned.")
        return " ".join(parts)

    # ------------------------------------------------------------------
    # Executing the timeline (items 4-6)
    # ------------------------------------------------------------------

    def _execute_loop(self):
        while not self._stop.is_set():
            try:
                self.step()
            except Exception as exc:
                handle_error("Assistant.Executor", exc)
            self._sleep(0.5)

    def step(self):
        """One executor pass: battery, timeline events, task completion, sleep timer."""
        self._check_battery()
        if self.care is not None:
            self.care.tick()
        if self.awake_until and self.timeline.current():
            self.awake_until = max(self.awake_until, self._mono() + AWAKE_MINUTES * 60)
        if self.awake_until and not self.is_awake() and self.state not in ("GREETING", "LISTENING") \
                and not self._speaking():
            self.go_to_sleep()
        if self.state == "LISTENING":
            return  # hold the plan while the user is talking to Aisty
        if self.pet is not None and self.state in ("IDLE", "WORKING") and not self._speaking():
            try:
                self.pet.idle_tick(self.is_awake())
            except Exception as exc:
                handle_error("Assistant.Pet", exc)
        for event, task in self.timeline.tick():
            activity.record(THINK, "timeline", f"{event.capitalize()}: {task.title}", f"tier {task.tier}")
            if event == "PAUSED":
                self.stats["interruptions"] += 1
                self._stop_parts(task.parts)  # stop only what the paused task was using
                self._task_until.pop(task.id, None)
                self.reactions.react("PAUSED")
                self._notify(f"Paused \"{task.title}\" for something more important.", "INFO", "TIMELINE")
            elif event in ("STARTED", "RESUMED"):
                self._run(task, resumed=event == "RESUMED")
            elif event == "EXPIRED":
                self._notify(f"Missed: {task.title}", "WARNING", "TIMELINE")
        finished = [t for t in self.timeline.running() if self._mono() >= self._task_until.get(t["id"], 0)]
        for task in finished:
            self.timeline.complete(task["id"])
            self._task_until.pop(task["id"], None)
            self.stats["tasks_done"] += 1
        if finished:
            self.reactions.react("DONE")
            self._back_to_rest()

    def _run(self, task, resumed=False):
        """Run a task inside its thinking trace (the one that planned it, when there is one)."""
        source = "timeline" if task.payload.get("trace_id") is None else "voice"
        with activity.thinking(f"Task: {task.title}", source=source, trace=task.payload.get("trace_id") or -1):
            activity.step("Start" if not resumed else "Resume", f"{task.title} (tier {task.tier}).")
            self._run_task(task, resumed)
            activity.result(task.payload.get("spoken"))

    def _run_task(self, task, resumed=False):
        self._set_state("WORKING")
        payload = task.payload
        kind = payload.get("type")
        if resumed and payload.get("spoken") and kind != "CARE":  # exercise and games start again
            self.reactions.react("RESUMED")
            self._say(f"Now, back to {task.title.lower()}. {payload['spoken']}")
            return
        text, moment, action, pet_job, job = None, "SPEAKING", None, None, None
        try:
            if kind == "CHAT" and self.companion is not None:
                self.reactions.react("PONDERING")
                result = self.companion.chat(payload["text"], conversation_id=self.conversation_id)
                if result.get("success"):
                    self.conversation_id = result.get("conversation_id")
                    text = result.get("speech_text") or result.get("response")
                    action = result.get("action")
                else:
                    text = result.get("fallback_response") or "Sorry, I'm having trouble thinking right now."
            elif kind == "ACTIVITY" and self.companion is not None:
                self.reactions.react("PONDERING")
                result = self.companion.create_activity(payload["activity"], topic=payload.get("topic"),
                                                        conversation_id=self.conversation_id)
                text = (result.get("speech_text") or result.get("response")) if result.get("success") \
                    else "Sorry, I couldn't think of one right now."
                action = result.get("action") if result.get("success") else None
                moment = "JOKE" if payload["activity"] == "JOKE" else "STORY"
            elif kind == "REMINDER":
                text, moment = f"Here's your reminder: {payload.get('text', task.title)}.", "REMINDER"
                self._notify(task.title, "INFO", "REMINDER")
            elif kind == "HELP":
                text, moment = ("I'm here. If this is an emergency, please call 999 now, or 994 for a fire, "
                                "or ask someone nearby for help."), "PANIC"
                self._notify("Help request heard by Aisty.", "CRITICAL", "SAFETY")
            elif kind == "SAFETY_ALERT":
                if self.pet is not None:
                    self.pet.cancel()
                text = ALERT_SPEECH.get(task.kind, ALERT_SPEECH["SAFETY"])
                moment = ALERT_MOMENT.get(task.kind, "ALERT")
            elif kind == "CHECK_IN":
                # The camera noticed something (looks upset, lying still): ask, then listen.
                text, moment = payload.get("text"), payload.get("moment", "WORRIED")
                self._wake_up()
            elif kind == "CARE" and self.care is not None:
                text, moment, care_job = self.care.run(payload)
                if self.care.expecting():
                    self._wake_up()  # stay awake to hear the answer
                if care_job is not None:
                    job = (care_job, ())
            elif kind == "CHARGING":
                text, moment = payload.get("text", "My battery is low. Please put me on my charger."), "LOW_BATTERY"
            elif kind == "MOVE" and self.motion is not None:
                move = payload.get("action")
                check = self.motion.check(move, requested=True)
                if check is None:
                    job = (self.motion.perform, (move, False, True))
                    text, moment = "Okay!", "SPEAKING"
                else:
                    text, moment = self.motion.explain(check), "WORRIED"
            elif kind == "PET" and self.pet is not None:
                behaviour = payload.get("behaviour")
                check = self.pet.check(behaviour)
                if check is None:
                    text = self.pet.SPOKEN.get(behaviour)
                    moment = "GREET_FRIEND" if behaviour == "handshake" else "SPEAKING"
                    pet_job = behaviour  # the task holds its parts until the behaviour ends  # starts after the reaction, so gestures don't overwrite it
                else:
                    text, moment = f"Sorry, I can't do that right now: {check}.", "WORRIED"
            elif kind == "PET" and self.motion is not None:
                # No pet sensors (e.g. simulation without them): fall back to a simple move.
                fallback = {"approach": "come_closer", "face_person": "look_around",
                            "handshake": "wave", "follow": "come_closer"}.get(payload.get("behaviour"), "nod")
                check = self.motion.check(fallback, requested=True)
                if check is None:
                    job = (self.motion.perform, (fallback, False, True))
                    text, moment = "Okay!", "SPEAKING"
                else:
                    text, moment = self.motion.explain(check), "WORRIED"
            elif kind == "ROUTINE" and self.motion is not None:
                check = self.motion.check("dance", requested=True)
                if check is None:
                    job = (self.motion.perform, ("dance", False, True))
                    text, moment = "Let's dance!", "CELEBRATE"
                else:
                    text, moment = f"I'd love to dance, but I can't right now: {check}.", "SAD"
            elif kind == "ROUTINE":
                started = self.movements.start(payload.get("routine")) if self.movements else {"success": False}
                text = "Let's dance!" if started.get("success") else \
                    "I can't dance on this robot yet, but I'm happy you asked!"
                moment = "JOKE"
            else:
                text = f"Starting {task.title.lower()}."
        except Exception as exc:
            handle_error("Assistant.Task", exc)
            text = "Sorry, something went wrong with that."
        payload["spoken"] = text
        activity.step("Action", f"Say it with the {moment.lower().replace('_', ' ')} face and gesture"
                      + (f", then do the {str(job[1][0]).replace('_', ' ')} move" if job and job[1] else "") + ".")
        # Don't move a head or arms another running task is using (e.g. joke while following).
        self.reactions.react(moment, skip=self._held_parts(exclude=task.id), builtin=not (pet_job or job or action))
        self._say(text)
        self._task_until[task.id] = self.busy_until  # a spoken task is done when the line ends
        if pet_job:
            self._task_until[task.id] = float("inf")
            threading.Thread(target=self._run_pet, args=(pet_job, True, task.id), daemon=True).start()
        elif job:
            self._task_until[task.id] = float("inf")
            threading.Thread(target=self._run_job, args=(task.id, job), daemon=True).start()
        if action and self.pet is not None and action in dict(self.pet.PROMPT_ACTIONS):
            # DeepSeek chose a pet behaviour (come over, face the person, handshake).
            if self.pet.check(action, requested=False) is None:
                threading.Thread(target=self._run_pet, args=(action, False), daemon=True).start()
        elif action and self.motion is not None:
            # Move while talking; the motion controller runs every safety check
            # and says why if it refuses a wheel move.
            threading.Thread(target=self.motion.perform, args=(action, True), daemon=True).start()

    def _run_pet(self, behaviour, requested=True, task_id=None):
        try:
            result = self.pet.run(behaviour, requested=requested)
        finally:
            if task_id is not None and task_id in self._task_until:
                self._task_until[task_id] = self._mono()  # behaviour ended: the task is done
        if behaviour == "approach" and isinstance(result, dict) and not result.get("success"):
            self._say("I couldn't come any closer safely.")
        return result

    def _run_job(self, task_id, job):
        """Run a movement for a task; the task keeps its body parts until it ends."""
        try:
            return job[0](*job[1])
        except Exception as exc:
            handle_error("Assistant.Task", exc)
            return None
        finally:
            if task_id in self._task_until:
                self._task_until[task_id] = self._mono()

    def _held_parts(self, exclude=None):
        """Body parts in use by running tasks (and by a pet behaviour started elsewhere)."""
        held = set()
        for task in self.timeline.running():
            if task["id"] != exclude:
                held |= set(task.get("parts") or [])
        mode = getattr(self.pet, "mode", "IDLE") if self.pet is not None else "IDLE"
        if mode in ("FOLLOW", "APPROACH", "SEARCH", "TURNING"):
            held |= {actuators.WHEELS, actuators.HEAD}
        elif mode == "HANDSHAKE":
            held |= {actuators.ARMS, actuators.HEAD}
        return held

    def _stop_parts(self, parts):
        """Stop what a paused task was doing with these parts."""
        parts = set(parts or actuators.ALL)
        if self.care is not None and actuators.VOICE in parts:
            self.care.pause()
        if parts & {actuators.WHEELS, actuators.HEAD, actuators.ARMS} and self.pet is not None:
            self.pet.cancel()
        if actuators.WHEELS in parts:
            try:
                self.robot.stop()
            except Exception:
                pass
        if actuators.VOICE in parts:
            self.speech.stop()

    def _turn_to_caller(self):
        """Pet-like: face whoever said "Hello Aisty" (by the voice direction)."""
        if self.pet is None or not self.pet.enabled:
            return False
        try:
            self.pet.pause_patrol()  # stop roaming the moment someone calls
            return self.pet.turn_to_voice()
        except Exception as exc:
            handle_error("Assistant.Pet", exc)
            return False

    CHECK_IN_TEXT = {
        "UPSET": "You look a little down. I'm here if you want to talk. Are you okay?",
        "LYING_STILL": "I see you've been lying down for a while. Are you just resting, or do you need help?",
    }

    def handle_mood(self, kind):
        """Camera mood/posture cue -> a gentle check-in (tier 2) or a smile back."""
        if kind == "HAPPY":
            if self.state == "IDLE" and not self._speaking():
                self.reactions.react("SMILE_BACK")
            return None
        text = self.CHECK_IN_TEXT.get(kind)
        if text is None:
            return None
        activity.record(IN, "camera", "Looks upset" if kind == "UPSET" else "Lying still for a while",
                        "A guess from the camera, not a fact.")
        added = self.timeline.add("Check on you", kind="WELLBEING_CHECK", duration_minutes=1,
                                  payload={"type": "CHECK_IN", "text": text, "cue": kind})
        self._notify(f"Camera: {'looks upset' if kind == 'UPSET' else 'lying still for a while'} - Aisty is checking in.",
                     "INFO", "SAFETY")
        return added.get("task")

    def is_busy_listening(self):
        return self.state in ("GREETING", "LISTENING") or self._speaking()

    def patrol_allowed(self):
        """Patrol mode roams only while Aisty rests (purple), idle, healthy and off its charger."""
        return self.patrol_waiting_for() is None

    def patrol_waiting_for(self):
        """Why patrol mode isn't roaming right now (shown on the dashboard), or None."""
        if self.motion is None or not self.motion.enabled:
            return "patrol mode is off"
        if not any(t.is_alive() for t in self._threads):
            return "the assistant isn't running"
        # Awake (blue) no longer blocks roaming for 10 minutes: only right after talking.
        quiet = self._mono() - self._last_activity
        if self.is_awake() and quiet < PATROL_AFTER_TALK_S:
            return f"Aisty just talked with someone (wanders again in {round(PATROL_AFTER_TALK_S - quiet)} s)"
        if any(actuators.WHEELS in (t.get("parts") or []) for t in self.timeline.running()):
            return "Aisty is doing a task that needs its wheels"
        if self.state not in ("IDLE", "WORKING") or self._speaking():
            return "Aisty is talking or listening"
        battery = getattr(self, "_battery_cache", None)
        if battery and battery.get("is_charging"):
            return "Aisty is on its charger"
        # Unknown battery (Aisty didn't answer) doesn't block roaming; a known low level does.
        level = battery.get("charge_percent") if battery else None
        if level is not None and level < LOW_BATTERY:
            return f"battery is low ({level}%)"
        return None

    def raise_detection(self, detection_type, severity, event_id):
        """A safety detection becomes a tier-1 timeline task so Aisty reacts at once."""
        kind = DETECTION_KIND.get(detection_type)
        if kind is None or severity not in ("HIGH", "CRITICAL", "MEDIUM"):
            return None
        added = self.timeline.add(f"Safety: {kind.replace('_', ' ').lower()}", kind=kind, duration_minutes=1,
                                  payload={"type": "SAFETY_ALERT", "event_id": event_id})
        return added.get("task")

    # ------------------------------------------------------------------
    # Robot care (item 7)
    # ------------------------------------------------------------------

    def _is_charging(self):
        battery = getattr(self, "_battery_cache", None)
        return bool(battery and battery.get("is_charging"))

    def _battery(self):
        live = getattr(getattr(self.pet, "sensors", None), "battery", None)  # pushed by Aisty, no request
        if isinstance(live, dict) and live.get("charge_percent") is not None and \
                time.monotonic() - live.get("time", -1e9) <= 120:
            return {"charge_percent": live["charge_percent"], "is_charging": live["is_charging"]}
        getter = getattr(self.robot, "get_battery", None)
        try:
            return getter() if callable(getter) else None
        except Exception:
            return None

    def _check_battery(self):
        if self._mono() - self._last_battery_check < BATTERY_CHECK_SECONDS:
            return
        self._last_battery_check = self._mono()
        battery = self._battery()
        self._battery_cache = battery
        if battery is None:
            self._last_battery_check -= BATTERY_CHECK_SECONDS - 30  # retry in 30 s, not 5 minutes
        if not battery or battery.get("charge_percent") is None or battery.get("is_charging"):
            return
        level = battery["charge_percent"]
        if level >= LOW_BATTERY:
            return
        now = self._clock()
        if self._last_battery_task and now - self._last_battery_task < timedelta(minutes=BATTERY_REMIND_MINUTES):
            return
        self._last_battery_task = now
        critical = level < CRITICAL_BATTERY
        text = (f"My battery is very low, {level} percent. Please put me on my charger now."
                if critical else f"My battery is at {level} percent. Please put me on my charger soon.")
        self.timeline.add("Charging reminder", kind="CHARGING", duration_minutes=1,
                          payload={"type": "CHARGING", "text": text})
        self._notify(f"Battery {level}% - charge Aisty.", "CRITICAL" if critical else "WARNING", "ROBOT")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _remember_spoken(self, text):
        self.last_spoken, self.last_spoken_at = text, self._mono()
        if text.rstrip().endswith("?"):
            self.last_question_at = self._mono()

    def _say(self, text):
        if not text:
            self.busy_until = self._mono()
            return
        self._remember_spoken(text)
        result = self.speech.speak(text)
        duration = result.get("estimated_duration_seconds", 2.0) if result.get("success") else 0.5
        self.busy_until = self._mono() + duration

    def _say_and_wait(self, text):
        self._remember_spoken(text)
        result = self.speech.speak(text)
        if result.get("success"):
            self._sleep(result.get("estimated_duration_seconds", 1.5) + SPEECH_START_LATENCY)
        else:
            self._sleep(0.2)

    def _back_to_rest(self):
        if getattr(self, "_roam_after_reply", False):
            self._roam_after_reply = False  # "start patrol": wander now, don't wait after the talk
        else:
            self._last_activity = self._mono()
        if self.timeline.current():
            self._set_state("WORKING")
            self.reactions.react("WORKING")
        else:
            self._set_state("IDLE")
            self.reactions.react("IDLE")

    def _set_state(self, state):
        with self._lock:
            self.state = state

    def _notify(self, title, level="INFO", category="ASSISTANT"):
        if self.notifications is not None:
            self.notifications.notify(title, level=level, category=category)
