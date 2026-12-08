"""Live sensor feed from Misty's WebSocket (one connection, several event types).

Keeps only the latest values, in memory:
- IMU yaw (degrees) for turning by an angle,
- speech direction (peak of voiceActivityPolar) with a voice-activity strength,
- the last face seen (bearing / elevation in degrees, label, time),
- time-of-flight ranges and edge (drop-off) readings by sensor position.

Field names were checked on the owner's Misty II (software 2.0.2) on
2026-12-08: IMU "yaw"; SourceTrackDataMessage "voiceActivityPolar" (degreeOfArrivalSpeech
stayed at 90); TimeOfFlight "sensorPosition" / "distanceInMeters" /
"status". Face messages are read defensively ("bearing", "elevation",
"label") because no face was in view during that check.
"""

import json
import threading
import time

from monitoring.error_handler import handle_error

SUBSCRIPTIONS = (
    ("IMU", "MCimu", 200),
    ("SourceTrackDataMessage", "MCdoa", 200),
    ("FaceRecognition", "MCface", 300),
    ("TimeOfFlight", "MCtof", 150),
)


class MistySensorFeed:

    def __init__(self, url, connect=None, clock=None):
        self.url = url
        self._connect = connect
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self.yaw = None
        self.speech = None   # (degree, strength, time)
        self.last_doa = None
        self.face = None     # dict(bearing, elevation, label, time)
        self.tof = {}        # position -> (distance, status, time)
        self.connected = False

    # ------------------------------------------------------------------
    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="MistySensorFeed", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        connect = self._connect
        if connect is None:
            from websockets.sync.client import connect
        while not self._stop.is_set():
            try:
                with connect(self.url, open_timeout=5) as socket:
                    for event_type, name, debounce in SUBSCRIPTIONS:
                        socket.send(json.dumps({"Operation": "subscribe", "Type": event_type,
                                                "DebounceMs": debounce, "EventName": name}))
                    self.connected = True
                    while not self._stop.is_set():
                        try:
                            raw = socket.recv(timeout=1)
                        except TimeoutError:
                            continue
                        self.handle(raw)
            except Exception as exc:
                self.connected = False
                if self._stop.is_set():
                    break
                handle_error("MistySensorFeed", exc)
                self._stop.wait(5)
        self.connected = False

    # ------------------------------------------------------------------
    def handle(self, raw):
        """Parse one WebSocket message (public for tests)."""
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            return
        name, message = data.get("eventName"), data.get("message")
        if not isinstance(message, dict):
            return
        now = self._clock()
        with self._lock:
            if name == "MCimu" and isinstance(message.get("yaw"), (int, float)):
                self.yaw = float(message["yaw"])
            elif name == "MCdoa":
                # degreeOfArrivalSpeech stayed at 90 on the owner's robot, so the
                # direction comes from the peak of voiceActivityPolar (one value per
                # angle step); strength = how far the peak stands above the average,
                # so steady room noise (flat ~20-30) does not count as a voice.
                polar = message.get("voiceActivityPolar") or []
                if polar and all(isinstance(v, (int, float)) for v in polar):
                    peak = max(range(len(polar)), key=polar.__getitem__)
                    degree = peak * 360.0 / len(polar)
                    strength = polar[peak] - sum(polar) / len(polar)
                    self.last_doa = {"polar_degree": round(degree, 1), "strength": round(strength, 1),
                                     "speech_degree": message.get("degreeOfArrivalSpeech")}
                    best = self.speech
                    # keep the strongest recent voice direction (last 6 s)
                    if best is None or now - best[2] > 6 or strength >= best[1]:
                        self.speech = (float(degree), float(strength), now)
            elif name == "MCface":
                bearing = message.get("bearing")
                if isinstance(bearing, (int, float)):
                    elevation = message.get("elevation")
                    self.face = {"bearing": float(bearing),
                                 "elevation": float(elevation) if isinstance(elevation, (int, float)) else 0.0,
                                 "label": str(message.get("label") or "unknown person"), "time": now}
            elif name == "MCtof":
                position, distance = message.get("sensorPosition"), message.get("distanceInMeters")
                if isinstance(position, str) and isinstance(distance, (int, float)):
                    self.tof[position] = (float(distance), message.get("status", 0), now)

    # ------------------------------------------------------------------
    def recent_face(self, max_age=1.5):
        with self._lock:
            face = self.face
        return face if face and self._clock() - face["time"] <= max_age else None

    def recent_speech(self, max_age=8, min_strength=25):
        with self._lock:
            speech = self.speech
        if speech and self._clock() - speech[2] <= max_age and speech[1] >= min_strength:
            return speech[0]
        return None

    def ranges(self, max_age=1.0):
        """Latest distance (m) per range sensor (Center, Left, Right, Back); missing/stale = None."""
        now = self._clock()
        with self._lock:
            fresh = {p: v for p, v in self.tof.items() if now - v[2] <= max_age}
        return {p: (fresh[p][0] if p in fresh and fresh[p][0] > 0 else None)
                for p in ("Center", "Left", "Right", "Back")}

    def clearance(self, direction, max_age=1.0):
        """Same rules as MistyRealRobot.get_clearance, from the live cache."""
        ranges = {"front": ("Center", "Left", "Right"), "back": ("Back",)}.get(direction)
        edges = {"front": ("DownFrontLeft", "DownFrontRight"), "back": ("DownBackLeft", "DownBackRight")}.get(direction)
        if ranges is None:
            return None
        now = self._clock()
        with self._lock:
            fresh = {p: v for p, v in self.tof.items() if now - v[2] <= max_age}
        range_values = [fresh[p] for p in ranges if p in fresh]
        edge_values = [fresh[p] for p in edges if p in fresh]
        if not range_values or not edge_values:
            return None
        if any(status == 0 and distance > 0.06 for distance, status, _ in edge_values):
            return 0.0
        distances = [d for d, _, _ in range_values if d > 0]
        return min(distances) if distances else 1.0
