# ==========================================
# MISTYCARE - BACKEND, API & CONTROL LAYER TEST
# Roadmap 9.1 - 9.7 (also 13.2 / 13.3 integration)
# ==========================================
#
# Starts the REAL MistyCareApplication (simulation robot, scratch database)
# and drives it through the real FastAPI app. The DeepSeek client is swapped
# for a fake after start-up, so no live API call is made.

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.security import FailedAuthLimiter
from config import BASE_DIR, Config
from main import MistyCareApplication

ADMIN = "A" * 40
VIEWER = "V" * 40


class FakeAI:
    initialized = True

    def generate_response(self, messages):
        return {"success": True, "model": "fake", "response": "Hello from the fake model.",
                "finish_reason": "stop", "usage": {"total_tokens": 12}}

    def shutdown(self):
        return True


def run_tests():

    print("\n==========================================")
    print("TEST: BACKEND, API & CONTROL LAYER (9.1 - 9.7)")
    print("==========================================\n")

    if Config.DATABASE_PATH.resolve() == (BASE_DIR / "data" / "mistycare.db").resolve():
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")

    # ------------------------------------------
    # 9.1 Backend foundation: real runtime start-up
    # ------------------------------------------
    print("[9.1] Runtime start-up...")
    runtime = MistyCareApplication()
    assert runtime.initialize() is True and runtime.running is True
    engine = runtime.conversation_engine
    engine.ai_client = FakeAI()
    if not engine.initialized:
        assert engine.initialize()["success"]

    limiter = FailedAuthLimiter(max_failures=3, window_seconds=60, lockout_seconds=60)
    client = TestClient(create_app(runtime=runtime, api_token=ADMIN, viewer_token=VIEWER, auth_limiter=limiter))
    admin = {"Authorization": "Bearer " + ADMIN}
    viewer = {"Authorization": "Bearer " + VIEWER}

    try:
        assert client.get("/health").json()["status"] == "ok"
        print("Runtime start-up passed.")

        # ------------------------------------------
        # 9.5 System status interface
        # ------------------------------------------
        print("\n[9.5] Status...")
        body = client.get("/api/v1/status", headers=admin).json()
        assert body["overall_status"] in {"HEALTHY", "WARNING"}
        for module in ("Robot", "Database", "ConversationEngine", "SpeechOutput", "ReminderScheduler"):
            assert module in body["modules"], module
        components = body.get("components", {})
        assert "speech_output" in components and "reminders" in components
        print("Status passed.")

        # ------------------------------------------
        # 9.2 API layer: validation and error handling
        # ------------------------------------------
        print("\n[9.2] Validation...")
        assert client.post("/api/v1/chat", headers=admin, json={"message": "hi", "hack": 1}).status_code == 422
        assert client.post("/api/v1/chat", headers=admin, json={"message": ""}).status_code == 422
        assert client.post("/api/v1/chat", headers=admin, json={"message": "hi", "conversation_id": 0}).status_code == 422
        missing = client.post("/api/v1/chat", headers=admin, json={"message": "hi", "conversation_id": 99999999})
        assert missing.status_code == 404, missing.text
        assert client.get("/api/v1/reminders/123456789", headers=admin).status_code == 404
        print("Validation passed.")

        # ------------------------------------------
        # 9.4 Feature coordination across modules
        # ------------------------------------------
        print("\n[9.4] Feature coordination...")
        chat = client.post("/api/v1/chat", headers=admin, json={"message": "Hello Misty", "speak_response": True})
        assert chat.status_code == 200, chat.text
        chat = chat.json()
        assert chat["response"] == "Hello from the fake model." and chat["speech"]["success"]
        follow = client.post("/api/v1/chat", headers=admin,
                             json={"message": "And again", "conversation_id": chat["conversation_id"]})
        assert follow.json()["context_summary"]["history_count"] == 2

        reminder = client.post("/api/v1/reminders", headers=admin, json={
            "title": "Water", "message": "Drink water.",
            "scheduled_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()})
        assert reminder.status_code == 200
        reminder_id = reminder.json()["reminder"]["id"]
        detection = client.post("/api/v1/safety/detections", headers=admin,
                                json={"detection_type": "CRASH", "confidence": 0.9})
        assert detection.json()["decision"] == "RECORDED"
        event_id = detection.json()["event"]["id"]
        activity = client.post("/api/v1/activities", headers=admin, json={"activity": "JOKE"})
        assert activity.status_code == 200
        print("Feature coordination passed.")

        # ------------------------------------------
        # 9.3 System control
        # ------------------------------------------
        print("\n[9.3] Module control...")
        modules = client.get("/api/v1/system/modules", headers=admin).json()
        print(modules)
        assert modules["mode"] == "SIMULATION"
        assert modules["modules"]["reminder_scheduler"]["running"] is True
        stopped = client.post("/api/v1/system/modules/reminder_scheduler", headers=admin, json={"action": "stop"})
        assert stopped.status_code == 200 and stopped.json()["state"]["running"] is False
        started = client.post("/api/v1/system/modules/reminder_scheduler", headers=admin, json={"action": "start"})
        assert started.json()["state"]["running"] is True
        assert client.post("/api/v1/system/modules/ambient_presence", headers=admin,
                           json={"action": "stop"}).json()["state"]["running"] is False
        assert client.post("/api/v1/system/modules/ambient_presence", headers=admin,
                           json={"action": "start"}).status_code == 200
        assert client.post("/api/v1/system/modules/database", headers=admin, json={"action": "stop"}).status_code == 404
        assert client.post("/api/v1/system/modules/ambient_presence", headers=admin,
                           json={"action": "reboot"}).status_code == 422
        print("Module control passed.")

        # ------------------------------------------
        # 9.6 User configuration
        # ------------------------------------------
        print("\n[9.6] Settings...")
        assert client.put("/api/v1/settings/quiet-hours", headers=admin,
                          json={"enabled": True, "start_local": "22:30", "end_local": "06:30"}).status_code == 200
        assert client.put("/api/v1/voice/settings", headers=admin, json={"volume": 40}).status_code == 200
        overview = client.get("/api/v1/settings", headers=admin).json()["settings"]
        print(sorted(overview))
        for key in ("robot_mode", "quiet_hours", "communication_style", "topic_preferences",
                    "proactive_engagement", "night_monitoring", "voice", "ambient_presence", "reminder_escalation"):
            assert key in overview, key
        assert overview["quiet_hours"]["start_local"] == "22:30"
        assert overview["voice"]["volume"] == 40
        client.put("/api/v1/settings/quiet-hours", headers=admin,
                   json={"enabled": False, "start_local": "22:00", "end_local": "07:00"})
        print("Settings passed.")

        # ------------------------------------------
        # 9.7 Backend security
        # ------------------------------------------
        print("\n[9.7] Security...")
        assert client.get("/api/v1/status").status_code == 401
        # Viewer: read-only.
        assert client.get("/api/v1/status", headers=viewer).status_code == 200
        assert client.post("/api/v1/chat", headers=viewer, json={"message": "hi"}).status_code == 403
        assert client.post("/api/v1/system/modules/ambient_presence", headers=viewer,
                           json={"action": "stop"}).status_code == 403
        assert client.get("/api/v1/system/api-audit", headers=viewer).status_code == 403
        # Security headers.
        response = client.get("/api/v1/status", headers=admin)
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        # Metadata-only audit.
        audit = client.get("/api/v1/system/api-audit?limit=200", headers=admin).json()["entries"]
        routes = {entry["route"] for entry in audit}
        assert "/api/v1/system/modules/{module}" in routes and "/api/v1/chat" in routes
        assert {"ADMIN", "VIEWER"} <= {entry["role"] for entry in audit}
        dump = str(audit)
        for secret in (ADMIN, VIEWER, "Hello Misty", "Drink water"):
            assert secret not in dump, secret
        security = client.get("/api/v1/system/security", headers=admin).json()
        assert security["viewer_token_configured"] is True and security["bind_address"] == "127.0.0.1"
        # Brute-force lockout (3 failures -> 429, even with the right token afterwards).
        for _ in range(3):
            assert client.get("/api/v1/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert client.get("/api/v1/status", headers=admin).status_code == 429
        # Fail closed when no adequate token is configured.
        weak = TestClient(create_app(runtime=runtime, api_token="short", viewer_token=""))
        assert weak.get("/api/v1/status", headers={"Authorization": "Bearer short"}).status_code == 503
        print("Security passed.")

        # Clean up records made through the API (new client: the old one is locked out).
        cleaner = TestClient(create_app(runtime=runtime, api_token=ADMIN))
        cleaner.delete(f"/api/v1/reminders/{reminder_id}", headers=admin)
        cleaner.delete(f"/api/v1/safety/events/{event_id}", headers=admin)

    finally:
        # ------------------------------------------
        # 9.1 Clean shutdown
        # ------------------------------------------
        runtime.shutdown()
        assert runtime.running is False
        assert runtime.reminder_scheduler is None or not runtime.reminder_scheduler.get_status()["running"]

    print("\nShutdown passed.")
    print("\nALL BACKEND & API TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
