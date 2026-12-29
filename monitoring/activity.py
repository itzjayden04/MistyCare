"""Live record of everything that goes in and out of AIstyCARE (owner request 2026-12-30).

Two things, both in memory only (bounded, never written to disk, gone after a
restart):

- the ACTIVITY STREAM: one entry for every input (what was heard, typed or
  clicked, sensor and camera readings, AI replies) and every output (speech,
  face, light, head, arms, wheels, AI requests), plus the decisions between;
- THINKING TRACES: for every request or reaction, the steps from input to
  action. They record what the code really did. When DeepSeek returns its own
  reasoning text, that is shown too, marked as the model's words.

Privacy: words spoken before the wake phrase, or by people who are not talking
to the robot, are never put in here; callers record only that something was
heard. Request and reply text is visible to the administrator token only.
"""

import itertools
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone

IN, OUT, THINK = "IN", "OUT", "THINK"
CHANNELS = {
    "voice": "Voice", "typed": "Typed request", "dashboard": "Dashboard", "sensor": "Sensors", "camera": "Camera",
    "ai": "AI", "speech": "Speech", "face": "Face", "light": "Light", "body": "Head and arms", "wheels": "Wheels",
    "microphone": "Microphone", "timeline": "Tasks", "notification": "Notifications", "care": "Care",
    "safety": "Safety", "system": "System",
}
MAX_TEXT = 600


def _short(value, limit=MAX_TEXT):
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


class ActivityLog:

    def __init__(self, capacity=1500, trace_capacity=60, clock=None):
        self._events = deque(maxlen=capacity)
        self._traces = deque(maxlen=trace_capacity)
        self._ids = itertools.count(1)
        self._trace_ids = itertools.count(int(time.time()))  # stays unique after a restart
        self._changed = threading.Condition()
        self._quiet = {}  # (channel, title) -> [last time, repeats not shown]
        self._local = threading.local()
        self._mono = clock or time.monotonic
        self._closed = False
        self.last_id = 0
        self.state = {}    # latest value of every output and sensor, for the live figure
        self.counts = {IN: 0, OUT: 0, THINK: 0}

    # ------------------------------------------------------------------
    # Activity stream
    # ------------------------------------------------------------------

    def record(self, direction, channel, title, detail=None, ok=True, every=0.0, key=None, trace=None):
        """Add one entry. ``every`` = show an entry with the same key at most once per that
        many seconds; the ones in between are counted and shown as "repeated n times"."""
        now, repeats = self._mono(), 0
        with self._changed:
            if every:
                slot = self._quiet.setdefault((channel, key or title), [-1e9, 0])
                if now - slot[0] < every:
                    slot[1] += 1
                    return None
                repeats, slot[0], slot[1] = slot[1], now, 0
            entry = {
                "id": next(self._ids), "time": datetime.now(timezone.utc).isoformat(), "direction": direction,
                "channel": channel, "title": _short(title, 200), "detail": _short(detail) if detail else None,
                "ok": bool(ok), "repeats": repeats, "trace_id": trace or self.current_trace(),
            }
            self._events.append(entry)
            self.last_id = entry["id"]
            self.counts[direction] = self.counts.get(direction, 0) + 1
            self._changed.notify_all()
        return entry

    def set_state(self, **values):
        with self._changed:
            self.state.update(values)

    def since(self, after=0, limit=300):
        with self._changed:
            items = [dict(e) for e in self._events if e["id"] > after]
        return items[-limit:]

    def wait(self, after, timeout):
        """Block until something newer than ``after`` exists (or the timeout passes)."""
        with self._changed:
            if after > self.last_id:  # the program restarted since the caller last asked
                return True
            return self._changed.wait_for(lambda: self._closed or self.last_id > after, timeout)

    def close(self):
        with self._changed:
            self._closed = True
            self._changed.notify_all()

    def reopen(self):
        with self._changed:
            self._closed = False

    def clear(self):
        with self._changed:
            self._events.clear()
            self._traces.clear()
            self._quiet.clear()

    # ------------------------------------------------------------------
    # Thinking traces
    # ------------------------------------------------------------------

    def current_trace(self):
        return getattr(self._local, "trace", None)

    @contextmanager
    def thinking(self, trigger, text=None, source="voice", trace=None, finish=True):
        """Collect the steps of one request on this thread. Nested calls join the outer trace;
        ``trace`` continues an earlier one (e.g. when its planned task finally runs)."""
        outer = self.current_trace()
        if outer is not None and trace is None:
            yield outer
            return
        item = self._find(trace) if trace is not None else None
        if item is None:
            item = {"id": next(self._trace_ids), "started": datetime.now(timezone.utc).isoformat(),
                    "trigger": _short(trigger, 120), "input": _short(text) if text else None, "source": source,
                    "status": "RUNNING", "steps": [], "_mono": self._mono(), "duration_ms": None, "result": None}
            with self._changed:
                self._traces.append(item)
        else:
            item["status"] = "RUNNING"
        self._local.trace = item["id"]
        try:
            yield item["id"]
        except BaseException:
            item["status"] = "FAILED"
            raise
        finally:
            self._local.trace = outer
            if item["status"] == "RUNNING":
                item["status"] = "DONE" if finish else "WAITING"
            item["duration_ms"] = int((self._mono() - item["_mono"]) * 1000)

    @contextmanager
    def joined(self, trace):
        """Use an existing trace on this thread (work handed to a background thread)."""
        outer = self.current_trace()
        self._local.trace = trace
        try:
            yield
        finally:
            self._local.trace = outer

    def _find(self, trace_id):
        with self._changed:
            return next((t for t in self._traces if t["id"] == trace_id), None)

    def step(self, stage, text, detail=None, ok=True, kind="step"):
        """One step of the current trace (ignored when nothing is being traced)."""
        item = self._find(self.current_trace()) if self.current_trace() is not None else None
        if item is None:
            return None
        entry = {"stage": stage, "text": _short(text, 400), "detail": str(detail)[:6000] if detail else None,
                 "ok": bool(ok), "kind": kind, "at_ms": int((self._mono() - item["_mono"]) * 1000)}
        with self._changed:
            if len(item["steps"]) < 60:
                item["steps"].append(entry)
        self.record(THINK, "ai" if stage.startswith("AI") else "system", f"{stage}: {entry['text']}", ok=ok)
        return entry

    def result(self, text):
        item = self._find(self.current_trace()) if self.current_trace() is not None else None
        if item is not None:
            item["result"] = _short(text)

    def traces(self, limit=20):
        with self._changed:
            items = [dict(t, steps=[dict(s) for s in t["steps"]]) for t in reversed(self._traces)]
        for item in items:
            item.pop("_mono", None)
        return items[:limit]


