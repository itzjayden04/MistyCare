"""Live sensor feed from Misty's WebSocket (one connection, several event types).

Keeps only the latest values, in memory:
- IMU yaw (degrees) for turning by an angle,
- speech direction (peak of voiceActivityPolar) with a voice-activity strength,
- the last face seen (bearing / elevation in degrees, label, time),
- time-of-flight ranges and edge (drop-off) readings by sensor position,
- touch sensors on the head and chin, bump sensors on the base corners,
  Misty's own hazard state and battery charge (owner request 2026-12-08:
  every sensor always on).

Touch and bump events are also passed to callbacks (``on_touch``,
``on_bump``) so Misty can react straight away.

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
    ("TouchSensor", "MCtouch", 50),
    ("BumpSensor", "MCbump", 50),
    ("HazardNotification", "MChazard", 0),
    ("BatteryCharge", "MCbattery", 10000),
    ("ObjectDetection", "MCobject", 250),
)

STREAMS = {"MCimu": "imu", "MCdoa": "microphone_direction", "MCface": "camera_faces", "MCtof": "distance",
           "MCtouch": "touch", "MCbump": "bump", "MChazard": "hazard", "MCbattery": "battery",
           "MCobject": "camera_objects"}
OBJECT_MEMORY_S = 30  # things Misty saw in the last 30 s count as "in view"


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
        self.touch = {}      # position -> (is_contacted, time)
        self.bump = {}       # sensor name -> (is_contacted, time)
        self.hazard = None   # latest HazardNotification summary
        self.battery = None  # latest BatteryCharge summary
        self.last_event = {}  # stream -> time of the last message
        self.on_touch = None  # callback(position)
        self.on_bump = None   # callback(sensor_name)
        self.on_connect = None  # callback() after every (re)connect: re-arm Misty's detectors
        self.objects = {}     # label -> dict(confidence, bearing, elevation, time, count)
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
                    if self.on_connect is not None:
                        try:
                            self.on_connect()
                        except Exception as exc:
                            handle_error("MistySensorFeed.OnConnect", exc)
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
        callback = None
        with self._lock:
            if name in STREAMS:
                self.last_event[STREAMS[name]] = now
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
            elif name == "MCtouch":
                position = message.get("sensorPosition") or message.get("sensorName")
                contacted = bool(message.get("isContacted"))
                if isinstance(position, str):
                    self.touch[position] = (contacted, now)
                    if contacted and self.on_touch is not None:
                        callback = (self.on_touch, position)
            elif name == "MCbump":
                sensor = message.get("sensorName") or message.get("sensorPosition")
                contacted = bool(message.get("isContacted"))
                if isinstance(sensor, str):
                    self.bump[sensor] = (contacted, now)
                    if contacted and self.on_bump is not None:
                        callback = (self.on_bump, sensor)
            elif name == "MChazard":
                self.hazard = {"drive_stopped": bool(message.get("driveStopped")),
                               "bump": [b.get("sensorName") for b in message.get("bumpSensorsHazardState") or []
                                        if isinstance(b, dict) and b.get("inHazard")],
                               "distance": [t.get("sensorName") for t in message.get("timeOfFlightSensorsHazardState") or []
                                            if isinstance(t, dict) and t.get("inHazard")],
                               "time": now}
            elif name == "MCobject":
                label = message.get("description") or message.get("Description") or message.get("label")
                confidence = message.get("confidence", message.get("Confidence"))
                if isinstance(label, str) and label:
                    label = label.strip().lower()
                    previous = self.objects.get(label)
                    bearing = message.get("bearing", message.get("Bearing"))
                    elevation = message.get("elevation", message.get("Elevation"))
                    self.objects[label] = {
                        "confidence": round(float(confidence), 2) if isinstance(confidence, (int, float)) else None,
                        "bearing": float(bearing) if isinstance(bearing, (int, float)) else None,
                        "elevation": float(elevation) if isinstance(elevation, (int, float)) else None,
                        "time": now, "first_seen": previous["first_seen"] if previous and now - previous["time"] <= OBJECT_MEMORY_S else now}
            elif name == "MCbattery":
                percent = message.get("chargePercent")
                self.battery = {"charge_percent": round(percent * 100) if isinstance(percent, (int, float)) and percent <= 1
                                else percent, "is_charging": bool(message.get("isCharging")), "time": now}
        if callback is not None:  # outside the lock: the reaction may take a moment
            try:
                callback[0](callback[1])
            except Exception as exc:
                handle_error("MistySensorFeed.Callback", exc)

    # ------------------------------------------------------------------
    def health(self, max_age=30):
        """Which sensor streams reported recently (for the dashboard)."""
        now = self._clock()
        with self._lock:
            seen = dict(self.last_event)
        return {"connected": self.connected,
                "streams": {stream: (round(now - seen[stream], 1) if stream in seen else None)
                            for stream in STREAMS.values()},
                "live": sorted(s for s, t in seen.items() if now - t <= max_age)}

    def recent_face(self, max_age=1.5):
        with self._lock:
            face = self.face
        return face if face and self._clock() - face["time"] <= max_age else None

    def recent_objects(self, max_age=OBJECT_MEMORY_S):
        """Things Misty's camera recognised recently: {label: details}, newest first."""
        now = self._clock()
        with self._lock:
            items = {k: dict(v, age=round(now - v["time"], 1)) for k, v in self.objects.items()
                     if now - v["time"] <= max_age}
        return dict(sorted(items.items(), key=lambda kv: kv[1]["age"]))

    def recent_person(self, max_age=2.0):
        """A person seen by the object detector (works from behind / far away, unlike faces)."""
        return self.recent_objects(max_age).get("person")

    def recent_speech(self, max_age=8, min_strength=25):
        with self._lock:
            speech = self.speech
        if speech and self._clock() - speech[2] <= max_age and speech[1] >= min_strength:
            return speech[0]
        return None

    # Misty only sends a distance sensor's reading every ~1-2 s when nothing changes
    # (live check 2026-12-09: Center 5, Left 3 readings in 6 s), so 1 s was too strict
    # and Misty often said it couldn't read its distance sensors.
    DISTANCE_MAX_AGE_S = 2.5

    def ranges(self, max_age=DISTANCE_MAX_AGE_S):
        """Latest distance (m) per range sensor (Center, Left, Right, Back); missing/stale = None."""
        now = self._clock()
        with self._lock:
            fresh = {p: v for p, v in self.tof.items() if now - v[2] <= max_age}
        from robot.misty_real import MistyRealRobot
        return {p: (MistyRealRobot.range_distance([fresh[p][:2]]) if p in fresh else None)
                for p in ("Center", "Left", "Right", "Back")}

    def clearance(self, direction, max_age=DISTANCE_MAX_AGE_S):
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
        from robot.misty_real import MistyRealRobot
        return MistyRealRobot.range_distance([(d, status) for d, status, _ in range_values])
