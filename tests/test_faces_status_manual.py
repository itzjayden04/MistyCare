# ==========================================
# AISTYCARE - LEDS, FACES AND SPOKEN STATUS TEST (OFFLINE)
# Owner requests 2026-12-07 (LED scheme, face recognition, read-aloud status)
# ==========================================

import json

from assistant import led_scheme
from assistant.announcer import Announcer
from assistant.faces import FaceService
from assistant.notifications import NotificationCenter
from assistant.reactions import REACTIONS, ReactionEngine
from robot.misty_real import MistyRealRobot
from robot.simulation import MistySimulation
from speech import SpeechOutputService


class FaceRobot(MistySimulation):
    def __init__(self):
        super().__init__()
        self.faces = ["Hassan"]
        self.learns = True
        self.calls = []

    def known_faces(self):
        return list(self.faces)

    def start_face_training(self, name):
        self.calls.append(("train", name))
        if self.learns:
            self.faces.append(name)
        return True

    def cancel_face_training(self):
        self.calls.append(("cancel",))
        return True

    def forget_face(self, name):
        self.faces.remove(name)
        return True

    def set_face_recognition(self, enabled):
        self.calls.append(("recognition", enabled))
        return True

    pubsub_url = "ws://robot/pubsub"


class Pipeline:
    def __init__(self):
        self.ingested = []

    def ingest(self, kind, confidence, source, zone=None):
        self.ingested.append((kind, source))
        return {"decision": "RECORDED"}


class Socket:
    def __init__(self, messages, service):
        self.messages, self.sent, self.service = list(messages), [], service

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send(self, data):
        self.sent.append(json.loads(data))

    def recv(self, timeout=None):
        if not self.messages:
            self.service._stop.set()
            raise TimeoutError()
        return self.messages.pop(0)


