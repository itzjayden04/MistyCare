"""Perception, object recognition and "find someone" (owner request 2026-12-09). Offline."""

import json

from assistant.motion import MotionController
from assistant.perception import PerceptionService
from assistant.pet_behaviour import PetBehaviour, SimulatedSensors
from robot.misty_sensors import MistySensorFeed
from robot.simulation import MistySimulation


def run_tests():
    print("TEST: PERCEPTION AND OBJECT RECOGNITION")

    # 1. Aisty's on-board object detector arrives on the sensor feed.
    now = [100.0]
    feed = MistySensorFeed("ws://misty/pubsub", clock=lambda: now[0])
    feed.handle(json.dumps({"eventName": "MCobject", "message": {
        "description": "Person", "confidence": 0.91, "bearing": -12.5, "elevation": 3}}))
    feed.handle(json.dumps({"eventName": "MCobject", "message": {"Description": "cup", "Confidence": 0.7}}))
    objects = feed.recent_objects()
    assert set(objects) == {"person", "cup"} and objects["person"]["bearing"] == -12.5
    assert feed.recent_person()["confidence"] == 0.91
    assert feed.health()["streams"]["camera_objects"] == 0.0
    now[0] += 31
    assert feed.recent_objects() == {} and feed.recent_person() is None  # forgotten after 30 s
    print("Object events passed.")

    # 2. Detectors are switched on at every (re)connect, so they stay on after Aisty restarts.
    class Robot(MistySimulation):
        def __init__(self):
            super().__init__()
            self.calls, self.said, self.faces = [], [], []

        def set_object_detection(self, enabled, min_confidence=0.55):
            self.calls.append(("objects", enabled))
            return True

        def set_face_detection(self, enabled):
            self.calls.append(("faces", enabled))
            return True

        def set_expression(self, expression):
            self.faces.append(expression)
            return True

    robot = Robot()
    rearmed = []
    feed = MistySensorFeed("ws://misty/pubsub")
    feed.start = lambda: None  # no real WebSocket in tests
    pet = PetBehaviour(robot, feed, sleep=lambda s: None)
    pet.start(detect_faces=True, detect_objects=True, rearm=lambda: rearmed.append(1))
    assert robot.calls == [] and callable(feed.on_connect)
    feed.on_connect()
    feed.on_connect()  # reconnect
    assert robot.calls.count(("objects", True)) == 2 and robot.calls.count(("faces", True)) == 2 and len(rearmed) == 2
    assert pet.get_status()["detectors"] == {"set_face_detection": True, "set_object_detection": True}
    print("Always-on detectors passed.")

    # 3. "Find someone": sweep the head, turn, then go over.
    sensors = SimulatedSensors()
    motion = MotionController(robot, enabled=True, sleep=lambda s: None)
    said = []
    clock = [0.0]

    def sleep(seconds):
        clock[0] += seconds

    pet = PetBehaviour(robot, sensors, motion=motion, say=said.append, sleep=sleep, monotonic=lambda: clock[0])
    sensors.yaw = None  # open-loop turns
    sensors.front = 2.0
    looks = []
    original_look = pet.look

    def look(yaw=0.0, pitch=-5.0, roll=0.0):
        looks.append(yaw)
        # A person comes into view on the second body turn.
        if robot_turns[0] >= 2:
            sensors.objects = {"person": {"confidence": 0.9, "bearing": 0.0}}
            sensors.front = 0.7  # already close enough: arrived
        return original_look(yaw, pitch, roll)

    robot_turns = [0]
    original_turn = pet.turn_by

    def turn_by(degrees, timeout=6.0, requested=True):
        robot_turns[0] += 1
        return original_turn(degrees, timeout, requested)

    pet.look, pet.turn_by = look, turn_by
    result = pet.find_person()
    assert result["success"] and result["reason"].startswith("found") and result["turns"] == 2, result
    assert "There you are!" in said and pet.mode == "IDLE"
    assert pet.check("find_person") is None
    sensors.objects, said[:] = None, []
    pet.look, pet.turn_by = original_look, original_turn
    result = pet.find_person(max_turns=2)
    assert result == {"success": False, "reason": "nobody found"} and "couldn't see anyone" in said[-1]
    motion.charging_provider = lambda: True
    assert pet.find_person()["reason"] == "Aisty is on its charger"
    motion.charging_provider = None
    print("Find someone passed.")

    # 4. Describe and AI context.
    sensors = SimulatedSensors()
    perception = PerceptionService(sensors, robot=robot, motion=motion,
                                   battery_provider=lambda: {"charge_percent": 64, "is_charging": False})
    sensors.objects = {"person": {"confidence": 0.9}, "chair": {"confidence": 0.8}, "umbrella": {"confidence": 0.6}}
    sensors.front = 1.4
    text = perception.describe()
    assert text == "I can see a person and a chair and an umbrella. The way ahead is clear for about 1.4 metres.", text
    sensors.face = {"bearing": 0.0, "elevation": 0.0, "label": "Alice"}
    assert perception.describe().startswith("I can see Alice")
    context = perception.context()
    assert "patrol mode" in context and "Patrol mode is on." in context and "never say you lack them" in context
    assert "Battery 64%." in context and "I can see Alice" in context
    sensors.connected = False
    assert "not connected" in perception.context()
    sensors.connected = True
    print("Describe and AI context passed.")

    # 5. Reactions with cool-downs.
    t = [1000.0]
    spoken = []
    busy = [False]
    pet = PetBehaviour(robot, sensors, motion=motion, sleep=lambda s: None, monotonic=lambda: t[0])
    perception = PerceptionService(sensors, robot=robot, pet=pet, motion=motion, say=spoken.append,
                                   busy_provider=lambda: busy[0], clock=lambda: t[0])
    sensors.objects = None
    sensors.face = {"bearing": 0.0, "elevation": 0.0, "label": "Alice"}
    assert perception.step() == ["greet"] and spoken == ["Hi Alice!"] and robot.faces[-1] == "HAPPY"
    t[0] += 60
    assert perception.step() == []  # not again for 30 minutes
    # A stranger appears while Aisty wanders: it stops and looks.
    sensors.face = None
    perception.step()
    t[0] += 40
    pet.mode = "PATROL"
    sensors.objects = {"person": {"confidence": 0.8, "bearing": 10.0}}
    assert perception.step() == ["look_at_person"] and pet.mode == "IDLE" and pet._phase == "REST"
    # A cat: hello once, and never while Aisty is busy talking.
    sensors.objects = {"cat": {"confidence": 0.8}}
    busy[0] = True
    assert perception.step() == []
    busy[0] = False
    assert perception.step() == ["animal"] and spoken[-1] == "Oh, hello little cat!"
    assert perception.step() == []
    # Aisty's safety system stopped the wheels while moving: says so once.
    sensors.objects = None
    sensors.hazard = {"drive_stopped": True, "distance": ["TOF_Center"], "bump": [], "time": t[0]}
    pet.mode = "PATROL"
    assert perception.step() == ["hazard"] and spoken[-1] == "Something is in my way, so I stopped."
    assert perception.step() == []
    assert any("safety stop" in e["text"] for e in perception.get_status()["noticed"])
    print("Reactions passed.")

    # 6. Patrol too close to a wall to turn: back up first, then turn away (2026-12-09).
    robot2 = Robot()
    sensors = SimulatedSensors()
    sensors.yaw = None
    sensors.front, sensors.back = 0.15, 2.0
    clock2 = [0.0]
    pet = PetBehaviour(robot2, sensors, motion=MotionController(robot2, enabled=True, sleep=lambda s: None),
                       sleep=lambda s: clock2.__setitem__(0, clock2[0] + s), monotonic=lambda: clock2[0])
    original_drive = pet._drive
    drives = []

    def drive(linear, angular, min_speed=0):
        drives.append((linear, angular))
        if linear < 0:
            sensors.front = 0.4  # backed away from the wall
        return original_drive(linear, angular, min_speed)

    pet._drive = drive
    assert pet.patrol_step() == "turned away", drives
    assert drives[0] == (-1.0, 0.0) and any(a != 0 and l == 0 for l, a in drives[1:])
    print("Patrol backs away from walls passed.")
    print("ALL PERCEPTION TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
