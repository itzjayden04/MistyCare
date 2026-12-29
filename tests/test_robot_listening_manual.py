# ==========================================
# AISTYCARE - ROBOT LISTENING TEST (OFFLINE)
# Roadmap 8.6 + 7.3
# ==========================================
#
# Fake Aisty HTTP session and fake recognizer/companion: no robot,
# microphone or AI call is used.

import base64
import io
import struct
import wave

from robot.misty_real import MistyRealRobot
from scripts.talk_to_misty import is_wake_phrase, listen_once, wake_loop
from speech.audio_convert import to_mono_pcm16


def make_wav(tag, bits, channels, rate=48000, frames=480, level=0.5):
    if tag == 3:
        sample = struct.pack("<f", level)
    else:
        sample = int(level * (2 ** (bits - 1))).to_bytes(bits // 8, "little", signed=True)
    data = sample * channels * frames
    block = channels * bits // 8
    fmt = struct.pack("<HHIIHH", tag, channels, rate, rate * block, block, bits)
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


class Response:
    def __init__(self, result):
        self.result = result

    def raise_for_status(self):
        pass

    def json(self):
        return {"result": self.result, "status": "Success"}


class Session:
    def __init__(self, audio):
        self.audio, self.calls = audio, []

    def request(self, method, url, json=None, timeout=None):
        path = url.split(":80", 1)[1]
        self.calls.append((method, path))
        if path == "/api/device":
            return Response({"robotVersion": "x"})
        if method == "GET" and path.startswith("/api/audio?"):
            return Response({"base64": base64.b64encode(self.audio).decode()})
        return Response(True)


class Pipeline:
    def process(self, audio, conversation_id=None, speak_response=False):
        with wave.open(io.BytesIO(audio)) as wav:
            assert (wav.getnchannels(), wav.getsampwidth()) == (1, 2)
        assert speak_response is True
        return {"success": True, "outcome": "RESPONDED", "transcript": "hello",
                "conversation": {"response": "Hi!", "conversation_id": 5}}


def run_tests():
    print("TEST: ROBOT LISTENING (offline)")

    for tag, bits, channels in ((1, 16, 1), (1, 16, 2), (1, 24, 2), (1, 32, 4), (3, 32, 2)):
        with wave.open(io.BytesIO(to_mono_pcm16(make_wav(tag, bits, channels)))) as wav:
            assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 48000)
            assert wav.getnframes() == 480
            value = struct.unpack("<h", wav.readframes(1))[0]
            assert abs(value - 16384) <= 2, (tag, bits, channels, value)
    for bad in (b"", b"junk" * 10, make_wav(1, 8, 1)):
        try:
            to_mono_pcm16(bad)
            raise AssertionError("bad audio accepted")
        except ValueError:
            pass
    print("Audio conversion passed.")

    session = Session(make_wav(1, 16, 2))
    robot = MistyRealRobot("10.0.0.5", session=session)
    assert robot.record_audio(2) is None  # not connected yet
    assert robot.connect()
    session.calls.clear()
    assert robot.record_audio(2, sleep=lambda s: None) == session.audio
    methods = [(m, p.split("?")[0]) for m, p in session.calls]
    assert methods == [("POST", "/api/audio/record/start"), ("POST", "/api/audio/record/stop"),
                       ("GET", "/api/audio"), ("DELETE", "/api/audio")]
    names = {p.split("FileName=")[1].split("&")[0] for m, p in session.calls if "FileName=" in p}
    assert len(names) == 1  # one file per recording, read and deleted
    assert robot.record_audio(60) is None
    # Continuous listening (2026-12-09): the light is put back when the clip stops, and the
    # download happens later so the next clip can start straight away.
    session.calls.clear()
    lights = []
    fetch = robot.record_audio(2, sleep=lambda s: None, on_started=lambda: lights.append("start"),
                               on_stopped=lambda: lights.append("stop"), fetch_later=True)
    assert callable(fetch) and lights == ["start", "stop"]
    assert [(m, p.split("?")[0]) for m, p in session.calls] == [("POST", "/api/audio/record/start"),
                                                                ("POST", "/api/audio/record/stop")]
    assert not robot._mic_lock.locked()  # microphone free for the next clip
    assert fetch() == session.audio and [m for m, _ in session.calls[-2:]] == ["GET", "DELETE"]
    print("Recording passed.")

    robot.record_audio = lambda seconds: session.audio
    conversation_id, result = listen_once(robot, Pipeline(), 2, None)
    assert conversation_id == 5 and result["outcome"] == "RESPONDED"
    print("Push-to-talk turn passed.")

    for text in ("hello ice tea", "Hello, Aisty!", "um hi icy", "hey eyes the", "hello i see", "hello way i stay",
                 "hello ice tea tell me a joke", "hello i see please"):
        assert is_wake_phrase(text), text
    for text in ("", None, "aisty", "hello", "hello misty", "hello i see you are home", "hello i stay here today",
                 "i would like some ice tea", "hello it is nice to see you", "hello i am fine thank you"):
        assert not is_wake_phrase(text), text

    class Recognizer:
        def __init__(self):
            self.heard = ["", "what a nice day", "hello ice tea", "private chat"]

        def transcribe_wav(self, audio):
            return {"success": True, "transcript": self.heard.pop(0)}

    class Speech:
        said = []

        def speak(self, text):
            self.said.append(text)
            return {"success": True, "estimated_duration_seconds": 1.0}

    turns = []

    class Counting(Pipeline):
        def process(self, audio, **kwargs):
            turns.append(kwargs)
            return super().process(audio, **kwargs)

    speech = Speech()
    robot.record_audio = lambda seconds: session.audio
    assert wake_loop(robot, Recognizer(), speech, Counting(), 2, sleep=lambda s: None, max_windows=4) == 5
    assert speech.said == ["Yes?"] and len(turns) == 1  # only the wake phrase starts a turn
    robot.record_audio = lambda seconds: None
    assert wake_loop(robot, Recognizer(), speech, Pipeline(), 2, sleep=lambda s: None) is None  # 3 failures stop it
    print("Wake word passed.")

    print("ALL ROBOT LISTENING TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
