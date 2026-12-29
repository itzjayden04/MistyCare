"""Misty's built-in actions, images and sounds. Offline: a fake robot, nothing moves."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from assistant import reactions as module
from assistant.motion import ACTIONS as MOVES, MotionController
from assistant.reactions import BUILTIN, OTHER_TRIGGERS, REACTIONS, ReactionEngine
from robot.builtins import ACTIONS, IMAGES, SOUNDS, script_is_safe
from robot.misty_real import MistyRealRobot
from robot.simulation import MistySimulation


class Session:
    def __init__(self, scripts):
        self.scripts, self.calls, self.fail = scripts, [], False

    def request(self, method, url, json=None, timeout=None):
        path = url.split(":80", 1)[1]
        self.calls.append((method, path, json))
        if self.fail and path == "/api/actions":
            raise ConnectionError("offline")
        result = {"robotVersion": "x"} if path == "/api/device" else \
            [{"name": n, "script": s} for n, s in self.scripts.items()] if path == "/api/actions" else True

        class R:
            raise_for_status = staticmethod(lambda: None)
            json = staticmethod(lambda: {"result": result, "status": "Success"})
        return R()


def test_real_robot():
    session = Session({"hi": "IMAGE:e_Joy.jpg; ARMS:-89,89,500; LED-PATTERN:255,255,0,180,235,0,400,breathe",
                       "party": "HEAD:0,0,0,500; DRIVE:1,1000,false;"})
    robot = MistyRealRobot("10.0.0.5", session=session)
    assert robot.play_action("hi") is False and not session.calls  # not connected
    robot.connect()
    assert robot.play_action("hi") and session.calls[-1] == ("POST", "/api/actions/start", {"name": "hi"})
    assert robot.expression == "HAPPY"
    before = len(session.calls)
    assert robot.play_action("party") is False, "an edited action that drives must be refused"
    assert robot.play_action("love") is False, "an action missing on the robot must be refused"
    assert robot.play_action("walk-slow; DRIVE") is False
    assert len(session.calls) == before  # the list is read once, and nothing was started
    assert robot.show_image("e_Rage2.jpg") and session.calls[-1] == \
        ("POST", "/api/images/display", {"FileName": "e_Rage2.jpg"})
    assert robot.play_sound("s_Awe.wav") and session.calls[-1] == ("POST", "/api/audio/play", {"FileName": "s_Awe.wav"})
    assert not robot.show_image("../x.jpg") and not robot.play_sound("voice.wav")
    session.fail = True
    robot.connect()
    assert robot.play_action("hi") is False and robot.play_action("hi") is False
    assert [c[1] for c in session.calls].count("/api/actions") == 2  # waits before asking again
    for bad in ("TURN:90,500,left;", "HAZARDS-OFF;", "ARMS:1,1,1 START-SKILL:x;", "", None):
        assert not script_is_safe(bad), bad
    print("Real robot calls passed.")


def test_moments():
    module.HOLD_S = 0.0
    robot = MistySimulation()
    robot.connect()
    held, quiet, speaking = set(), [False], [False]
    engine = ReactionEngine(robot)
    engine.held_parts_provider = lambda: held
    engine.quiet_provider, engine.speaking_provider = lambda: quiet[0], lambda: speaking[0]
    for moment, (action, sound, when) in BUILTIN.items():
        assert moment in REACTIONS and action in ACTIONS and when and (sound is None or sound in SOUNDS), moment
    for other in OTHER_TRIGGERS:
        assert other["sound"] is None or other["sound"] in SOUNDS
    # Safety and listening never use a built-in action (red light, silence for the microphone).
    assert not {"ALERT", "PANIC", "LISTENING"} & set(BUILTIN)

    assert engine.react("WAKE_GREET") and robot.last_action == "hi"
    engine.react("LISTENING")
    light = dict(robot.led_color)
    time.sleep(0.8)
    assert robot.expression == "CURIOUS" and robot.led_color == light, "the newest moment wins when the action ends"
    assert engine.play_action("party") is False and engine.play_sound("s_Joy.wav") is False  # quiet while listening

    engine.react("IDLE")
    assert engine.play_action("angry")
    time.sleep(0.8)
    assert robot.expression == "NEUTRAL" and robot.arms == {"left": 90.0, "right": 90.0}  # relaxed again
    engine.react("ALERT")
    assert engine.play_action("cute") is False
    engine.react("IDLE")

    held |= {"ARMS"}
    robot.last_action = None
    engine.react("GREET_FRIEND")  # arms busy: only face and head, as before
    assert robot.last_action is None and robot.expression == "LOVE"
    assert engine.play_action("hug") is False and engine.play_action("hug", force=True)
    held.clear()
    robot.last_action = None
    engine.react("JOKE", builtin=False)
    assert robot.last_action is None

    robot.last_sound = None
    engine.react("IDLE")
    for blocked in (quiet, speaking):
        blocked[0] = True
        assert engine.play_sound("s_Love.wav") is False
        blocked[0] = False
    engine.react("SMILE_BACK")
    assert robot.last_sound == "s_Joy.wav" and robot.last_action == "cute"

    robot.play_action = lambda name: False  # not on this robot: our own gesture instead
    engine.cancel()
    assert engine.react("WAKE_GREET") and robot.arms["right"] == -20.0
    engine.cancel()
    print("Moments passed.")


def test_ai_choices():
    robot = MistySimulation()
    robot.connect()
    motion = MotionController(robot, enabled=False, sleep=lambda s: None)
    builtin = {n: a[3][0][1] for n, a in MOVES.items() if a[3][0][0] == "builtin"}
    assert set(builtin.values()) <= set(ACTIONS)
    assert not {"terror", "self-destruct", "mad", "angry", "walk-angry"} & set(builtin.values())
    assert "party (" in motion.prompt_guidance() and motion.perform("party")["success"]
    assert robot.last_action == "party" and not robot.moving
    motion.player = lambda name: False
    assert not motion.perform("love")["success"]
    print("AI choices passed.")


if __name__ == "__main__":
    assert (len(ACTIONS), len(IMAGES), len(SOUNDS)) == (30, 29, 29)
    test_real_robot()
    test_moments()
    test_ai_choices()
    print("ALL BUILT-IN TESTS PASSED")