activity = ActivityLog()


# ----------------------------------------------------------------------
# Tapping the robot: every command it receives becomes an output entry
# ----------------------------------------------------------------------

def _describe_wheels(linear, angular):
    if not linear and not angular:
        return "Stop"
    drive = "forward" if linear > 0 else "backward" if linear < 0 else ""
    turn = "left" if angular > 0 else "right" if angular < 0 else ""
    if drive and turn:
        return f"Drive {drive}, curving {turn}"
    return f"Drive {drive}" if drive else f"Turn {turn}"


def tap_robot(robot, log=None):
    """Wrap a robot's output methods so every command is recorded. Behaviour is unchanged."""
    from robot.builtins import ACTIONS, IMAGES, SOUNDS
    log = log or activity
    if robot is None or getattr(robot, "_activity_tapped", False):
        return robot

    def wrap(name, describe):
        original = getattr(robot, name, None)
        if not callable(original):
            return

        def tapped(*args, **kwargs):
            accepted = False
            try:
                result = original(*args, **kwargs)
                accepted = result is True or (name == "record_audio" and bool(result))
                return result
            finally:
                try:
                    describe(accepted, *args, **kwargs)
                except Exception:
                    pass  # recording must never disturb the robot

        tapped.__wrapped__ = original
        setattr(robot, name, tapped)

    def moved(ok, linear, angular):
        log.set_state(wheels={"linear": linear, "angular": angular} if ok else {"linear": 0, "angular": 0})
        title = _describe_wheels(linear, angular)
        log.record(OUT, "wheels", title, f"forward {linear:+.2f}, turn {angular:+.2f}", ok, every=2.0)

    def stopped(ok):
        log.set_state(wheels={"linear": 0, "angular": 0})
        log.record(OUT, "wheels", "Stop", ok=ok, every=2.0)

    def spoke(ok, text, *_):
        log.set_state(speech={"text": _short(text), "at": time.time(), "seconds": max(1.5, len(str(text).split()) / 2.5)})
        log.record(OUT, "speech", "Say", text, ok)

    def quiet(ok):
        log.set_state(speech=None)
        log.record(OUT, "speech", "Stop speaking", ok=ok)

    def lit(ok, red, green, blue):
        log.set_state(light={"rgb": [red, green, blue], "pattern": "SOLID", "period_ms": 0})
        log.record(OUT, "light", f"Light {red}, {green}, {blue}", ok=ok, every=5.0)

    def pulsed(ok, rgb, rgb2, pattern, period_ms):
        log.set_state(light={"rgb": list(rgb), "rgb2": list(rgb2), "pattern": pattern, "period_ms": period_ms})
        log.record(OUT, "light", f"Light {rgb[0]}, {rgb[1]}, {rgb[2]} ({pattern.lower()})", ok=ok, every=5.0)

    def faced(ok, expression):
        if ok:
            log.set_state(expression=str(expression).upper())
        log.record(OUT, "face", f"Face: {str(expression).lower()}", ok=ok, every=5.0)

    def head(ok, pitch, roll, yaw):
        if ok:
            log.set_state(head={"pitch": pitch, "roll": roll, "yaw": yaw})
        log.record(OUT, "body", "Move head", f"up/down {pitch:.0f}°, tilt {roll:.0f}°, turn {yaw:.0f}°", ok, every=1.0)

    def arms(ok, left, right):
        if ok:
            log.set_state(arms={"left": left, "right": right})
        log.record(OUT, "body", "Move arms", f"left {left:.0f}°, right {right:.0f}°", ok, every=1.0)

    def acted(ok, name):
        label, _, _, expression, arm, pose = ACTIONS.get(name, (name, "", 0, None, None, None))
        if ok:
            changes = {"expression": expression} if expression else {}
            if arm:
                changes["arms"] = {"left": max(-29, arm[0]), "right": max(-29, arm[1])}
            if pose:
                changes["head"] = dict(zip(("pitch", "roll", "yaw"), pose))
            log.set_state(**changes)
        log.record(OUT, "body", f"Built-in action: {label}", ok=ok)

    def pictured(ok, name):
        label, _, expression = IMAGES.get(name, (name, "", None))
        if ok and expression:
            log.set_state(expression=expression)
        log.record(OUT, "face", f"Built-in image: {label}", ok=ok)

    def sounded(ok, name):
        log.record(OUT, "speech", f"Built-in sound: {SOUNDS.get(name, (name,))[0]}", ok=ok)

    def voice(ok, speech_rate=None, pitch=None, volume=None):
        log.record(OUT, "speech", "Voice settings", f"rate {speech_rate}, pitch {pitch}, volume {volume}", ok)

    def listened(ok, seconds, *_, **__):
        log.record(IN, "microphone", f"Listened for {seconds} s", None if ok else "The microphone did not answer.",
                   ok, every=30.0)

    for name, describe in (("move", moved), ("stop", stopped), ("speak", spoke), ("stop_speaking", quiet),
                           ("set_led", lit), ("set_led_pattern", pulsed), ("set_expression", faced),
                           ("move_head", head), ("move_arms", arms), ("set_voice", voice),
                           ("record_audio", listened), ("play_action", acted),
                           ("show_image", pictured), ("play_sound", sounded)):
        wrap(name, describe)
    robot._activity_tapped = True
    return robot


