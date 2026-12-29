# ==========================================
# AISTYCARE - SYSTEM SCENARIOS, PERFORMANCE & RELIABILITY TEST
# Roadmap 13.2 - 13.6
# ==========================================
#
# Runs the REAL application (simulation robot, scratch database, fake AI)
# through the API:
#   13.4 end-to-end simulation scenarios (fire alarm, medication day, voice turn)
#   13.5 latency, throughput and memory use
#   13.6 failure injection and recovery (AI, database, robot, speech)

import base64
import io
import math
import statistics
import struct
import time
import wave
from datetime import datetime, timedelta, timezone

import psutil
from fastapi.testclient import TestClient

from backend.api import create_app
from config import BASE_DIR, Config
from main import MistyCareApplication

TOKEN = "S" * 40
H = {"Authorization": "Bearer " + TOKEN}
RATE = 16000


class FakeAI:
    initialized = True

    def __init__(self):
        self.mode = "ok"
        self.calls = 0

    def generate_response(self, messages):
        self.calls += 1
        if self.mode == "down":
            return {"success": False, "error": "HTTP 503", "retryable": True}
        if self.mode == "raise":
            raise ConnectionError("network down")
        return {"success": True, "model": "fake", "response": "Okay, noted.", "finish_reason": "stop",
                "usage": {"total_tokens": 20}}

    def get_status(self):
        return {"module": "FakeAI", "initialized": True, "model": "fake"}

    def shutdown(self):
        return True


def wav(samples):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return base64.b64encode(buffer.getvalue()).decode()


def tone(seconds, hz=3100):
    return [int(8000 * math.sin(2 * math.pi * hz * i / RATE)) for i in range(int(seconds * RATE))]


def t3():
    silence = lambda s: [0] * int(s * RATE)  # noqa: E731
    group = tone(0.5) + silence(0.5) + tone(0.5) + silence(0.5) + tone(0.5) + silence(1.5)
    return group * 2


