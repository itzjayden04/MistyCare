# ==========================================
# MISTYCARE - PET-LIKE BEHAVIOUR TEST (OFFLINE)
# Owner request 2026-12-08: turn to the voice, look at people, come/follow/handshake
# ==========================================

import json

from assistant import intents
from assistant.motion import MotionController
from assistant.pet_behaviour import PetBehaviour, SimulatedSensors, wrap
from robot.misty_sensors import MistySensorFeed
from robot.simulation import MistySimulation


class Robot(MistySimulation):
    """Simulated Misty whose IMU yaw follows the turn commands."""

    def __init__(self, sensors):
        super().__init__()
        self.sensors = sensors
        self.log = []

    def move(self, linear, angular):
        self.log.append(("move", linear, angular))
        self.sensors.yaw = (self.sensors.yaw + 25 * angular / 0.8) % 360  # ~25 deg per step
        return super().move(linear, angular)

    def stop(self):
        self.log.append(("stop",))
        return super().stop()

    def move_head(self, pitch, roll, yaw):
        self.log.append(("head", round(pitch), round(roll), round(yaw)))
        return super().move_head(pitch, roll, yaw)

    def move_arms(self, left, right):
        self.log.append(("arms", left, right))
        return super().move_arms(left, right)


def make(clock=None):
    sensors = SimulatedSensors()
    robot = Robot(sensors)
    robot.connect()
    charging, alert = [False], [False]
    motion = MotionController(robot, charging_provider=lambda: charging[0], alert_provider=lambda: alert[0],
                              sleep=lambda s: None)
    clock = clock or [0.0]

    def sleep(seconds):
        clock[0] += seconds

    said = []
    pet = PetBehaviour(robot, sensors, motion=motion, say=said.append, sleep=sleep,
                       monotonic=lambda: clock[0])
    return pet, robot, sensors, charging, alert, said, clock


