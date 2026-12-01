# ==========================================
# MISTYCARE - SPEECH & VOICE INTELLIGENCE TEST
# Roadmap 7.1 - 7.6
# ==========================================
#
# Offline. Audio is synthesized in memory; the Vosk recognizer is replaced
# by a fake backend, the robot is the simulation, and the companion is a
# fake, so no model download, microphone or AI call is needed.

import base64
import io
import json
import math
import struct
import wave

from robot.simulation import MistySimulation
from speech import (
    SpeechInteractionManager,
    SpeechOutputService,
    SpeechToTextService,
    VoiceActivityDetector,
    VoiceInteractionPipeline,
)


# ------------------------------------------
# Helpers
# ------------------------------------------

def make_wav(segments, rate=16000, channels=1, width=2):
    """segments: list of (seconds, amplitude). amplitude 0 = silence."""
    samples = []
    for seconds, amplitude in segments:
        for i in range(int(seconds * rate)):
            samples.append(int(amplitude * math.sin(2 * math.pi * 220 * i / rate)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        if width == 2:
            frames = b"".join(struct.pack("<h", s) for s in samples for _ in range(channels))
        else:
            frames = bytes(128 for _ in samples for _ in range(channels))
        wav.writeframes(frames)
    return buffer.getvalue()


SPEECH_WAV = make_wav([(0.3, 0), (1.0, 8000), (0.3, 0)])
SILENT_WAV = make_wav([(1.0, 0)])


class FakeVosk:
    """Stand-in for the ``vosk`` module."""

    def __init__(self, result=None, fail_model=False, fail_recognize=False):
        self.result = result if result is not None else {
            "text": "hello misty",
            "result": [{"word": "hello", "conf": 0.9}, {"word": "misty", "conf": 0.8}],
        }
        self.fail_model = fail_model
        self.fail_recognize = fail_recognize
        self.bytes_received = 0
        backend = self

        class Model:
            def __init__(self, path):
                if backend.fail_model:
                    raise RuntimeError("C:/secret/path/model missing")
                self.path = path

        class KaldiRecognizer:
            def __init__(self, model, rate):
                self.rate = rate

            def SetWords(self, flag):
                pass

            def AcceptWaveform(self, chunk):
                if backend.fail_recognize:
                    raise RuntimeError("decoder crashed")
                backend.bytes_received += len(chunk)
                return False

            def FinalResult(self):
                return json.dumps(backend.result)

        self.Model = Model
        self.KaldiRecognizer = KaldiRecognizer


class FakeCompanion:
    def __init__(self, result=None):
        self.result = result or {"success": True, "conversation_id": 7, "response": "**Hi** there!",
                                 "speech_text": "Hi there!"}
        self.calls = []
        self.before_return = None

    def chat(self, message, conversation_id=None, speak_response=False):
        self.calls.append((message, conversation_id, speak_response))
        if self.before_return:
            self.before_return()
        return dict(self.result)


def stt(**kwargs):
    service = SpeechToTextService(model_path="models/fake", backend=kwargs.pop("backend", FakeVosk()), **kwargs)
    assert service.initialize()["success"] is True
    return service


def robot():
    sim = MistySimulation()
    assert sim.connect() is True
    return sim


def run_tests():

    print("\n==========================================")
    print("TEST: SPEECH & VOICE INTELLIGENCE (7.1 - 7.6)")
    print("==========================================\n")

    # ------------------------------------------
    # TEST 1 (7.1): Speech-to-text
    # ------------------------------------------

    print("[TEST 1] Speech-to-text...")

    assert SpeechToTextService().initialize()["success"] is False  # no model configured
    failing = SpeechToTextService(model_path="x", backend=FakeVosk(fail_model=True)).initialize()
    assert failing["success"] is False and "secret" not in str(failing)

    backend = FakeVosk()
    service = stt(backend=backend)
    result = service.transcribe_wav(SPEECH_WAV)
    print(result)
    assert result["success"] is True
    assert result["transcript"] == "hello misty"
    assert result["confidence"] == 0.85
    assert result["recognition_status"] == "TRANSCRIBED"
    assert abs(result["duration_seconds"] - 1.6) < 0.01
    assert backend.bytes_received == int(1.6 * 16000) * 2  # every sample was fed

    # Input validation and recognition errors.
    for bad, fragment in ((b"", "between"), (b"not a wav", "readable WAV"), ("text", "WAV bytes"),
                          (make_wav([(0.5, 5000)], channels=2), "mono"),
                          (make_wav([(0.5, 5000)], rate=6000), "sample rate"),
                          (b"x" * 4_000_001, "between")):
        result = service.transcribe_wav(bad)
        assert result["success"] is False and fragment in result["error"], (fragment, result)

    crashing = stt(backend=FakeVosk(fail_recognize=True))
    result = crashing.transcribe_wav(SPEECH_WAV)
    assert result == {"success": False, "error": "Offline speech transcription failed."}

    assert stt(backend=FakeVosk({"text": "  "})).transcribe_wav(SPEECH_WAV)["recognition_status"] == "NO_SPEECH_RECOGNIZED"
    low = stt(backend=FakeVosk({"text": "mumble", "result": [{"conf": 0.2}]})).transcribe_wav(SPEECH_WAV)
    assert low["recognition_status"] == "LOW_CONFIDENCE"
    garbage = stt(backend=FakeVosk({"text": 5})).transcribe_wav(SPEECH_WAV)
    assert garbage["success"] is False

    status = service.get_status()
    print(status)
    assert status["audio_retained"] is False
    assert status["statistics"]["transcribed"] == 1 and status["statistics"]["errors"] == 6
    assert status["statistics"]["real_time_factor"] is not None
    assert SpeechToTextService().transcribe_wav(SPEECH_WAV)["success"] is False  # uninitialized

    print("Speech-to-text passed.")

    # ------------------------------------------
    # TEST 2 (7.2): Text-to-speech, voice settings and playback
    # ------------------------------------------

    print("\n[TEST 2] Text-to-speech...")

    now = [100.0]
    sim = robot()
    output = SpeechOutputService(sim, clock=lambda: now[0])
    assert output.initialize()["success"] is True

    spoken = output.speak("One two three four five six seven eight nine ten.")
    print(spoken)
    assert spoken["success"] is True
    assert spoken["estimated_duration_seconds"] == 4.3  # 10 words at 150 wpm + 0.3 s
    assert output.get_playback_state()["state"] == "SPEAKING"
    now[0] += 5
    assert output.get_playback_state()["state"] == "IDLE"

    assert output.speak("   ")["success"] is False
    assert output.speak("x" * 4001)["success"] is False

    configured = output.configure_voice(speech_rate=1.5, volume=60)
    assert configured["success"] is True
    assert configured["voice"] == {"speech_rate": 1.5, "pitch": 1.0, "volume": 60}
    assert sim.get_status()["voice"] == {"speech_rate": 1.5, "pitch": 1.0, "volume": 60}
    assert output.speak("One two three four five six seven eight nine ten.")["estimated_duration_seconds"] == 2.97
    for bad in ({"speech_rate": 3}, {"pitch": 0.1}, {"volume": 101}, {"volume": 50.5}, {"speech_rate": True}):
        assert output.configure_voice(**bad)["success"] is False, bad
    assert output.voice["volume"] == 60  # unchanged after rejected updates

    assert output.stop()["success"] is True
    assert output.get_playback_state()["state"] == "IDLE"
    assert sim.current_speech == "STOPPED"

    sim.disconnect()
    assert output.speak("Hello")["success"] is False  # backend rejects while disconnected
    assert output.configure_voice(volume=10)["success"] is False

    class Exploding:
        def speak(self, text):
            raise RuntimeError("leaked utterance: " + text)
    boom = SpeechOutputService(Exploding())
    result = boom.speak("private words")
    assert result["success"] is False and "private" not in str(result)
    assert boom.stop()["success"] is False  # no stop support

    print("Text-to-speech passed.")

    # ------------------------------------------
    # TEST 3 (7.4): Voice activity detection
    # ------------------------------------------

    print("\n[TEST 3] Voice activity detection...")

    vad = VoiceActivityDetector()
    result = vad.analyze_wav(make_wav([(0.5, 0), (1.0, 6000), (0.6, 0), (0.6, 6000), (0.3, 0)]))
    print(result["segments"])
    assert result["success"] is True and result["audio_retained"] is False
    assert len(result["segments"]) == 2
    first, second = result["segments"]
    assert abs(first["start_seconds"] - 0.5) <= 0.03 and abs(first["end_seconds"] - 1.5) <= 0.03
    assert abs(second["start_seconds"] - 2.1) <= 0.03

    assert vad.analyze_wav(SILENT_WAV)["segments"] == []
    # A blip shorter than min_speech_frames is ignored.
    assert vad.analyze_wav(make_wav([(0.3, 0), (0.05, 9000), (0.3, 0)]))["segments"] == []
    # Short pauses inside speech are bridged into one segment.
    assert len(vad.analyze_wav(make_wav([(0.5, 6000), (0.1, 0), (0.5, 6000)]))["segments"]) == 1
    # Stereo is accepted.
    assert len(vad.analyze_wav(make_wav([(0.5, 6000)], channels=2))["segments"]) == 1
    for bad in (b"", b"junk", make_wav([(0.5, 5000)], width=1)):
        assert vad.analyze_wav(bad)["success"] is False
    for kwargs in ({"threshold": 0}, {"frame_duration_ms": 5}, {"min_speech_frames": 0}):
        try:
            VoiceActivityDetector(**kwargs)
            raise AssertionError(kwargs)
        except ValueError:
            pass

    print("Voice activity detection passed.")

    # ------------------------------------------
    # TEST 4 (7.5): Speech interaction management
    # ------------------------------------------

    print("\n[TEST 4] Speech interaction management...")

    clock = [0.0]
    stops = []
    manager = SpeechInteractionManager(timeout_seconds=30, clock=lambda: clock[0],
                                       playback_stopper=lambda: stops.append(1) or {"success": True})
    began = manager.begin()
    interaction = began["interaction_id"]
    assert began["state"] == "LISTENING"
    assert manager.begin()["success"] is False  # one interaction at a time
    assert manager.transition(interaction, "SPEAKING")["success"] is False  # must think first
    clock[0] = 1.0
    assert manager.transition(interaction, "THINKING")["success"] is True
    clock[0] = 3.0
    assert manager.transition(interaction, "SPEAKING")["success"] is True
    interrupted = manager.interrupt()
    assert interrupted["playback_stopped"] is True and stops == [1]
    assert manager.is_cancelled(interaction) is True
    finished = manager.finish(interaction)
    print(finished)
    assert finished["timing"]["total_seconds"] == 3.0
    stages = finished["timing"]["stage_seconds"]
    assert stages["listening"] == 1.0 and stages["thinking"] == 2.0
    assert manager.get_status()["state"] == "IDLE"
    assert manager.interrupt()["success"] is False  # nothing active

    # Speech timeout: a stuck interaction expires and frees the manager.
    stuck = manager.begin()["interaction_id"]
    clock[0] += 31
    assert manager.get_status()["active"] is False
    assert manager.is_cancelled(stuck) is True
    assert manager.begin()["success"] is True

    print("Interaction management passed.")

    # ------------------------------------------
    # TEST 5 (7.3): Voice interaction pipeline
    # ------------------------------------------

    print("\n[TEST 5] Voice interaction pipeline...")

    sim = robot()
    output = SpeechOutputService(sim)
    output.initialize()

    def pipeline(companion=None, recognizer=None, with_vad=True):
        mgr = SpeechInteractionManager(playback_stopper=output.stop)
        return VoiceInteractionPipeline(
            speech_to_text=stt(backend=recognizer or FakeVosk()),
            companion=companion or FakeCompanion(),
            interaction_manager=mgr,
            speech_output=output,
            voice_activity=VoiceActivityDetector() if with_vad else None,
        ), mgr

    companion = FakeCompanion()
    pipe, mgr = pipeline(companion)
    result = pipe.process(SPEECH_WAV, conversation_id=7, speak_response=True)
    print(result)
    assert result["success"] is True and result["outcome"] == "RESPONDED"
    assert result["transcript"] == "hello misty"
    assert companion.calls == [("hello misty", 7, False)]
    assert result["conversation"]["speech"]["success"] is True
    assert result["timing"]["stage_seconds"].keys() >= {"listening", "thinking", "speaking"}
    assert mgr.get_status()["state"] == "IDLE"

    # Silence is caught by VAD before recognition or AI.
    silent_backend = FakeVosk()
    pipe, _ = pipeline(companion, recognizer=silent_backend)
    calls_before = len(companion.calls)
    result = pipe.process(SILENT_WAV, speak_response=True)
    assert result["outcome"] == "NO_SPEECH" and result["recognition_status"] == "NO_SPEECH_DETECTED"
    assert silent_backend.bytes_received == 0 and len(companion.calls) == calls_before

    # Low confidence: ask to repeat, never send uncertain text to the AI.
    pipe, _ = pipeline(companion, recognizer=FakeVosk({"text": "mumble", "result": [{"conf": 0.1}]}))
    result = pipe.process(SPEECH_WAV, speak_response=True)
    assert result["outcome"] == "LOW_CONFIDENCE"
    assert result["reply_text"] == VoiceInteractionPipeline.REPEAT_PROMPT
    assert result["speech"]["success"] is True
    assert len(companion.calls) == calls_before

    # AI failure: speak the engine's fallback line.
    failing_companion = FakeCompanion({"success": False, "error": "AI provider request failed.",
                                       "reason": "provider_failure", "retryable": True,
                                       "fallback_response": "Sorry, I'm having trouble thinking right now."})
    pipe, _ = pipeline(failing_companion)
    result = pipe.process(SPEECH_WAV, speak_response=True)
    print(result)
    assert result["outcome"] == "AI_FAILED"
    assert result["reply_text"].startswith("Sorry")
    assert result["speech"]["success"] is True
    assert result["conversation"]["retryable"] is True

    # Interruption while the AI is thinking: nothing is spoken.
    interrupting = FakeCompanion()
    pipe, mgr = pipeline(interrupting)
    interrupting.before_return = mgr.interrupt
    utterances_before = output.get_status()["utterances"]
    result = pipe.process(SPEECH_WAV, speak_response=True)
    assert result["outcome"] == "INTERRUPTED" and result["interrupted"] is True
    assert output.get_status()["utterances"] == utterances_before

    # Bad audio is a pipeline error, and the manager is always released.
    pipe, mgr = pipeline(with_vad=False)
    result = pipe.process(b"not audio")
    assert result["success"] is False
    assert mgr.get_status()["active"] is False

    # A concurrent request is refused.
    pipe, mgr = pipeline()
    mgr.begin()
    assert pipe.process(SPEECH_WAV)["success"] is False

    print("Voice pipeline passed.")

    # ------------------------------------------
    # TEST 6 (7.6): Voice optimization diagnostics
    # ------------------------------------------

    print("\n[TEST 6] Voice pipeline diagnostics...")

    pipe, _ = pipeline(FakeCompanion())
    pipe.process(SPEECH_WAV)
    pipe.process(SILENT_WAV)
    result = pipe.process(SPEECH_WAV)
    assert set(result["processing_seconds"]) >= {"voice_activity_seconds", "transcription_seconds", "ai_seconds"}
    summary = pipe.get_metrics_summary()
    print(summary)
    assert summary["interactions"] == 3
    assert summary["outcomes"] == {"RESPONDED": 2, "NO_SPEECH": 1}
    assert summary["average_total_seconds"] is not None
    status = pipe.get_status()
    assert status["voice_activity_gating"] is True and status["speech_to_text_available"] is True
    assert "hello" not in str(status)  # no transcript text in diagnostics

    print("Voice diagnostics passed.")

    # ------------------------------------------
    # TEST 7: API wiring
    # ------------------------------------------

    print("\n[TEST 7] API voice routes...")

    from fastapi.testclient import TestClient
    from backend.api import create_app

    class Runtime:
        running = True

    runtime = Runtime()
    api_output = SpeechOutputService(robot())
    api_output.initialize()
    api_manager = SpeechInteractionManager(playback_stopper=api_output.stop)
    runtime.services = {
        "speech_output": api_output,
        "speech_interaction": api_manager,
        "voice_pipeline": VoiceInteractionPipeline(stt(), FakeCompanion(), api_manager,
                                                   api_output, VoiceActivityDetector()),
    }
    token = "t" * 40
    client = TestClient(create_app(runtime=runtime, api_token=token))
    headers = {"Authorization": "Bearer " + token}
    body = {"audio_wav_base64": base64.b64encode(SPEECH_WAV).decode(), "speak_response": True}

    assert client.post("/api/v1/voice/chat", json=body).status_code == 401
    response = client.post("/api/v1/voice/chat", json=body, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] == "RESPONDED"
    assert client.post("/api/v1/voice/chat", json={"audio_wav_base64": "@@@"}, headers=headers).status_code == 422

    response = client.put("/api/v1/voice/settings", json={"speech_rate": 1.2, "volume": 50}, headers=headers)
    assert response.status_code == 200 and response.json()["voice"]["volume"] == 50
    assert client.put("/api/v1/voice/settings", json={"volume": 300}, headers=headers).status_code == 422
    assert client.get("/api/v1/voice/settings", headers=headers).json()["voice"]["speech_rate"] == 1.2
    assert client.post("/api/v1/voice/stop", headers=headers).status_code == 200

    print("API voice routes passed.")

    print("\nALL SPEECH & VOICE TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
