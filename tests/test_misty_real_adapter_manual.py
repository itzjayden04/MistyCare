# ==========================================
# AISTYCARE - REAL MISTY ADAPTER TEST (OFFLINE)
# Roadmap 8.1 - 8.8
# ==========================================
#
# Checks the exact HTTP requests MistyRealRobot sends, using a fake
# session, so it runs without the robot. The live check is
# tests/hardware_misty_manual.py.

from robot.misty_real import MistyRealRobot
from robot.robot_interface import RobotInterface
from speech import SpeechOutputService


class FakeResponse:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.body


class FakeSession:
    def __init__(self):
        self.calls = []
        self.fail = False

    def request(self, method, url, json=None, timeout=None):
        self.calls.append((method, url.split(":80", 1)[1], json))
        if self.fail:
            raise ConnectionError("unreachable")
        path = url.split(":80", 1)[1]
        if path == "/api/device":
            return FakeResponse({"result": {"robotVersion": "2.0.2", "ipAddress": "10.0.0.5",
                                            "currentPreSharedKey": "wifi-secret", "serialNumber": "SN1"},
                                 "status": "Success"})
        if path == "/api/battery":
            return FakeResponse({"result": {"chargePercent": 0.79, "isCharging": False, "state": "Discharging",
                                            "healthPercent": 0.26}, "status": "Success"})
        return FakeResponse({"result": True, "status": "Success"})


def run_tests():
    print("\n==========================================")
    print("TEST: REAL MISTY ADAPTER (8.1 - 8.8, offline)")
    print("==========================================\n")

    session = FakeSession()
    robot = MistyRealRobot("10.0.0.5", max_speed_percent=20, session=session)
    assert isinstance(robot, RobotInterface)  # 8.8 same interface as simulation

    print("[8.1] Connection...")
    assert robot.speak("hi") is False  # nothing before connect
    assert robot.connect() is True
    status = robot.get_status()
    assert status["mode"] == "REAL" and status["battery"]["charge_percent"] == 79
    assert "wifi-secret" not in str(status) and "SN1" not in str(status)  # no secrets exposed
    print("Connection passed.")

    print("\n[8.3] Movement safety...")
    session.calls.clear()
    assert robot.move(1.0, -0.5) is True
    assert session.calls[-1] == ("POST", "/api/drive/time",
                                 {"LinearVelocity": 20.0, "AngularVelocity": -10.0, "TimeMs": 1500})
    for bad in ((1.5, 0), (0, float("nan")), (True, 0), ("1", 0)):
        assert robot.move(*bad) is False, bad
    assert robot.stop() is True and session.calls[-1][1] == "/api/drive/stop"
    print("Movement safety passed.")

    print("\n[8.4] Speech...")
    output = SpeechOutputService(robot)
    output.initialize()
    assert output.configure_voice(speech_rate=1.2, pitch=0.9, volume=55)["success"]
    assert session.calls[-1] == ("POST", "/api/audio/volume", {"Volume": 55})
    assert output.speak("**Hello** there")["success"]
    assert session.calls[-1] == ("POST", "/api/tts/speak",
                                 {"Text": "**Hello** there", "Flush": True, "Pitch": 0.9, "SpeechRate": 1.2})
    assert output.stop()["success"] and session.calls[-1][1] == "/api/tts/stop"
    print("Speech passed.")

    print("\n[8.5] LED and expressions...")
    assert robot.set_led(10, 20, 30) and session.calls[-1] == ("POST", "/api/led", {"red": 10, "green": 20, "blue": 30})
    assert robot.set_led(300, 0, 0) is False
    assert robot.set_expression("happy") and session.calls[-1] == ("POST", "/api/images/display", {"FileName": "e_Joy.jpg"})
    assert robot.set_expression("ANGRY") is False
    print("LED and expressions passed.")

    print("\n[8.2] API errors...")
    session.fail = True
    assert robot.set_led(1, 1, 1) is False and robot.get_status()["last_error"] == "ConnectionError"
    assert robot.reconnect() is False and robot.connected is False
    session.fail = False
    assert robot.reconnect() is True
    robot.disconnect()
    assert session.calls[-1][1] == "/api/drive/stop" and robot.connected is False  # stops on disconnect
    print("API errors passed.")

    print("\nALL REAL MISTY ADAPTER TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