def run_tests():
    print("TEST: PET-LIKE BEHAVIOUR")
    assert wrap(270) == -90 and wrap(-190) == 170 and wrap(90) == 90

    # 1. Turn to the voice: small angle = head only, big angle = whole body (IMU closed loop).
    pet, robot, sensors, *_ = make()
    sensors.speech = 90 + 20  # 20 deg to the left of front (front = 90)
    assert pet.turn_to_voice() and not any(e[0] == "move" for e in robot.log)
    assert robot.log[-1] == ("head", -5, 0, 20)
    robot.log.clear()
    sensors.speech = 90 - 100  # 100 deg to the right
    assert pet.turn_to_voice()
    moves = [e for e in robot.log if e[0] == "move"]
    assert moves and all(e[1] == 0.0 and e[2] < 0 for e in moves), moves  # turned right, no driving
    assert robot.log[-1] == ("head", -5, 0, 0) and robot.moving is False
    assert abs(wrap(sensors.yaw - 0)) >= 90
    print("Turn to voice passed.")

    # Boxed in (front 0.2 m): no body turn, head only, and Misty says why in the log.
    pet, robot, sensors, *_ = make()
    sensors.front = 0.2
    sensors.speech = 90 + 150
    assert pet.turn_to_voice() is False and not any(e[0] == "move" for e in robot.log)
    assert "could not turn safely" in pet.log[-1]
    # No voice heard -> nothing happens.
    sensors.speech = None
    assert pet.turn_to_voice() is False

    # 2. Look at the person: head follows the face bearing.
    pet, robot, sensors, *_ = make()
    sensors.face = {"bearing": 10.0, "elevation": 4.0, "label": "unknown person", "time": 0}
    assert pet.look_at_person() and pet.head_yaw == 6.0 and pet.head_pitch == -7.0
    assert pet.idle_tick(awake=True) == "tracking"
    sensors.face = None
    assert pet.look_at_person() is False
    print("Head tracking passed.")

    # 3. Come here: steps forward until about 0.75 m, always ending stopped.
    pet, robot, sensors, *_ = make()
    distances = iter([2.0, 1.6, 1.2, 0.74])
    original = sensors.clearance
    sensors.clearance = lambda direction, max_age=1.0: next(distances, 0.74) if direction == "front" else 2.0
    result = pet.approach()
    assert result["success"] and result["reason"] == "arrived" and result["steps"] == 3, result
    assert robot.log[-1] == ("stop",) and robot.moving is False and pet.mode == "IDLE"
    sensors.clearance = original
    # Drop-off ahead -> never drives.
    pet, robot, sensors, *_ = make()
    sensors.front = 0.0
    result = pet.approach()
    assert not result["success"] and result["reason"] == "drop-off ahead"
    assert not any(e[0] == "move" and e[1] > 0 for e in robot.log)
    # No sensor data -> never drives.
    sensors.front = None
    assert pet.check("approach") == "I can't read my distance sensors right now"
    print("Come here passed.")

    # 4. Safety: charging, alert, movement off, already busy.
    pet, robot, sensors, charging, alert, *_ = make()
    charging[0] = True
    assert pet.check("follow") == "Misty is on its charger"
    assert pet.approach() == {"success": False, "reason": "Misty is on its charger"}
    charging[0] = False
    alert[0] = True
    assert pet.check("approach") == "a safety alert is active"
    alert[0] = False
    pet.motion.set_enabled(False)
    assert pet.check("follow") == "autonomous movement is switched off"
    pet.motion.set_enabled(True)
    pet.mode = "FOLLOW"
    assert pet.check("approach") == "I'm already busy moving"
    pet.mode = "IDLE"
    assert pet.check("jump") == "I don't know that one"
    # DeepSeek may pick face_person / approach / handshake itself, never "follow".
    pet.motion.set_enabled(True)
    names = [n for n, _ in pet.prompt_actions()]
    assert names == ["face_person", "approach", "handshake"]
    guidance = pet.motion.prompt_guidance(pet.prompt_actions())
    assert "approach (roll over to the person" in guidance and "follow" not in guidance
    pet.motion.set_enabled(False)
    assert [n for n, _ in pet.prompt_actions()] == ["handshake"]  # no wheels when movement is off
    pet.motion.set_enabled(True)
    pet.enabled = False
    assert pet.prompt_actions() == []
    pet.enabled = True
    print("Safety checks passed.")

    # 5. Follow me: turns to the face, steps forward when far, gives up when the person is lost.
    pet, robot, sensors, _, _, said, clock = make()
    sensors.face = {"bearing": 0.0, "elevation": 0.0, "label": "unknown person", "time": 0}
    sensors.front = 1.5
    steps = []

    def drive_then_lose(direction, max_age=1.0):
        if direction != "front":
            return 2.0
        steps.append(1)
        if len(steps) >= 3:
            sensors.face = None  # the person walked out of view
        return 1.5

    sensors.clearance = drive_then_lose
    result = pet.follow(max_seconds=120)
    assert result == {"success": True, "reason": "lost"}, result
    assert said[-1] == "I lost you. I'll wait here."
    assert sum(1 for e in robot.log if e[0] == "move" and e[1] > 0) >= 2
    assert robot.log[-1] == ("stop",) and pet.mode == "IDLE"
    # A face far to the side makes Misty turn its body first.
    pet, robot, sensors, *_ = make()
    sensors.face = {"bearing": 40.0, "elevation": 0.0, "label": "unknown person", "time": 0}
    pet.head_yaw = 20.0
    pet._cancel.clear()
    pet.mode = "FOLLOW"
    assert pet.face_person() and any(e[0] == "move" and e[2] > 0 for e in robot.log)
    # "Stop" cancels following at once.
    pet, robot, sensors, *_ = make()
    pet.cancel()
    assert pet.mode == "IDLE" and robot.log[-1] == ("stop",)
    print("Follow me passed.")

    # 6. Handshake: right arm forward, then back down.
    pet, robot, sensors, _, _, said, _ = make()
    assert pet.run("handshake")["success"]
    arms = [e for e in robot.log if e[0] == "arms"]
    assert arms == [("arms", 90, 0), ("arms", 90, 90)] and "Nice to meet you" in said[-1]
    print("Handshake passed.")

    # 7. Idle life when awake and nobody in view; sleepy nod when resting; quiet while moving.
    rng_values = iter([20.0, 0.0])

    class Rng:
        def uniform(self, a, b):
            return next(rng_values, a)

        def choice(self, options):
            return options[0]

    pet, robot, sensors, *_ = make()
    pet._rng = Rng()
    assert pet.idle_tick(awake=True) == "glance"
    assert pet.idle_tick(awake=True) is None  # next idle action only after 15-35 s
    sensors.speech = 90 + 45
    pet._next_idle = 0
    assert pet.idle_tick(awake=True) == "looked at voice" and pet.head_yaw == 45
    pet._next_idle = 0
    assert pet.idle_tick(awake=False) == "sleepy"
    pet.mode = "FOLLOW"
    assert pet.idle_tick(awake=True) is None
    pet.mode, pet.enabled = "IDLE", False
    assert pet.idle_tick(awake=True) is None
    print("Idle behaviour passed.")

    # 8. Voice commands.
    for said_text, behaviour in (("follow me", "follow"), ("misty come with me", "follow"),
                                 ("shake my hand", "handshake"), ("can you give me your hand", "handshake"),
                                 ("look at me misty", "face_person"), ("come here misty", "approach"),
                                 ("come to me", "approach")):
        parsed = intents.parse(said_text)
        assert parsed["payload"] == {"type": "PET", "behaviour": behaviour}, (said_text, parsed)
    for said_text in ("stay", "misty stay there", "stop following", "stop"):
        assert intents.parse(said_text) == {"action": "CONTROL", "control": "CANCEL_CURRENT"}, said_text
    assert intents.parse("I want to stay home today")["kind"] == "CONVERSATION"
    print("Voice commands passed.")

    # 9. Live sensor feed parsing (message shapes seen on the owner's Misty).
    clock = [10.0]
    feed = MistySensorFeed("ws://misty/pubsub", clock=lambda: clock[0])
    feed.handle(json.dumps({"eventName": "MCimu", "message": {"yaw": 177.7, "pitch": 0.1}}))
    assert feed.yaw == 177.7
    polar = [20] * 360
    polar[300] = 75  # a voice at 300 deg over steady room noise
    feed.handle(json.dumps({"eventName": "MCdoa", "message": {"degreeOfArrivalSpeech": 90,
                                                               "voiceActivityPolar": polar}}))
    assert feed.recent_speech() == 300.0
    flat = [25] * 360  # room noise only: not a voice
    clock[0] = 20.0
    feed.handle(json.dumps({"eventName": "MCdoa", "message": {"degreeOfArrivalSpeech": 90,
                                                               "voiceActivityPolar": flat}}))
    assert feed.recent_speech() is None
    feed.handle(json.dumps({"eventName": "MCface", "message": "Registration Status: API event registered."}))
    feed.handle(json.dumps({"eventName": "MCface", "message": {"bearing": -7, "elevation": 3, "label": "Jay"}}))
    assert feed.recent_face()["bearing"] == -7.0 and feed.recent_face()["label"] == "Jay"
    clock[0] = 25.0
    assert feed.recent_face() is None  # stale

    def tof(position, distance, status=0):
        feed.handle(json.dumps({"eventName": "MCtof", "message": {
            "sensorPosition": position, "distanceInMeters": distance, "status": status}}))

    for position, distance, status in (("Center", 0.85, 102), ("Left", 1.2, 0), ("Right", 0.9, 102),
                                       ("DownFrontLeft", 0.02, 0), ("DownFrontRight", 0.03, 0)):
        tof(position, distance, status)
    assert feed.clearance("front") == 0.85
    tof("DownFrontLeft", 0.3)  # drop-off
    assert feed.clearance("front") == 0.0
    assert feed.clearance("back") is None  # back sensors silent: unknown
    clock[0] = 30.0
    assert feed.clearance("front") is None  # readings too old
    feed.handle("not json")
    print("Sensor feed passed.")
    print("ALL PET BEHAVIOUR TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
