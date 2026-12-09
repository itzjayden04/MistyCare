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

    # Touching something in front (4 cm): no body turn, head only, and Misty says why in the log.
    pet, robot, sensors, *_ = make()
    sensors.front = 0.04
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
    pet.motion.set_enabled(False)  # patrol mode off: asked-for moves still work, self-chosen ones don't
    assert pet.check("follow") is None
    assert pet.check("approach", requested=False) == "autonomous movement is switched off"
    pet.motion.set_enabled(True)
    pet.mode = "FOLLOW"
    assert pet.check("approach") == "I'm already busy moving"
    pet.mode = "IDLE"
    assert pet.check("jump") == "I don't know that one"
    # DeepSeek may pick face_person / approach / handshake itself, never "follow".
    pet.motion.set_enabled(True)
    names = [n for n, _ in pet.prompt_actions()]
    assert names == ["face_person", "approach", "handshake", "find_person"]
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
    assert feed.clearance("front") == 1.2  # weak (102) readings are not a target; valid 1.2 m counts
    tof("DownFrontLeft", 0.3)  # drop-off
    assert feed.clearance("front") == 0.0
    assert feed.clearance("back") is None  # back sensors silent: unknown
    clock[0] = 27.0  # Misty repeats an unchanged reading only every 1-2 s: still fresh
    assert feed.clearance("front") == 0.0
    clock[0] = 30.0
    assert feed.clearance("front") is None  # readings too old
    feed.handle("not json")
    print("Sensor feed passed.")

    # 10. Patrol mode off: calling Misty turns only its head, never its body.
    pet, robot, sensors, *_ = make()
    pet.motion.set_enabled(False)
    sensors.speech = 90 + 120
    assert pet.turn_to_voice() is False and not any(e[0] == "move" for e in robot.log)
    assert robot.log[-1] == ("head", -5, 0, 60)
    print("Patrol off: head only passed.")

    # 11. Speed setting scales every drive; curves combine forward and turning.
    pet, robot, sensors, *_ = make()
    pet.motion.set_speed(0.3)
    robot.log.clear()
    pet._drive(1.0, 0.5)
    assert robot.log[-1] == ("move", 0.3, 0.15)
    assert pet.motion.set_speed(5)["speed"] == 1.0 and pet.motion.set_speed(0)["speed"] == 0.2

    # 12. Patrol roaming: rest, then wander in curves, steer to open space, turn away from walls/edges.
    class Rng:
        def __init__(self):
            self.values = []

        def uniform(self, a, b):
            return self.values.pop(0) if self.values else (a + b) / 2

        def choice(self, options):
            return options[0]

    pet, robot, sensors, _, _, _, clock = make()
    pet._rng = Rng()
    pet._phase_until = 5.0
    assert pet.patrol_step() == "resting" and not robot.log
    clock[0] = 6.0
    assert pet.patrol_step() == "cruise" and pet.mode == "PATROL"
    move = robot.log[-1]
    assert move[0] == "move" and move[1] == 0.6 and abs(move[2]) <= 0.4 * 0.6  # forward, gentle curve
    sensors.front, sensors.left, sensors.right = 0.8, 0.5, 1.5  # something ahead, more room on the right
    assert pet.patrol_step() == "steer" and robot.log[-1] == ("move", 0.3, -0.54)
    sensors.front = 0.3  # wall close ahead: stop and turn towards the roomier side (right)
    robot.log.clear()
    step = pet.patrol_step()
    assert step == "turned away", (step, pet.log, robot.log)
    turns = [e for e in robot.log if e[0] == "move"]
    assert turns and all(e[1] == 0 and e[2] < 0 for e in turns)
    sensors.front, sensors.back = 0.0, 1.0  # drop-off: back away first, then turn
    robot.log.clear()
    original_move = robot.move

    def back_off_edge(linear, angular):
        if linear < 0:
            sensors.front = 0.6  # backing up brings the floor back under the edge sensors
        return original_move(linear, angular)

    robot.move = back_off_edge
    assert pet.patrol_step() == "turned away"
    robot.move = original_move
    assert [e for e in robot.log if e[0] == "move"][0] == ("move", -0.6, 0.0)
    sensors.front, sensors.back = 0.03, 0.1  # touching in front, wall behind: rest instead of forcing it
    sensors.left = sensors.right = None
    assert pet.patrol_step() == "boxed in" and pet._phase == "REST" and pet.mode == "IDLE"
    # Owner case 2026-12-09: something 10 cm ahead, wall 27 cm behind -> still turns away.
    pet._phase, pet._phase_until = "ROAM", pet._mono() + 30
    sensors.front, sensors.back = 0.1, 0.27
    robot.log.clear()
    assert pet.patrol_step() == "turned away"
    moves = [e for e in robot.log if e[0] == "move"]
    assert moves[0][1] < 0 and any(m[1] == 0 and m[2] != 0 for m in moves)  # backs up a little, then turns
    sensors.front = None
    pet._phase, pet._phase_until = "ROAM", clock[0] + 30
    assert pet.patrol_step() == "no data" and robot.log[-1] == ("stop",)
    sensors.front = 2.0
    pet.motion.set_enabled(False)
    assert pet.patrol_step() == "not allowed"  # patrol mode off
    pet.motion.set_enabled(True)
    clock[0] += 31
    assert pet.patrol_step() == "rest" and robot.log[-1][0] == "head"  # bout over: pause, look around
    # Someone calls Misty / says stay: roaming stops at once and pauses.
    pet._phase, pet._phase_until, pet.mode = "ROAM", clock[0] + 30, "PATROL"
    pet.pause_patrol()
    assert pet.mode == "IDLE" and pet._phase == "REST" and robot.log[-1] == ("stop",)
    pet.cancel()
    assert pet._phase_until >= clock[0] + 60
    print("Patrol roaming passed.")

    # 13. Patrol loop thread obeys its gate.
    import threading
    import time as _time
    pet, robot, sensors, *_ = make()
    pet._sleep = lambda s: None
    calls = []
    gate_open = threading.Event()
    pet.patrol_step = lambda: calls.append(1) or "cruise"
    pet.start_patrol(gate_open.is_set, interval=0.01)
    _time.sleep(0.1)
    assert not calls  # gate closed: nothing happens
    gate_open.set()
    _time.sleep(0.1)
    assert calls
    pet.stop_patrol()
    pet._patrol_thread.join(timeout=1)
    assert not pet._patrol_thread.is_alive() and robot.log[-1] == ("stop",)
    print("Patrol loop passed.")

    # 14. Drive pad: curves, speed, sensor checks, release to stop.
    pet, robot, sensors, charging, _, _, clock = make()
    pet.motion.set_enabled(False)  # works without patrol mode (the user is driving)
    assert pet.manual_drive(1, 0.6)["success"] and robot.log[-1] == ("move", 0.6, 0.36) and pet.mode == "MANUAL"
    sensors.front = 0.3
    assert pet.manual_drive(1, 0) == {"success": False, "reason": "obstacle 0.30 m front"}
    assert pet.manual_drive(0, 1)["success"]  # turning in place needs only 25 cm
    assert pet.manual_drive(-1, 0.6)["success"]  # back is clear
    sensors.back = None
    assert pet.manual_drive(-1, 0)["reason"] == "no back distance reading"
    sensors.front = 0.0
    assert pet.manual_drive(1, 0)["reason"] == "drop-off front"
    charging[0] = True
    assert pet.manual_drive(0, 1)["reason"] == "Misty is on its charger"
    assert pet.manual_drive(0, 0) == {"success": True, "stopped": True} and robot.log[-1] == ("stop",)
    pet.mode, pet._manual_at = "MANUAL", clock[0]
    clock[0] += 4
    pet.idle_tick(awake=False)
    assert pet.mode == "IDLE"  # page closed while driving: back to idle
    print("Drive pad passed.")

    # 15. Always-on sensors: touch, bump, hazard, battery reach the feed and Misty reacts.
    clock = [100.0]
    feed = MistySensorFeed("ws://misty/pubsub", clock=lambda: clock[0])
    touched, bumped = [], []
    feed.on_touch, feed.on_bump = touched.append, bumped.append
    feed.handle(json.dumps({"eventName": "MCtouch", "message": {"sensorPosition": "HeadFront", "isContacted": True}}))
    feed.handle(json.dumps({"eventName": "MCtouch", "message": {"sensorPosition": "HeadFront", "isContacted": False}}))
    feed.handle(json.dumps({"eventName": "MCbump", "message": {"sensorName": "Bump_FrontLeft", "isContacted": True}}))
    feed.handle(json.dumps({"eventName": "MChazard", "message": {"driveStopped": True, "bumpSensorsHazardState": [
        {"sensorName": "Bump_FrontLeft", "inHazard": True}, {"sensorName": "Bump_RearLeft", "inHazard": False}]}}))
    feed.handle(json.dumps({"eventName": "MCbattery", "message": {"chargePercent": 0.82, "isCharging": False}}))
    assert touched == ["HeadFront"] and bumped == ["Bump_FrontLeft"]  # release events don't trigger
    assert feed.hazard["drive_stopped"] and feed.hazard["bump"] == ["Bump_FrontLeft"]
    assert feed.battery == {"charge_percent": 82, "is_charging": False, "time": 100.0}
    health = feed.health()
    assert set(health["live"]) == {"touch", "bump", "hazard", "battery"} and health["streams"]["imu"] is None
    feed.on_touch = lambda position: 1 / 0  # a failing reaction never breaks the feed
    feed.handle(json.dumps({"eventName": "MCtouch", "message": {"sensorPosition": "Chin", "isContacted": True}}))

    pet, robot, sensors, _, _, said, clock = make()
    pet._phase, pet.mode = "ROAM", "PATROL"
    assert pet.on_touch("HeadFront") == "That feels nice!" and robot.expression == "LOVE"
    assert pet.mode == "IDLE" and pet._phase == "REST"  # a pat stops roaming
    assert pet.on_touch("HeadFront") is None  # same pat, no second reaction
    clock[0] += 2
    assert pet.on_touch("Chin") == "Hee hee, that tickles!" and said == ["That feels nice!"]  # words at most every 20 s
    robot.log.clear()
    pet._ease_off = lambda front: None  # checked separately below
    assert pet.on_bump("Bump_FrontRight") == "front" and robot.log[-1] == ("stop",) and said[-1] == "Oops! Sorry."
    pet2, robot2, sensors2, *_ = make()
    # Bumped in front: reverse, then turn towards the open side (not just stop).
    assert pet2._ease_off(True)
    moves = [e for e in robot2.log if e[0] == "move"]
    assert moves[0] == ("move", -0.6, 0.0) and any(m[1] == 0 and m[2] != 0 for m in moves[1:])
    # Bumped behind with little room in front (owner 2026-12-09): turn instead of freezing.
    sensors2.front = 0.1
    robot2.log.clear()
    assert pet2._ease_off(False)
    moves = [e for e in robot2.log if e[0] == "move"]
    assert moves and all(m[1] == 0 for m in moves)  # turned in place, never reversed into the bump
    # Open space ahead after a bump behind: just drive on.
    sensors2.front = 2.0
    robot2.log.clear()
    assert pet2.escape(blocked="back") == "forward"
    # Touching in front, wall behind: nowhere to go -> waits instead of forcing it.
    sensors2.front, sensors2.back = 0.03, 0.1
    assert pet2.escape() == "stuck"
    print("Touch, bump, hazard and battery passed.")
    print("ALL PET BEHAVIOUR TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