def run_tests():
    print("TEST: LEDS, FACES AND SPOKEN STATUS")

    # ---------- LED scheme ----------
    legend = led_scheme.legend()
    colours = {tuple(l["rgb"]) for l in legend["mistycare"]}
    assert (40, 40, 40) not in colours  # no dim white
    assert all(not (r == g == b and r > 0) for r, g, b in colours)  # no white/grey at all
    assert len(legend["native"]) == 9
    sim = MistySimulation()
    sim.connect()
    assert led_scheme.apply(sim, "ALERT") and sim.led_pattern == "BLINK"
    assert led_scheme.apply(sim, "WORKING") and sim.led_color == {"red": 0, "green": 200, "blue": 60}
    print("LED scheme passed.")

    # ---------- Real adapter: LED animation, new faces, face API calls ----------
    class Session:
        def __init__(self):
            self.calls = []

        def request(self, method, url, json=None, timeout=None):
            path = url.split(":80", 1)[1]
            self.calls.append((method, path, json))

            class R:
                status_code = 200

                def raise_for_status(self):
                    pass

                def json(self_inner):
                    if path == "/api/device":
                        return {"result": {"robotVersion": "x"}}
                    if path == "/api/faces":
                        return {"result": ["Sakinah", "Hassan"]}
                    return {"result": True, "status": "Success"}
            return R()

    session = Session()
    real = MistyRealRobot("10.0.0.5", session=session)
    real.connect()
    assert real.set_led_pattern((255, 0, 0), (40, 0, 0), "BLINK", 400)
    assert session.calls[-1] == ("POST", "/api/led/transition", {"Red": 255, "Green": 0, "Blue": 0, "Red2": 40, "Green2": 0,
                                                                  "Blue2": 0, "TransitionType": "Blink", "TimeMs": 400})
    assert real.set_expression("PANIC") and session.calls[-1][2] == {"FileName": "e_Terror.jpg"}
    assert real.known_faces() == ["Sakinah", "Hassan"]
    assert real.start_face_training("Ali") and session.calls[-1] == ("POST", "/api/faces/training/start", {"FaceId": "Ali"})
    assert real.forget_face("Mei Ling") and session.calls[-1][1] == "/api/faces?FaceId=Mei%20Ling"
    assert real.set_face_recognition(True) and session.calls[-1][1] == "/api/faces/recognition/start"
    assert real.pubsub_url == "ws://10.0.0.5:80/pubsub"
    assert real.move_head(-90, 0, 0) and session.calls[-1][2]["Pitch"] == -25  # clamped to safe range
    print("Real adapter passed.")

    # ---------- Reactions: panic for falls; charging keeps the orange light ----------
    for moment in ("PANIC", "WORRIED", "SAD", "CELEBRATE", "GREET_FRIEND"):
        assert moment in REACTIONS
    robot = MistySimulation()
    robot.connect()
    engine = ReactionEngine(robot, charging_provider=lambda: True)
    robot.led_color = {"red": 1, "green": 2, "blue": 3}
    engine.react("IDLE")
    assert robot.led_color == {"red": 120, "green": 0, "blue": 255}  # purple shows even on the charger (owner request)
    engine.react("PANIC")
    assert robot.expression == "PANIC" and robot.arms == {"left": -29.0, "right": -29.0}
    print("Reactions passed.")

    # ---------- Announcer + notifications ----------
    speech = SpeechOutputService(robot)
    speech.initialize()
    said = []
    original = speech.speak
    speech.speak = lambda text: (said.append(text), original(text))[1]
    announcer = Announcer(speech, ReactionEngine(robot), sleep=lambda s: None)
    notes = NotificationCenter()
    notes.announcer = announcer
    notes.notify("Quiet info only.")
    assert said == []
    notes.notify("Fall!", level="CRITICAL", speak="Fall detected! Someone please help!", moment="PANIC")
    assert said == ["Fall detected! Someone please help!"] and robot.expression == "PANIC"  # immediate
    assert announcer.announce("Fall detected! Someone please help!") is False  # no repeat within 2 minutes
    notes.notify("Backup done.", level="SUCCESS", speak="Backup complete.")
    announcer.drain()
    assert said[-1] == "Backup complete." and notes.list()[0]["spoken"] is True
    print("Spoken status passed.")

    # ---------- Faces: training success, failure, consent, recognition ----------
    face_robot = FaceRobot()
    face_robot.connect()
    pipeline = Pipeline()
    notes2 = NotificationCenter()
    notes2.announcer = Announcer(speech, None, sleep=lambda s: None)
    faces = FaceService(face_robot, notifications=notes2, detection_pipeline=pipeline, sleep=lambda s: None)
    assert faces.train("Ali", consent_confirmed=False)["success"] is False
    assert faces.train("<script>", consent_confirmed=True)["success"] is False
    assert faces.train("hassan", consent_confirmed=True)["success"] is False  # already known
    assert faces.train("Ali", consent_confirmed=True)["success"]
    import time
    deadline = time.time() + 3
    while faces.training and time.time() < deadline:
        time.sleep(0.05)
    notes2.announcer.drain()
    titles = [n["title"] for n in notes2.list()]
    assert "Face training successful: Ali." in titles
    assert any("Face training successful" in s for s in said)

    face_robot.learns = False
    assert faces.train("Mei", consent_confirmed=True)["success"]
    deadline = time.time() + 3
    while faces.training and time.time() < deadline:
        time.sleep(0.05)
    notes2.announcer.drain()
    assert "Face training failed for Mei." in [n["title"] for n in notes2.list()]
    assert ("cancel",) in face_robot.calls
    assert faces.list_faces()["faces"] == ["Ali", "Hassan"]
    assert faces.forget("Ali")["success"] and faces.list_faces()["faces"] == ["Hassan"]

    assert faces.handle_face("Hassan")["decision"] == "GREETED"
    assert faces.handle_face("Hassan") is None  # greeted recently
    faces.handle_face("unknown person")
    assert pipeline.ingested == [("UNRECOGNIZED_PERSON", "MISTY_FACE_RECOGNITION")]

    # WebSocket listener parses Aisty's events and subscribes correctly.
    messages = ["Registration Status: API event registered.",
                json.dumps({"eventName": "MistyCareFaces", "message": {"label": "Sakinah", "distance": 0.4}}),
                json.dumps({"eventName": "MistyCareFaces", "message": {"label": "unknown person"}})]
    holder = {}

    def connect(url, open_timeout=None):
        holder["socket"] = Socket(messages, faces)
        return holder["socket"]

    faces._last_seen.clear()
    pipeline.ingested.clear()
    faces._connect = connect
    faces._stop.clear()
    faces._listen()
    assert holder["socket"].sent[0]["Type"] == "FaceRecognition"
    assert faces.last_event == {"type": "UNKNOWN"} and pipeline.ingested
    assert any(n["title"] == "Recognised Sakinah." for n in notes2.list())

    # Camera always on (owner request 2026-12-08): quiet start, restarted after training.
    faces._stop.set()
    said_before = len(said)
    face_robot.calls.clear()
    assert faces.set_recognition(True, announce=False)["enabled"] is True
    faces._stop.set()  # stop the background listener started above
    notes2.announcer.drain()
    note = next(n for n in notes2.list() if n["title"] == "Face recognition is on.")
    assert not note.get("spoken") and "Face recognition is on." not in said[said_before:]
    assert ("recognition", True) in face_robot.calls
    face_robot.calls.clear()
    face_robot.learns = True
    assert faces.train("Zara", consent_confirmed=True)["success"]
    deadline = time.time() + 3
    while faces.training and time.time() < deadline:
        time.sleep(0.05)
    assert face_robot.calls[-1] == ("recognition", True)  # camera back on after training
    assert real.set_face_detection(True) and session.calls[-1][1] == "/api/faces/detection/start"

    sim_faces = FaceService(MistySimulation())
    assert sim_faces.list_faces()["success"] is False  # needs the real robot
    print("Faces passed.")

    print("ALL LED, FACE AND SPOKEN STATUS TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
