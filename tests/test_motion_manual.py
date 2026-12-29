# ==========================================
# AISTYCARE - AUTONOMOUS MOVEMENT TEST (OFFLINE)
# Owner request 2026-12-07: DeepSeek-chosen moves, never into obstacles
# ==========================================

import json

from ai.request_builder import AIRequestBuilder
from ai.response_processor import AIResponseProcessor
from ai.system_prompt import SystemPromptManager
from assistant.motion import ACTIONS, MIN_CLEARANCE_M, MotionController
from robot.misty_real import MistyRealRobot
from robot.simulation import MistySimulation


class Robot(MistySimulation):
    def __init__(self):
        super().__init__()
        self.log = []

    def move(self, linear, angular):
        self.log.append(("move", linear, angular))
        return super().move(linear, angular)

    def stop(self):
        self.log.append(("stop",))
        return super().stop()


def run_tests():
    print("TEST: AUTONOMOUS MOVEMENT")
    robot = Robot()
    robot.connect()
    clock = [100.0]
    charging, alert = [False], [False]
    motion = MotionController(robot, charging_provider=lambda: charging[0], alert_provider=lambda: alert[0],
                              sleep=lambda s: None, monotonic=lambda: clock[0])

    # Gestures need no clearance and always end where they started.
    assert motion.perform("nod")["success"] and robot.head == {"pitch": 0.0, "roll": 0.0, "yaw": 0.0}
    assert motion.perform("wave")["success"] and robot.arms == {"left": 90.0, "right": 90.0}
    assert motion.perform("fly_away") == {"success": False, "action": "fly_away", "reason": "unknown action"}

    # Wheel moves: slow, short, always followed by a stop.
    robot.log.clear()
    assert motion.perform("come_closer")["success"]
    assert robot.log[0][0] == "move" and robot.log[-1] == ("stop",) and robot.moving is False
    assert all(abs(v) <= 1 for e in robot.log if e[0] == "move" for v in e[1:])

    # Cooldown between wheel moves; gestures are not limited.
    assert motion.perform("turn_left")["reason"] == "moved too recently"
    assert motion.perform("shrug")["success"]
    clock[0] += 11

    # Obstacles block driving in that direction only.
    robot.clearance = {"front": MIN_CLEARANCE_M - 0.1, "back": 2.0}
    assert motion.perform("come_closer")["reason"].startswith("obstacle")
    assert motion.perform("turn_right")["reason"].startswith("obstacle")  # turning needs front space too
    assert motion.perform("back_up")["success"]
    clock[0] += 11
    robot.clearance = {"front": None, "back": None}
    assert motion.perform("come_closer")["reason"] == "no front distance reading"  # unknown = no drive
    robot.clearance = {"front": 2.0, "back": 2.0}

    # Never while charging, during an alert, or when switched off.
    charging[0] = True
    assert motion.perform("dance")["reason"] == "Aisty is on its charger"
    charging[0], alert[0] = False, True
    assert motion.perform("dance")["reason"] == "a safety alert is active"
    alert[0] = False
    motion.set_enabled(False)
    assert motion.perform("dance")["reason"] == "autonomous movement is switched off"
    assert "dance" not in motion.prompt_guidance() and "nod" in motion.prompt_guidance()
    motion.set_enabled(True)
    assert motion.perform("dance")["success"] and robot.log[-1] == ("stop",)
    print("Safety checks passed.")

    # DeepSeek's tag is parsed, removed from speech, and never spoken.
    processed = AIResponseProcessor().process({"success": True, "response": "Hello there! [action: wave]",
                                               "finish_reason": "stop"})
    assert processed["action"] == "wave" and processed["response"] == "Hello there!"
    assert "action" not in processed["speech_text"].lower()
    none = AIResponseProcessor().process({"success": True, "response": "Just words."})
    assert none["action"] is None
    built = AIRequestBuilder(SystemPromptManager()).build_request(
        "Hi", {"success": True, "action_guidance": motion.prompt_guidance()})
    assert "[action: nod]" in built["request"]["messages"][0]["content"]
    print("AI tag passed.")

    # Real adapter reads Aisty's time-of-flight sensors over the WebSocket.
    class Socket:
        def __init__(self, messages):
            self.messages, self.sent = list(messages), []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send(self, data):
            self.sent.append(json.loads(data))

        def recv(self, timeout=None):
            if not self.messages:
                raise TimeoutError()
            return self.messages.pop(0)

    real = MistyRealRobot("10.0.0.5", session=object())
    real.connected = True
    tof = lambda pos, d, status=0: json.dumps({"message": {"sensorPosition": pos, "distanceInMeters": d, "status": status}})  # noqa: E731
    floor = [tof("DownFrontLeft", 0.024), tof("DownFrontRight", 0.025)]
    socket = Socket(["registered", tof("Center", 1.2), tof("Left", 0.8), tof("Right", 0.9)] + floor)
    assert real.get_clearance("front", timeout=1, connect=lambda url, open_timeout=None: socket) == 0.8
    assert socket.sent[0]["Type"] == "TimeOfFlight"
    # Weak readings (status 102 = signal too weak) are not a target: open space on the
    # real robot jumped between 0.05 and 0.4 m with status 102 (2026-12-09), and Aisty
    # never moved. They only count when very close; valid readings always count.
    open_space = Socket([tof("Center", 0.267, 102), tof("Left", 0.316, 102), tof("Right", 0.277, 102)] + floor)
    assert real.get_clearance("front", timeout=1, connect=lambda url, open_timeout=None: open_space) == 1.0
    touching = Socket([tof("Center", 0.08, 102), tof("Left", 0.3, 102), tof("Right", 0.3, 102)] + floor)
    assert real.get_clearance("front", timeout=1, connect=lambda url, open_timeout=None: touching) == 0.08
    mixed = Socket([tof("Center", 0.5), tof("Left", 0.2, 102), tof("Right", 0.9, 102)] + floor)
    assert real.get_clearance("front", timeout=1, connect=lambda url, open_timeout=None: mixed) == 0.5
    near = Socket([tof("Back", 0.186), tof("DownBackLeft", 0.03), tof("DownBackRight", 0.03)])
    assert real.get_clearance("back", timeout=1, connect=lambda url, open_timeout=None: near) == 0.186
    # Drop-off under the front edge sensors -> 0 (never drive forward).
    cliff = Socket([tof("Center", 1.5), tof("Left", 1.5), tof("Right", 1.5),
                    tof("DownFrontLeft", 0.30), tof("DownFrontRight", 0.025)])
    assert real.get_clearance("front", timeout=1, connect=lambda url, open_timeout=None: cliff) == 0.0
    # Edge sensors silent -> unknown -> no drive.
    no_edge = Socket([tof("Center", 1.5), tof("Left", 1.5), tof("Right", 1.5)])
    assert real.get_clearance("front", timeout=0.3, connect=lambda url, open_timeout=None: no_edge) is None
    back = Socket([tof("Back", 0.3), tof("DownBackLeft", 0.02), tof("DownBackRight", 0.02)])
    assert real.get_clearance("back", timeout=1, connect=lambda url, open_timeout=None: back) == 0.3
    empty = Socket([])
    assert real.get_clearance("front", timeout=0.2, connect=lambda url, open_timeout=None: empty) is None
    print("Distance sensors passed.")

    assert set(ACTIONS) >= {"nod", "wave", "turn_left", "come_closer", "back_up", "dance", "curve_left", "curve_right"}

    # Curves and the speed setting (owner request 2026-12-08).
    robot2 = Robot()
    robot2.connect()
    fast = MotionController(robot2, sleep=lambda s: None, speed=1.0)
    real_clearance = robot2.get_clearance
    assert fast.perform("curve_left")["success"]
    assert robot2.log[0] == ("move", 1.0, 0.6)  # forward and turning together = a curve
    fast.set_speed(0.4)
    robot2.log.clear()
    assert fast.perform("curve_right", requested=True)["success"]
    assert robot2.log[0] == ("move", 0.4, -0.24)
    # Patrol mode off: Aisty won't choose wheel moves itself, but does what it's asked.
    fast.set_enabled(False)
    assert fast.perform("come_closer")["reason"] == "autonomous movement is switched off"
    assert fast.perform("come_closer", requested=True)["success"]
    assert fast.perform("come_closer", requested=True)["success"]  # no cool-down when asked
    robot2.get_clearance = lambda direction: 0.2
    assert fast.perform("come_closer", requested=True)["reason"].startswith("obstacle")  # sensors still apply
    robot2.get_clearance = real_clearance
    assert "Patrol mode is off" in MotionController.explain("autonomous movement is switched off")
    assert fast.get_status()["patrol_mode"] is False and fast.get_status()["speed"] == 0.4
    print("Curves, speed and patrol switch passed.")

    # Direct movement commands and spoken reasons when Aisty refuses.
    from assistant import intents
    for said, move in (("move forward", "come_closer"), ("go closer aisty", "come_closer"),
                       ("aisty move backward", "back_up"), ("turn left please", "turn_left")):
        assert intents.parse(said)["payload"] == {"type": "MOVE", "action": move}, said
    assert "29 centimetres in front of me" in MotionController.explain("obstacle 0.29 m front")
    assert "drop-off" in MotionController.explain("obstacle 0.00 m front")
    assert "charger" in MotionController.explain("Aisty is on its charger")
    print("ALL AUTONOMOUS MOVEMENT TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
