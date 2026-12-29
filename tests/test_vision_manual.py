# ==========================================
# AISTYCARE - CAMERA SAFETY AND MOOD TEST (OFFLINE)
# Owner approval 2026-12-08 ("OK camera")
# ==========================================

from pathlib import Path

from assistant.vision import VisionService


class Pipeline:
    def __init__(self):
        self.ingested = []

    def ingest(self, kind, confidence, source, zone=None):
        self.ingested.append((kind, confidence, source))
        return {"decision": "RECORDED"}


def pose(angle, y, confidence=0.9):
    return {"pose": {"torso_angle": angle, "torso_y": y, "confidence": confidence}, "emotion": None}


def face(label, score=0.9):
    return {"pose": None, "emotion": {"label": label, "score": score, "scores": {}}}


def make():
    pipeline, moods = Pipeline(), []
    vision = VisionService(object(), detection_pipeline=pipeline, on_mood=moods.append, clock=lambda: 0)
    return vision, pipeline, moods


def run_tests():
    print("TEST: CAMERA SAFETY AND MOOD")

    # 1. Fall at Aisty's real frame rate (~1 picture / 1.7 s): upright, then lying lower for 8 s+.
    vision, pipeline, moods = make()
    t = 0.0
    for _ in range(4):
        assert vision.observe(pose(5, 0.45), t) == []
        t += 1.7
    events = []
    for _ in range(6):  # lying: 0, 1.7 ... 8.5 s
        events += vision.observe(pose(85, 0.8), t)
        t += 1.7
    assert events == ["FALL_SUSPECTED"], events
    assert pipeline.ingested == [("FALL_SUSPECTED", 0.75, "MISTY_CAMERA_POSE")]
    assert vision.last["posture"] == "lying"
    # Reported once, not every frame (2-minute hold).
    assert vision.observe(pose(85, 0.8), t) == [] and len(pipeline.ingested) == 1
    print("Slow-frame fall passed.")

    # 2. Fast fall seen frame by frame -> the temporal FallDetector catches it sooner.
    vision, pipeline, _ = make()
    t = 0.0
    for angle, y in ((5, 0.4), (5, 0.4), (10, 0.42), (80, 0.75), (85, 0.8), (85, 0.8), (85, 0.8), (85, 0.8)):
        vision.observe(pose(angle, y), t)
        t += 0.5
    assert pipeline.ingested and pipeline.ingested[0][0] == "FALL_SUSPECTED"
    print("Fast fall passed.")

    # 3. Not a fall: lying down where Aisty never saw the person upright, bending, low confidence,
    #    lying at the same height (e.g. reclining on a sofa).
    vision, pipeline, moods = make()
    for i in range(10):
        vision.observe(pose(85, 0.8), i * 1.7)
    assert not pipeline.ingested
    vision, pipeline, _ = make()
    for i in range(10):
        vision.observe(pose(50, 0.6), i * 1.7)  # bending
    vision.observe(pose(85, 0.9, confidence=0.2), 20)  # unreliable keypoints are ignored
    assert not pipeline.ingested and vision.last["posture"] is None
    vision, pipeline, _ = make()
    vision.observe(pose(5, 0.7), 0)
    for i in range(1, 8):
        vision.observe(pose(85, 0.72), i * 1.7)  # lay back at the same height
    assert not pipeline.ingested
    # Getting back up clears the lying timer.
    vision.observe(pose(5, 0.5), 20)
    assert vision._lying_since is None
    print("False-alarm guards passed.")

    # 4. Lying still for 2 minutes without a fall -> one gentle check, not an alarm.
    vision, pipeline, moods = make()
    for i in range(0, 130, 2):
        vision.observe(pose(85, 0.8), float(i))
    assert moods == ["LYING_STILL"] and not pipeline.ingested
    print("Lying still check passed.")

    # 5. Mood: mostly sad/fearful faces -> one check-in (30 min hold); happy -> smile back.
    vision, _, moods = make()
    for i, label in enumerate(("neutral", "sad", "sad", "fear", "sad", "sad")):
        vision.observe(face(label), float(i))
    assert moods == ["UPSET"]
    vision.observe(face("happy", 0.9), 100.0)
    assert moods == ["UPSET", "HAPPY"]
    vision.observe(face("happy", 0.95), 200.0)
    assert moods == ["UPSET", "HAPPY"]  # smile back at most every 10 minutes
    vision.observe(face("happy", 0.6), 900.0)
    assert moods == ["UPSET", "HAPPY"]  # not clearly happy
    assert vision.last == {"time": 900.0, "person": True, "posture": None, "mood": "happy"}
    # Busy talking with Aisty -> no mood interruptions.
    vision, _, moods = make()
    vision.busy_provider = lambda: True
    for i in range(5):
        vision.observe(face("sad"), float(i))
    assert moods == []
    print("Mood cues passed.")

    # 6. Service plumbing: needs a camera; step() handles a missing picture.
    class NoCamera:
        pass

    assert VisionService(NoCamera()).start()["success"] is False

    class Camera:
        calls = 0

        def take_picture(self, width=640, height=480):
            Camera.calls += 1
            assert (width, height) == (320, 240)  # small pictures keep Aisty responsive
            return None

    now = [0.0]
    service = VisionService(Camera(), models_factory=lambda: None, clock=lambda: now[0])
    assert service.step() is None and service.error == "No picture from Aisty's camera."
    assert service.step() is None and Camera.calls == 1  # backs off 10 s after a failed picture
    for _ in range(4):
        now[0] += 11
        service.step()
    assert Camera.calls == 5
    now[0] += 11
    service.step()
    assert Camera.calls == 5  # 5 failures in a row: waits a full minute
    now[0] += 50
    service.step()
    assert Camera.calls == 6

    class Models:
        def analyse(self, jpeg):
            return {"pose": {"torso_angle": 3, "torso_y": 0.4, "confidence": 0.9}, "emotion": None}

    class Camera2:
        def take_picture(self, width=640, height=480):
            return b"jpeg"

    service = VisionService(Camera2(), models_factory=Models)
    assert service.step() == [] and service.frames == 1 and service.last["posture"] == "upright"
    status = service.get_status()
    assert "never saved" in status["privacy"] and status["error"] is None
    print("Service plumbing passed.")

    # 7. Real models (if downloaded): load and analyse a picture with nobody in it.
    model_dir = Path(__file__).resolve().parent.parent / "models" / "vision"
    if (model_dir / "emotion-ferplus-8.onnx").exists():
        import cv2
        import numpy as np
        from assistant.vision import VisionModels
        models = VisionModels(model_dir)
        ok, jpeg = cv2.imencode(".jpg", np.full((480, 640, 3), 128, np.uint8))
        assert models.analyse(jpeg.tobytes()) == {"pose": None, "emotion": None}
        assert models.analyse(b"not a jpeg") is None
        print("Real models passed.")
    else:
        print("Real models skipped (models/vision not downloaded).")

    # 8. Assistant turns cues into a spoken check-in that it listens to.
    from assistant.misty_assistant import MistyAssistant
    from assistant.timeline import TaskTimeline
    from robot.simulation import MistySimulation
    from speech.speech_output import SpeechOutputService
    robot = MistySimulation()
    robot.connect()
    speech = SpeechOutputService(robot)
    speech.initialize()
    said = []
    original = speech.speak
    speech.speak = lambda text: (said.append(text), original(text))[1]
    timeline = TaskTimeline()
    assistant = MistyAssistant(robot, None, speech, timeline, sleep=lambda s: None)
    task = assistant.handle_mood("UPSET")
    assert task["kind"] == "WELLBEING_CHECK" and task["tier"] == 2
    assistant.step()
    assert said[-1].endswith("Are you okay?") and assistant.is_awake()  # listens for the answer
    assert assistant.last_question_at is not None
    assert assistant.handle_mood("HAPPY") is None
    assert assistant.handle_mood("SOMETHING_ELSE") is None
    print("Assistant check-in passed.")
    print("ALL CAMERA SAFETY AND MOOD TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