def run_tests():

    print("\n==========================================")
    print("TEST: SYSTEM SCENARIOS, PERFORMANCE & RELIABILITY (13.2 - 13.6)")
    print("==========================================\n")

    if Config.DATABASE_PATH.resolve() == (BASE_DIR / "data" / "mistycare.db").resolve():
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")

    runtime = MistyCareApplication()
    assert runtime.initialize()
    ai = FakeAI()
    runtime.conversation_engine.ai_client = ai
    runtime.conversation_engine.retry_delay_seconds = 0
    runtime.deepseek_client = ai
    if not runtime.conversation_engine.initialized:
        runtime.conversation_engine.initialize()
    client = TestClient(create_app(runtime=runtime, api_token=TOKEN))
    created_events, created_reminders = [], []

    try:
        # ------------------------------------------
        # 13.4 Scenario 1: smoke alarm heard -> reviewed -> escalated -> acknowledged
        # ------------------------------------------
        print("[13.4] Scenario: smoke alarm...")
        heard = client.post("/api/v1/safety/detect/smoke-alarm", headers=H,
                            json={"audio_wav_base64": wav(t3()), "zone": "kitchen"}).json()
        assert heard["analysis"]["detected"] and heard["decision"]["decision"] == "RECORDED"
        assert heard["decision"]["escalation_recommended"] is True and heard["decision"]["emergency_confirmed"] is False
        event_id = heard["decision"]["event"]["id"]
        created_events.append(event_id)
        assert client.get(f"/api/v1/safety/events/{event_id}/triage", headers=H).json()["review_priority"] == "URGENT_HUMAN_REVIEW"
        blocked = client.post(f"/api/v1/safety/events/{event_id}/escalations", headers=H,
                              json={"priority": 1, "requested_by": "Owner"})
        assert blocked.status_code in (409, 422)  # needs human review first
        assert client.post(f"/api/v1/safety/events/{event_id}/review", headers=H,
                           json={"outcome": "CONFIRMED", "reviewer": "Owner"}).status_code == 200
        queued = client.post(f"/api/v1/safety/events/{event_id}/escalations", headers=H,
                             json={"priority": 1, "requested_by": "Owner"}).json()
        esc_id = queued["escalation"]["id"]
        attempt = client.post(f"/api/v1/safety/escalations/{esc_id}/contact-attempts", headers=H,
                              json={"contact_slot": "PRIMARY_CONTACT", "channel": "CALL", "result": "CONNECTED", "actor": "Owner"})
        assert attempt.status_code == 200, attempt.text
        assert client.post(f"/api/v1/safety/escalations/{esc_id}/acknowledge", headers=H,
                           json={"actor": "Owner"}).json()["escalation"]["status"] == "ACKNOWLEDGED"
        assert client.post(f"/api/v1/safety/events/{event_id}/close", headers=H,
                           json={"actor": "Owner", "note": "Toast."}).json()["event"]["status"] == "CLOSED"
        print("Smoke alarm scenario passed.")

        # ------------------------------------------
        # 13.4 Scenario 2: a medication day
        # ------------------------------------------
        print("\n[13.4] Scenario: medication day...")
        service = runtime.services["reminders"]
        runtime.control_module("reminder_scheduler", "stop")  # drive delivery deterministically
        due = datetime.now(timezone.utc) - timedelta(minutes=1)
        med = client.post("/api/v1/reminders", headers=H, json={
            "title": "Morning pills", "message": "Time for your morning tablets.", "kind": "MEDICATION",
            "recurrence": "DAILY", "priority": 2, "scheduled_at": due.isoformat()}).json()["reminder"]["id"]
        created_reminders.append(med)
        delivered = service.deliver_due_reminders(now=datetime.now(timezone.utc))
        assert any(o["reminder_id"] == med and o["success"] for o in delivered["outcomes"])
        acked = client.post(f"/api/v1/reminders/{med}/acknowledge", headers=H, json={"acknowledgement": "TAKEN"})
        assert acked.status_code == 200, acked.text
        adherence = client.get("/api/v1/reminders/adherence?days=1", headers=H).json()
        assert adherence["totals"]["TAKEN"] >= 1
        runtime.control_module("reminder_scheduler", "start")
        print("Medication scenario passed.")

        # ------------------------------------------
        # 13.4 Scenario 3: companion conversation with continuity
        # ------------------------------------------
        print("\n[13.4] Scenario: companion chat...")
        first = client.post("/api/v1/chat", headers=H, json={"message": "Hi, it's Ali."}).json()
        second = client.post("/api/v1/chat", headers=H, json={"message": "Remember me?",
                                                               "conversation_id": first["conversation_id"]}).json()
        assert second["context_summary"]["history_count"] == 2
        print("Companion scenario passed.")

        # ------------------------------------------
        # 13.5 Performance
        # ------------------------------------------
        print("\n[13.5] Performance...")
        process = psutil.Process()
        rss_before = process.memory_info().rss

        def timed(call, n):
            samples = []
            for _ in range(n):
                started = time.perf_counter()
                response = call()
                samples.append((time.perf_counter() - started) * 1000)
                assert response.status_code == 200, response.text
            samples.sort()
            return {"median_ms": round(statistics.median(samples), 1),
                    "p95_ms": round(samples[int(len(samples) * 0.95) - 1], 1)}

        results = {
            "status": timed(lambda: client.get("/api/v1/status", headers=H), 30),
            "chat_turn (fake AI)": timed(lambda: client.post("/api/v1/chat", headers=H,
                                                             json={"message": "How are you?"}), 20),
            "reminder_list": timed(lambda: client.get("/api/v1/reminders", headers=H), 30),
            "detection_ingest": timed(lambda: client.post("/api/v1/safety/detections", headers=H,
                                                          json={"detection_type": "CRASH", "confidence": 0.3}), 30),
        }
        rss_after = process.memory_info().rss
        growth_mb = (rss_after - rss_before) / 1_048_576
        for name, value in results.items():
            print(f"  {name}: {value}")
        print(f"  process memory: {rss_after / 1_048_576:.0f} MB (growth during load {growth_mb:.1f} MB)")
        # Budgets for a local laptop; the AI provider's own latency is excluded (fake AI).
        assert results["status"]["p95_ms"] < 500
        assert results["chat_turn (fake AI)"]["p95_ms"] < 1500
        assert results["reminder_list"]["p95_ms"] < 500
        assert results["detection_ingest"]["p95_ms"] < 500
        assert growth_mb < 100
        started = time.perf_counter()
        analysis = runtime.services["smoke_alarm_detector"].analyze_wav(base64.b64decode(wav(t3())))
        audio_seconds = time.perf_counter() - started
        print(f"  T3 detector: 8 s of audio analysed in {audio_seconds:.2f} s")
        assert analysis["detected"] and audio_seconds < 8  # faster than real time
        print("Performance passed.")

        # ------------------------------------------
        # 13.6 Reliability: failure injection and recovery
        # ------------------------------------------
        print("\n[13.6] Reliability...")
        # AI provider down -> graceful failure with fallback, then recovery.
        ai.mode = "down"
        failed = client.post("/api/v1/chat", headers=H, json={"message": "Are you there?"})
        assert failed.status_code == 503, failed.status_code  # outage, not a client error
        detail = failed.json()["detail"]
        assert detail["reason"] == "provider_failure" and detail["retryable"] is True
        assert detail["fallback_response"].startswith("Sorry")
        result = runtime.services["companion"].chat("Are you there?")
        assert result["success"] is False and result["retryable"] is True and result["fallback_response"]
        ai.mode = "raise"
        assert runtime.services["companion"].chat("Still there?")["success"] is False
        ai.mode = "ok"
        assert client.post("/api/v1/chat", headers=H, json={"message": "Back?"}).status_code == 200

        # Database failure -> requests fail cleanly, nothing crashes, then recovery.
        memory = runtime.conversation_engine.memory_service
        original = memory.create_conversation

        def broken(*args, **kwargs):
            raise RuntimeError("database is locked")

        memory.create_conversation = broken
        assert runtime.services["companion"].chat("Hello")["success"] is False
        memory.create_conversation = original
        assert runtime.services["companion"].chat("Hello")["success"] is True

        # Robot disconnects -> speech and commands fail safely; reconnect recovers.
        runtime.robot.disconnect()
        assert runtime.services["speech_output"].speak("Test")["success"] is False
        assert client.post("/api/v1/robot/expression", headers=H, json={"expression": "HAPPY"}).status_code == 409
        assert runtime.robot.connect()
        assert runtime.services["speech_output"].speak("Test")["success"] is True

        # A worker is stopped and restarted without restarting the system.
        assert runtime.control_module("proactive_scheduler", "stop")["success"]
        assert runtime.control_module("proactive_scheduler", "start")["success"]
        assert client.get("/api/v1/status", headers=H).status_code == 200
        print("Reliability passed.")

    finally:
        cleaner = runtime.services
        for event_id in created_events:
            cleaner["safety_events"].delete_event(event_id)
        for reminder_id in created_reminders:
            cleaner["reminders"].delete_reminder(reminder_id)
        runtime.shutdown()
    assert runtime.running is False
    print("\nALL SYSTEM SCENARIO, PERFORMANCE AND RELIABILITY TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
