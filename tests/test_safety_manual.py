# ==========================================
# AISTYCARE - SAFETY & SECURITY SENTINEL TEST
# Roadmap 3.1 - 3.14
# ==========================================
#
# Offline, against a scratch database (refuses to run on the real one).
# Detector inputs are synthesized: audio for the T3 smoke-alarm detector,
# pose frames for the fall classifier, and direct detector outputs for the
# others. Nothing contacts anyone.

import base64
import io
import math
import struct
import wave

from config import BASE_DIR, Config
from database import DatabaseManager
from surveillance import (
    DetectionPipeline,
    FallDetector,
    NightMonitoringService,
    PatrolService,
    PersonObservationService,
    SafetyEscalationService,
    SafetyEventService,
    SmokeAlarmT3Detector,
)

RATE = 16000


def tone(seconds, hz=3100, amp=8000):
    return [int(amp * math.sin(2 * math.pi * hz * i / RATE)) for i in range(int(seconds * RATE))]


def silence(seconds):
    return [0] * int(seconds * RATE)


def t3_group(hz=3100):
    return tone(0.5, hz) + silence(0.5) + tone(0.5, hz) + silence(0.5) + tone(0.5, hz) + silence(1.5)


def wav_bytes(samples):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return buffer.getvalue()


def frames(points, conf=0.9):
    """points: list of (t, torso_y, torso_angle)."""
    return [{"t": t, "torso_y": y, "torso_angle": a, "confidence": conf} for t, y, a in points]


def standing(t0, t1, step=0.2):
    out, t = [], t0
    while t <= t1 + 1e-9:
        out.append((round(t, 2), 0.4, 5))
        t += step
    return out


def lying(t0, t1, step=0.2):
    out, t = [], t0
    while t <= t1 + 1e-9:
        out.append((round(t, 2), 0.8, 85))
        t += step
    return out