SENSOR_TITLES = {
    "imu": "Motion sensor", "microphone_direction": "Voice direction", "camera_faces": "Face seen",
    "distance": "Distance", "touch": "Touch", "bump": "Bumper", "hazard": "Safety stop system",
    "battery": "Battery", "camera_objects": "Object seen",
}


def tap_sensors(sensors, log=None):
    """Record incoming sensor messages: touches and bumps at once, steady streams every few seconds."""
    log = log or activity
    original = getattr(sensors, "handle", None)
    if not callable(original) or getattr(sensors, "_activity_tapped", False):
        return sensors
    from robot.misty_sensors import STREAMS
    import json

    def handle(raw):
        original(raw)
        try:
            data = json.loads(raw)
            stream, m = STREAMS.get(data.get("eventName")), data.get("message")
            if stream is None or not isinstance(m, dict):
                return
            title, detail, every, key, channel = SENSOR_TITLES[stream], None, 5.0, stream, "sensor"
            if stream == "imu":
                detail, every = f"heading {float(m.get('yaw', 0)):.0f}°", 10.0
            elif stream == "microphone_direction":
                doa = sensors.last_doa or {}
                if (doa.get("strength") or 0) < 25:
                    return  # steady room noise, not a voice
                detail = f"a voice from {doa.get('polar_degree')}°"
            elif stream == "distance":
                position = m.get("sensorPosition")
                detail, key = f"{position}: {float(m.get('distanceInMeters', 0)):.2f} m", f"distance:{position}"
            elif stream in ("touch", "bump"):
                if not m.get("isContacted"):
                    return
                detail, every = str(m.get("sensorPosition") or m.get("sensorName")), 0.0
            elif stream == "camera_faces":
                channel, detail = "camera", str(m.get("label") or "unknown person")
                key = f"face:{detail}"
            elif stream == "camera_objects":
                detail = str(m.get("description") or m.get("Description") or m.get("label"))
                channel, key = "camera", f"object:{detail}"
            elif stream == "hazard":
                detail = "wheels stopped by the robot's own safety system" if m.get("driveStopped") else "clear"
                every, key = 2.0, f"hazard:{detail}"
            elif stream == "battery":
                battery = sensors.battery or {}
                detail, every = f"{battery.get('charge_percent')}%" + (", charging" if battery.get("is_charging") else ""), 60.0
            log.record(IN, channel, title, detail, every=every, key=key)
        except Exception:
            pass

    sensors.handle = handle
    sensors._activity_tapped = True
    return sensors
