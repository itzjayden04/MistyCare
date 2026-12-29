# ==========================================
# AISTYCARE - INPUT & OUTPUT, THINKING AND NAME TEST (OFFLINE)
# Owner request 2026-12-30, points 1, 4 and 6
# ==========================================

import json
import threading
import time

from fastapi.testclient import TestClient

from ai.deepseek_client import DeepSeekClient
from assistant import command_filter, identity
from backend.api import create_app
from main import MistyCareApplication
from monitoring.activity import IN, OUT, ActivityLog, activity, tap_robot, tap_sensors
from robot.misty_sensors import MistySensorFeed
from robot.simulation import MistySimulation

ADMIN, VIEWER = "a" * 40, "v" * 40


def run_tests():
    print("TEST: LIVE ACTIVITY")

    # ---------------- name ----------------
    assert identity.normalise("hello ice tea tell me a joke") == "hello aisty tell me a joke"
    assert identity.normalise("ice tea what time is it") == "aisty what time is it"
    assert identity.normalise("Hello, I see you") == "Hello, I see you"  # untouched
    assert command_filter.classify("good night ice tea", confidence=0.9)[0] == "SLEEP"
    assert identity.spoken("Welcome to AIstyCARE") == "Welcome to Aisty Care"
    print("Name passed.")

    # ---------------- activity log ----------------
    now = [0.0]
    log = ActivityLog(capacity=5, clock=lambda: now[0])
    for i in range(8):
        log.record(IN, "sensor", f"e{i}")
    assert [e["title"] for e in log.since(0)] == ["e3", "e4", "e5", "e6", "e7"] and log.since(log.last_id) == []
    assert log.record(IN, "sensor", "same", every=5) and not log.record(IN, "sensor", "same", every=5)
    now[0] = 6
    assert log.record(IN, "sensor", "same", every=5)["repeats"] == 1
    assert log.wait(log.last_id, 0.01) is False
    threading.Timer(0.05, lambda: log.record(OUT, "speech", "late")).start()
    started = time.monotonic()
    assert log.wait(log.last_id, 5) and time.monotonic() - started < 2
    with log.thinking("Test", "hi") as trace:
        log.step("Heard", "hi")
        with log.thinking("Inner") as inner:
            assert inner == trace  # nested work joins the same trace
    with log.thinking("Task", trace=trace):
        log.step("Start", "later")
    assert [s["stage"] for s in log.traces()[0]["steps"]] == ["Heard", "Start"] and log.traces()[0]["status"] == "DONE"
    try:
        with log.thinking("Broken"):
            raise ValueError("x")
    except ValueError:
        pass
    assert log.traces()[0]["status"] == "FAILED" and log.step("Nothing", "ignored") is None
    print("Activity log passed.")

    # ---------------- robot and sensors ----------------
    log = ActivityLog()
    robot = MistySimulation()
    assert tap_robot(robot, log) is robot and tap_robot(robot, log) is robot
    robot.connect()
    assert robot.speak("Hello") is True and robot.move(0.2, 0) is True and robot.stop() is True
    robot.move_arms(0, 90), robot.move_head(-10, 0, 20), robot.set_led(0, 0, 255), robot.set_expression("HAPPY")
    titles = [e["title"] for e in log.since(0)]
    assert titles == ["Say", "Drive forward", "Stop", "Move arms", "Move head", "Light 0, 0, 255", "Face: happy"], titles
    assert log.state["arms"] == {"left": 0, "right": 90} and log.state["expression"] == "HAPPY"
    robot.disconnect()
    assert robot.speak("Hello") is False and log.since(0)[-1]["ok"] is False  # refused commands show as refused
    feed = tap_sensors(MistySensorFeed("ws://unused"), log)
    from robot.misty_sensors import STREAMS
    names = {stream: event for event, stream in STREAMS.items()}
    send = lambda stream, m: feed.handle(json.dumps({"eventName": names[stream], "message": m}))  # noqa: E731
    before = log.last_id
    send("bump", {"isContacted": True, "sensorPosition": "FrontLeft"})
    send("bump", {"isContacted": False, "sensorPosition": "FrontLeft"})
    for _ in range(20):
        send("imu", {"yaw": 12})
    feed.handle("not json")
    assert [e["title"] for e in log.since(before)] == ["Bumper", "Motion sensor"]
    print("Robot and sensor recording passed.")

    # ---------------- AI reasoning ----------------
    client = DeepSeekClient.__new__(DeepSeekClient)
    sent = []

    class Reply:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"model": "m", "choices": [{"finish_reason": "stop", "message": {
                "content": "Hi there.", "reasoning_content": "The user greets me."}}], "usage": {"total_tokens": 9}}

    class Session:
        def post(self, url, json=None, **kwargs):
            sent.append(json)
            return Reply()

    DeepSeekClient.__init__(client)
    client.initialized, client.session, client.api_key = True, Session(), "test"
    result = client.generate_response("hi")
    assert result["reasoning"] == "The user greets me." and "thinking" not in sent[-1], (result, sent)
    client.thinking = False
    client.generate_response("hi")
    assert sent[-1]["thinking"] == {"type": "disabled"}
    print("AI reasoning passed.")

    # ---------------- whole program ----------------
    activity.clear()
    application = MistyCareApplication()
    assert application.initialize()
    try:
        api = TestClient(create_app(application, ADMIN, VIEWER))
        admin, viewer = {"Authorization": f"Bearer {ADMIN}"}, {"Authorization": f"Bearer {VIEWER}"}

        class FakeAI:
            initialized = True

            def generate_response(self, messages):
                return {"success": True, "response": "Penguins cannot fly.", "model": "fake", "finish_reason": "stop",
                        "usage": {"total_tokens": 5}, "reasoning": "SECRET-REASONING about penguins"}

            def get_status(self):
                return {"initialized": True}

            def shutdown(self):
                pass

        application.conversation_engine.ai_client = FakeAI()
        application.conversation_engine.initialize()
        assert api.get("/api/v1/live").status_code == 401 and api.get("/api/v1/live", headers=viewer).status_code == 403
        assert api.get("/api/v1/care/card", headers=viewer).status_code == 403
        assert api.get("/api/v1/care", headers=viewer).status_code == 200
        assert api.post("/api/v1/care/entries", headers=viewer, json={"kind": "WATER", "value": 1}).status_code == 403

        assert api.post("/api/v1/assistant/request", headers=admin, json={"text": "tell me about penguins"}).status_code == 200
        deadline, spoken = time.monotonic() + 15, False
        while time.monotonic() < deadline and not spoken:
            spoken = any(e["title"] == "Say" and "Penguins" in (e["detail"] or "")
                         for e in api.get("/api/v1/live", headers=admin).json()["events"])
            time.sleep(0.2)
        assert spoken, "the assistant did not run the typed request"
        traces = api.get("/api/v1/live/thinking", headers=admin).json()["traces"]
        trace = next(t for t in traces if t["input"] == "tell me about penguins")
        stages = [s["stage"] for s in trace["steps"]]
        for stage in ("Understood", "Priority", "Decision", "Start", "Memory", "AI request", "AI reasoning", "AI answer",
                      "Answer check", "Action"):
            assert stage in stages, (stage, stages)
        assert any(s["kind"] == "reasoning" and "SECRET-REASONING" in s["detail"] for s in trace["steps"])
        channels = {e["channel"] for e in api.get("/api/v1/live", headers=admin).json()["events"]}
        assert {"typed", "speech", "face", "ai", "dashboard"} <= channels, channels
        # The reasoning is never stored.
        import os
        with open(os.environ["DATABASE_PATH"], "rb") as handle:
            assert b"SECRET-REASONING" not in handle.read()
        paths = [e.get("path") or e.get("route") for e in api.get("/api/v1/system/api-audit", headers=admin).json()["entries"]]
        assert "/api/v1/live/thinking" in paths
        assert not any(e.get("status_code") == 200 and (e.get("path") or e.get("route")) == "/api/v1/live"
                       for e in api.get("/api/v1/system/api-audit", headers=admin).json()["entries"])
        print("Typed request trace passed.")

        assistant = application.services["assistant"]
        last = activity.last_id
        assistant.awake_until = 0
        assistant.awake = False
        assistant._on_heard({"success": True, "transcript": "my private bank number is five", "confidence": 0.9})
        assert "bank" not in json.dumps(activity.since(last)) and "bank" not in json.dumps(activity.traces())
        print("Speech before the wake phrase stays private: passed.")

        for name, kind in (("faix-logo.png", "image/png"), ("utem-logo.svg", "image/svg+xml")):
            reply = api.get(f"/dashboard/assets/{name}")
            assert reply.status_code == 200 and reply.headers["content-type"].startswith(kind)
        for name in ("dashboard.html", "..%2Fapi.py", "nothing.js"):
            assert api.get(f"/dashboard/assets/{name}").status_code == 404
        assert api.post("/api/v1/care/start", headers=admin, json={"what": "GAME", "choice": "CHESS"}).status_code == 422
        assert api.post("/api/v1/care/start", headers=admin, json={"what": "GAME", "choice": "maths"}).status_code == 200
        entry = api.post("/api/v1/care/entries", headers=admin, json={"kind": "WATER", "value": 2}).json()["entry"]
        assert api.delete(f"/api/v1/care/entries/{entry['id']}", headers=admin).status_code == 200
        assert api.delete(f"/api/v1/care/entries/{entry['id']}", headers=admin).status_code == 404
        print("Routes passed.")
    finally:
        application.shutdown()
    print("ALL LIVE ACTIVITY TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