def run_tests():

    print("\n==========================================")
    print("TEST: SAFETY & SECURITY SENTINEL (3.1 - 3.14)")
    print("==========================================\n")

    if Config.DATABASE_PATH.resolve() == (BASE_DIR / "data" / "mistycare.db").resolve():
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")
    assert DatabaseManager.initialize()
    events = SafetyEventService()
    created = []

    def record(result):
        if result.get("success") and result.get("event"):
            created.append(result["event"]["id"])
        return result

    try:
        # ------------------------------------------
        # 3.1 Patrol & zone monitoring
        # ------------------------------------------
        print("[3.1] Patrol...")
        patrol = PatrolService()
        assert patrol.update_configuration([], [])["success"]
        assert patrol.start()["success"] is False  # safety checks: nothing configured
        zones = [{"id": "kitchen", "label": "Kitchen", "enabled": True},
                 {"id": "hall", "label": "Hallway", "enabled": False}]
        schedule = [{"id": "evening", "days": [0, 1, 2], "start_local": "20:00",
                     "routine": "ZONE_CHECK", "zone_ids": ["kitchen"], "enabled": True}]
        saved = patrol.update_configuration(zones, schedule)
        assert saved["success"] and saved["safety_checks"]["ready"] is True
        bad_schedule = [dict(schedule[0], zone_ids=["hall"])]  # disabled zone
        assert patrol.update_configuration(zones, bad_schedule)["success"] is False
        assert patrol.update_configuration([{"id": "a b", "label": "x"}], [])["success"] is False
        started = patrol.start()
        assert started["success"] and started["movement_performed"] is False
        assert patrol.start()["success"] is False  # one at a time
        stopped = patrol.stop("USER_REQUEST")
        assert stopped["interrupted"] is True and stopped["last_interruption"] == "USER_REQUEST"
        assert PatrolService(mode="REAL").start()["success"] is False
        patrol.update_configuration([], [])
        print("Patrol passed.")

        # ------------------------------------------
        # Detection pipeline (3.2 - 3.8 policy layer)
        # ------------------------------------------
        print("\n[3.2-3.8] Detection pipeline...")
        clock = [0.0]
        pipeline = DetectionPipeline(events, clock=lambda: clock[0])
        low = pipeline.ingest("VISUAL_SMOKE", 0.3, "CAM_1")
        assert low["decision"] == "IGNORED_LOW_CONFIDENCE"
        first = pipeline.ingest("VISUAL_SMOKE", 0.9, "CAM_1", zone="kitchen")
        assert first["decision"] == "PENDING_CONFIRMATION"  # needs 2 hits
        clock[0] = 3
        confirmed = record(pipeline.ingest("VISUAL_SMOKE", 0.9, "CAM_1", zone="kitchen"))
        print(confirmed["decision"], confirmed["severity"], confirmed["escalation_recommended"])
        assert confirmed["decision"] == "RECORDED" and confirmed["severity"] == "HIGH"
        assert confirmed["escalation_recommended"] is True and confirmed["emergency_confirmed"] is False
        assert confirmed["event"]["status"] == "NEEDS_REVIEW"
        assert "never replaces a certified smoke alarm" in confirmed["event"]["details"]
        clock[0] = 10
        pipeline.ingest("VISUAL_SMOKE", 0.9, "CAM_1", zone="kitchen")
        dup = pipeline.ingest("VISUAL_SMOKE", 0.9, "CAM_1", zone="kitchen")
        assert dup["decision"] == "SUPPRESSED_DUPLICATE"  # cooldown
        other_zone = pipeline.ingest("VISUAL_SMOKE", 0.9, "CAM_2", zone="hall")
        assert other_zone["decision"] == "PENDING_CONFIRMATION"  # zones tracked separately
        clock[0] = 40
        stale = pipeline.ingest("VISUAL_SMOKE", 0.9, "CAM_2", zone="hall")
        assert stale["decision"] == "PENDING_CONFIRMATION"  # previous hit outside 10 s window

        for kind, conf, severity in (("SCREAM", 0.9, "HIGH"), ("CRASH", 0.7, "LOW"),
                                     ("GLASS_BREAK", 0.75, "MEDIUM"), ("SMOKE_ALARM", 0.7, "CRITICAL")):
            result = record(pipeline.ingest(kind, conf, "MIC_1"))
            assert result["decision"] == "RECORDED" and result["severity"] == severity, (kind, result)
        assert pipeline.ingest("GLASS_BREAK", 0.65, "MIC_1")["decision"] == "IGNORED_LOW_CONFIDENCE"
        for bad in (("METEOR", 0.9, "X"), ("SCREAM", 1.5, "X"), ("SCREAM", 0.9, "bad source!"),
                    ("SCREAM", True, "X")):
            assert pipeline.ingest(*bad)["success"] is False, bad
        stats = pipeline.get_status()["statistics"]
        assert stats["VISUAL_SMOKE"]["recorded"] == 1 and stats["VISUAL_SMOKE"]["suppressed_duplicate"] == 1
        print("Detection pipeline passed.")

        # ------------------------------------------
        # 3.2 Unrecognized person detection
        # ------------------------------------------
        print("\n[3.2] Person observations...")
        people = PersonObservationService(events)
        assert people.add_familiar_person("Aunt Lim", consent_confirmed=False)["success"] is False
        added = people.add_familiar_person("Aunt Lim", consent_confirmed=True)
        assert added["success"] and added["biometric_data_stored"] is False
        known = record(people.record_simulated_observation("aunt lim", 0.8))
        assert known["event"]["event_type"] == "PERSON_PRESENCE" and known["familiarity"] == "USER_DECLARED_FAMILIAR"
        unknown = record(people.record_simulated_observation(None, 0.7, severity="MEDIUM"))
        assert unknown["event"]["event_type"] == "UNRECOGNIZED_PERSON" and unknown["emergency_confirmed"] is False
        assert people.record_simulated_observation("Stranger", 0.7)["success"] is False  # not registered
        assert people.remove_familiar_person(added["person"]["id"])["deleted"] is True
        clock[0] = 100
        pipeline.ingest("UNRECOGNIZED_PERSON", 0.8, "CAM_DOOR")
        clock[0] = 105
        person = record(pipeline.ingest("UNRECOGNIZED_PERSON", 0.8, "CAM_DOOR"))
        assert person["decision"] == "RECORDED" and "does not mean they are an intruder" in person["limitation"]
        print("Person observations passed.")

        # ------------------------------------------
        # 3.3 Intruder verification (triage + human review)
        # ------------------------------------------
        print("\n[3.3] Verification and triage...")
        event_id = unknown["event"]["id"]
        triage = events.triage_event(event_id)
        assert triage["review_priority"] == "STANDARD_HUMAN_REVIEW" and triage["confidence_is_not_verification"]
        smoke_id = confirmed["event"]["id"]
        assert events.triage_event(smoke_id)["review_priority"] == "PROMPT_HUMAN_REVIEW"
        reviewed = events.review_event(event_id, "FALSE_POSITIVE", reviewer="Owner", note="It was the cleaner.")
        assert reviewed["success"]
        assert events.triage_event(event_id)["review_priority"] == "NO_FURTHER_REVIEW"
        assert events.review_event(event_id, "MAYBE", reviewer="Owner")["success"] is False
        print("Verification passed.")

        # ------------------------------------------
        # 3.5 Smoke alarm T3 audio detection
        # ------------------------------------------
        print("\n[3.5] Smoke alarm T3 detector...")
        detector = SmokeAlarmT3Detector()
        alarm = detector.analyze_wav(wav_bytes(t3_group() * 2))
        print(alarm)
        assert alarm["detected"] is True and alarm["pattern"] == "T3" and alarm["t3_groups"] == 2
        assert alarm["confidence"] >= 0.8 and 3000 <= alarm["dominant_frequency_hz"] <= 3200
        assert detector.analyze_wav(wav_bytes(t3_group(3400)))["detected"] is True  # other alarm pitch
        negatives = {
            "continuous tone": tone(4),
            "two beeps": tone(0.5) + silence(0.5) + tone(0.5) + silence(1.5),
            "four beeps (CO pattern)": (tone(0.5) + silence(0.5)) * 3 + tone(0.5) + silence(1.5),
            "low hum": [int(8000 * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(RATE * 3)],
            "silence": silence(3),
            "fast beeps": (tone(0.1) + silence(0.1)) * 15,
        }
        for name, samples in negatives.items():
            assert detector.analyze_wav(wav_bytes(samples))["detected"] is False, name
        noisy = [s + int(1500 * math.sin(i * 1.7)) for i, s in enumerate(t3_group() * 2)]
        assert detector.analyze_wav(wav_bytes(noisy))["detected"] is True  # tolerates background noise
        assert detector.analyze_wav(b"junk")["success"] is False
        print("Smoke alarm detector passed.")

        # ------------------------------------------
        # 3.7 Fall detection
        # ------------------------------------------
        print("\n[3.7] Fall detection...")
        fall = FallDetector()
        drop = [(2.2, 0.5, 30), (2.4, 0.65, 55), (2.6, 0.8, 80)]
        sequence = frames(standing(0, 2.0) + drop + lying(2.8, 6.0))
        result = fall.classify(sequence)
        print(result)
        assert result["classification"] == "FALL_SUSPECTED" and result["confidence"] >= 0.6
        slow = frames(standing(0, 2.0) + [(2.0 + i * 0.4, 0.4 + i * 0.05, 46 + i * 5) for i in range(1, 9)]
                      + lying(5.6, 9.0))
        assert fall.classify(slow)["classification"] == "LYING_DOWN"
        recovered = frames(standing(0, 2.0) + drop + lying(2.8, 3.4) + standing(3.6, 5.0))
        assert fall.classify(recovered)["classification"] == "RECOVERED"
        brief = frames(standing(0, 2.0) + drop + lying(2.8, 3.2))
        assert fall.classify(brief)["classification"] == "PENDING_OBSERVATION"
        assert fall.classify(frames(standing(0, 5)))["classification"] == "NO_FALL"
        assert fall.classify(frames(standing(0, 2.0) + drop + lying(2.8, 6.0), conf=0.2))["classification"] == "INSUFFICIENT_DATA"
        for bad in ([], [{"t": 0, "torso_y": 2, "torso_angle": 0, "confidence": 1}],
                    [{"t": 1, "torso_y": 0.5, "torso_angle": 0, "confidence": 1},
                     {"t": 0.5, "torso_y": 0.5, "torso_angle": 0, "confidence": 1}]):
            assert fall.classify(bad)["success"] is False
        print("Fall detection passed.")

        # ------------------------------------------
        # 3.9 / 3.10 / 3.11 Escalation, contact workflow, event lifecycle
        # ------------------------------------------
        print("\n[3.9-3.11] Escalation and lifecycle...")
        escalation = SafetyEscalationService()
        assert escalation.request_escalation(smoke_id, 1, "Owner")["success"] is False  # review first
        events.review_event(smoke_id, "CONFIRMED", reviewer="Owner")
        queued = escalation.request_escalation(smoke_id, 1, "Owner")
        assert queued["success"] and queued["external_contact_attempted"] is False
        esc_id = queued["escalation"]["id"]
        assert escalation.request_escalation(smoke_id, 1, "Owner")["success"] is False  # no duplicates
        attempt = escalation.record_simulated_contact_attempt(esc_id, "PRIMARY_CONTACT", "CALL", "NO_ANSWER", "Owner")
        assert attempt["success"] and attempt["contact_attempt"]["result"] == "SIMULATED_NO_ANSWER"
        attempt = escalation.record_simulated_contact_attempt(esc_id, "SECONDARY_CONTACT", "TEXT", "CONNECTED", "Owner")
        assert attempt["success"]
        assert escalation.record_simulated_contact_attempt(esc_id, "NEIGHBOUR", "CALL", "CONNECTED", "Owner")["success"] is False
        assert len(escalation.list_contact_attempts(esc_id)["attempts"]) == 2
        acked = escalation.acknowledge(esc_id, "Owner")
        assert acked["success"] and acked["escalation"]["status"] == "ACKNOWLEDGED"
        assert SafetyEscalationService(mode="REAL").request_escalation(smoke_id, 1, "Owner")["success"] is False

        assert events.acknowledge_event(smoke_id, "Owner")["event"]["status"] == "ACKNOWLEDGED"
        assert events.close_event(smoke_id, "Owner", note="Burnt toast.")["event"]["status"] == "CLOSED"
        assert events.acknowledge_event(smoke_id, "Owner")["success"] is False  # closed stays closed
        scream_id = created[1]
        assert events.close_event(scream_id, "Owner")["success"] is False  # must be reviewed first
        print("Escalation and lifecycle passed.")

        # ------------------------------------------
        # 3.12 Night presence / movement watch
        # ------------------------------------------
        print("\n[3.12] Night monitoring...")
        night = NightMonitoringService(events)
        assert night.update_settings(True, "00:00", "00:00", True, False)["success"] is False
        assert night.update_settings(True, "00:00", "23:59", True, False)["success"]
        moved = record(night.record_simulated_observation("MOVEMENT", 0.7))
        assert moved["event"]["event_type"] == "NIGHT_MOVEMENT" and moved["operator_attention_recommended"] is True
        presence = record(night.record_simulated_observation("PERSON_PRESENCE", 0.7))
        assert presence["operator_attention_recommended"] is False  # per alert rule
        assert night.record_simulated_observation("NO_ACTIVITY", 0.9)["event"] is None
        night.update_settings(False, "22:00", "06:00", True, True)
        assert night.record_simulated_observation("MOVEMENT", 0.7)["success"] is False  # disabled
        print("Night monitoring passed.")

        # ------------------------------------------
        # 3.13 Safety event database & audit trail
        # ------------------------------------------
        print("\n[3.13] Audit trail...")
        history = events.get_audit_history(smoke_id)["history"]
        actions = [row["action"] for row in history]
        print(actions)
        assert actions[0] == "OBSERVATION_RECORDED" and "CLOSED" in actions and len(actions) >= 4
        listing = events.list_events(limit=500)
        assert listing["success"] and listing["count"] >= len(created)
        assert events.list_events(status="CLOSED")["count"] >= 1
        assert events.record_observation("OTHER", "LOW", float("nan"), "X")["success"] is False
        print("Audit trail passed.")

        # ------------------------------------------
        # API wiring for detectors
        # ------------------------------------------
        print("\n[API] Detector routes...")
        from fastapi.testclient import TestClient
        from backend.api import create_app

        class Runtime:
            running = True
            services = {"detection_pipeline": DetectionPipeline(events), "safety_events": events,
                        "smoke_alarm_detector": SmokeAlarmT3Detector(), "fall_detector": FallDetector()}
            proactive_scheduler = None

        token = "s" * 40
        client = TestClient(create_app(runtime=Runtime(), api_token=token))
        headers = {"Authorization": "Bearer " + token}
        response = client.post("/api/v1/safety/detect/smoke-alarm", headers=headers,
                               json={"audio_wav_base64": base64.b64encode(wav_bytes(t3_group() * 2)).decode()})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["analysis"]["detected"] and body["decision"]["decision"] == "RECORDED"
        created.append(body["decision"]["event"]["id"])
        response = client.post("/api/v1/safety/detect/fall", headers=headers, json={"frames": sequence})
        body = response.json()
        assert body["analysis"]["fall_suspected"] and body["decision"]["severity"] in {"HIGH", "CRITICAL"}
        created.append(body["decision"]["event"]["id"])
        response = client.post("/api/v1/safety/detections", headers=headers,
                               json={"detection_type": "CRASH", "confidence": 0.9})
        assert response.json()["decision"] == "RECORDED"
        created.append(response.json()["event"]["id"])
        assert client.post("/api/v1/safety/detections", headers=headers,
                           json={"detection_type": "ALIENS", "confidence": 0.9}).status_code == 422
        assert client.get("/api/v1/safety/detections/status", headers=headers).json()["automatic_alerts"] is False
        print("Detector routes passed.")

        print("\nALL SAFETY & SECURITY TESTS PASSED.")

    finally:
        for event_id in created:
            try:
                events.delete_event(event_id)
            except Exception:
                pass


if __name__ == "__main__":
    run_tests()
