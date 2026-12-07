"""Step-by-step check of the REAL Misty 2 (roadmap 13.7). Not part of the offline suite.

Run from the project folder, with Misty on the same Wi-Fi and MISTY_IP in .env:
    python -m tests.hardware_misty_manual read      # read-only: connection, battery, version
    python -m tests.hardware_misty_manual visual    # LED colours + face expressions, then back to neutral
    python -m tests.hardware_misty_manual speech    # Misty says one short sentence; volume/stop tested
    python -m tests.hardware_misty_manual listen    # light turns blue: speak for 6 s, see what Misty heard
    python -m tests.hardware_misty_manual move --i-am-watching
        # tiny left/right turns at the capped speed. Clear the floor around Misty first.
"""

import sys
import time

from config import Config
from robot.misty_real import MistyRealRobot


def step(label, ok):
    print(f"  {'OK  ' if ok else 'FAIL'} {label}")
    return ok


def main():
    stage = sys.argv[1] if len(sys.argv) > 1 else "read"
    robot = MistyRealRobot(Config.MISTY_IP, Config.MISTY_PORT, Config.MISTY_MAX_SPEED_PERCENT)
    print(f"Misty at {Config.MISTY_IP} - stage: {stage}")
    results = [step("connect (GET /api/device)", robot.connect())]
    if not results[0]:
        raise SystemExit("Cannot reach Misty. Check MISTY_IP and that both are on the same Wi-Fi.")
    status = robot.get_status()
    print(f"  robot version {status['robot_version']}, battery {status['battery']}")

    try:
        if stage == "visual":
            for colour in ((0, 120, 255), (0, 200, 80), (255, 140, 0)):
                results.append(step(f"LED {colour}", robot.set_led(*colour)))
                time.sleep(1.0)
            for face in ("HAPPY", "CURIOUS", "LOVE", "SLEEPY", "NEUTRAL"):
                results.append(step(f"expression {face}", robot.set_expression(face)))
                time.sleep(1.5)
            results.append(step("LED off", robot.set_led(0, 0, 0)))
        elif stage == "speech":
            results.append(step("volume 60", robot.set_voice(1.0, 1.0, 60)))
            results.append(step("speak", robot.speak("Hello! I am Misty, connected to MistyCare.")))
            time.sleep(4)
            results.append(step("speak then stop", robot.speak("This sentence should be cut short. One two three four five six.")))
            time.sleep(1.2)
            results.append(step("stop speaking", robot.stop_speaking()))
        elif stage == "listen":
            try:  # Misty can only record one thing at a time.
                import requests as _requests
                if _requests.get("http://127.0.0.1:8000/health", timeout=1).ok:
                    raise SystemExit("MistyCare is running and already using Misty's microphone. "
                                     "Stop it (Ctrl+C in its terminal) and run this check again.")
            except _requests.RequestException:
                pass
            from speech import SpeechToTextService
            from speech.audio_convert import to_mono_pcm16
            stt = SpeechToTextService(Config.SPEECH_MODEL_PATH or None)
            results.append(step("speech model loaded", stt.initialize().get("success") is True))
            robot.set_led(0, 80, 255)
            print("  Light is blue: speak now for 6 seconds...")
            audio = robot.record_audio(6)
            robot.set_led(0, 0, 0)
            results.append(step("recorded from Misty's microphone", bool(audio)))
            if audio:
                heard = stt.transcribe_wav(to_mono_pcm16(audio))
                print(f"  Misty heard: {heard.get('transcript')!r} ({heard.get('recognition_status')}, "
                      f"confidence {heard.get('confidence')})")
                results.append(step("speech recognised", bool(heard.get("transcript"))))
        elif stage == "move":
            if "--i-am-watching" not in sys.argv:
                raise SystemExit("Movement needs --i-am-watching. Clear the area around Misty first.")
            print(f"  speed cap {robot.max_speed_percent}% ; each command auto-stops on Misty after 1.5 s")
            for label, angular in (("turn left", 0.5), ("turn right", -0.5)):
                print(f"  watch Misty: {label} in 3 seconds...")
                time.sleep(3)
                results.append(step(label, robot.move(0.0, angular)))
                time.sleep(1.4)  # long enough to see; Misty auto-stops at 1.5 s
                results.append(step("stop", robot.stop()))
        elif stage != "read":
            raise SystemExit("Stage must be read, visual, speech, listen or move.")
    finally:
        robot.stop()  # always leave Misty stopped
    passed = sum(results)
    print(f"\n{passed}/{len(results)} steps OK")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
