"""Step-by-step check of the REAL Misty 2 (roadmap 13.7). Not part of the offline suite.

Run from the project folder, with Misty on the same Wi-Fi and MISTY_IP in .env:
    python -m tests.hardware_misty_manual read      # read-only: connection, battery, version
    python -m tests.hardware_misty_manual visual    # LED colours + face expressions, then back to neutral
    python -m tests.hardware_misty_manual speech    # Misty says one short sentence; volume/stop tested
    python -m tests.hardware_misty_manual listen    # light turns blue: speak for 6 s, see what Misty heard
    python -m tests.hardware_misty_manual move --i-am-watching
        # tiny left/right turns at the capped speed. Clear the floor around Misty first.
    python -m tests.hardware_misty_manual doa       # no driving: which way is "front" for voices and faces
    python -m tests.hardware_misty_manual vision    # camera: stand in view, then sit/lie; prints posture and mood
    python -m tests.hardware_misty_manual pet --i-am-watching
        # say "Hello Misty" from Misty's side: it turns its head/body towards you
"""

import sys
import time

from config import Config
from robot.misty_real import MistyRealRobot


def step(label, ok):
    print(f"  {'OK  ' if ok else 'FAIL'} {label}")
    return ok


def _mic_free():
    """Misty can only record one thing at a time."""
    import requests as _requests
    try:
        if _requests.get("http://127.0.0.1:8000/health", timeout=1).ok:
            raise SystemExit("MistyCare is running and already using Misty's microphone. "
                             "Stop it (Ctrl+C in its terminal) and run this check again.")
    except _requests.RequestException:
        pass


def _voice_from(robot, feed, where, seconds=4):
    """Record while the person talks from one side; return the strongest direction seen."""
    input(f"  Stand about 1 m to Misty's {where} and press Enter, then talk/count for {seconds} s...")
    feed.speech = None
    robot.record_audio(seconds)  # source tracking reports while Misty records
    speech, last = feed.speech, feed.last_doa
    if speech:
        print(f"    {where}: voice peak at {speech[0]:.0f} deg (strength {speech[1]:.0f}); "
              f"Misty's own estimate {last and last.get('speech_degree')}")
        return speech[0]
    print(f"    {where}: no voice direction received")
    return None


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
            _mic_free()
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
        elif stage == "doa":
            _mic_free()
            from assistant.pet_behaviour import wrap
            from robot.misty_sensors import MistySensorFeed
            feed = MistySensorFeed(robot.pubsub_url)
            feed.start()
            time.sleep(2)
            results.append(step("sensor feed connected", feed.connected))
            front = _voice_from(robot, feed, "front")
            left = _voice_from(robot, feed, "left (Misty's own left)")
            results.append(step("voice directions received", front is not None and left is not None))
            if front is not None and left is not None:
                print("\n  Put these in .env:")
                print(f"    DOA_FRONT_DEGREES={front:.0f}")
                print(f"    DOA_LEFT_IS_POSITIVE={'true' if wrap(left - front) > 0 else 'false'}")
            results.append(step("face detection on", robot.set_face_detection(True)))
            input("  Stand in front of Misty's camera, then step a little to Misty's LEFT, and press Enter...")
            time.sleep(2)
            face = feed.recent_face(max_age=3)
            results.append(step("face seen", face is not None))
            if face:
                print(f"    face bearing {face['bearing']:.1f}, elevation {face['elevation']:.1f}")
                print(f"    FACE_LEFT_IS_POSITIVE={'true' if face['bearing'] > 0 else 'false'}")
            print(f"  IMU yaw now: {feed.yaw}")
            results.append(step("IMU yaw received", feed.yaw is not None))
            feed.stop()
        elif stage == "pet":
            if "--i-am-watching" not in sys.argv:
                raise SystemExit("This stage turns Misty. Add --i-am-watching and clear the area first.")
            _mic_free()
            from assistant.pet_behaviour import PetBehaviour
            from robot.misty_sensors import MistySensorFeed
            feed = MistySensorFeed(robot.pubsub_url)
            feed.start()
            time.sleep(2)
            pet = PetBehaviour(robot, feed, doa_front=Config.DOA_FRONT_DEGREES,
                               doa_left_positive=Config.DOA_LEFT_IS_POSITIVE,
                               face_left_positive=Config.FACE_LEFT_IS_POSITIVE)
            input("  Stand at Misty's side about 1 m away, press Enter, then say \"Hello Misty\"...")
            robot.record_audio(4)
            print(f"  voice angle (+ = Misty's left): {pet.voice_angle()}")
            print(f"  front clearance: {feed.clearance('front')}")
            results.append(step("turned towards the voice", pet.turn_to_voice()))
            print("  " + " | ".join(pet.log))
            feed.stop()
        elif stage == "vision":
            from assistant.vision import VisionModels
            models = VisionModels(Config.BASE_DIR / Config.VISION_MODEL_DIR)
            print("  Stand 1-2 m in front of Misty. 10 pictures, one a second (nothing is saved).")
            seen = 0
            for i in range(10):
                started = time.time()
                jpeg = robot.take_picture()
                if not jpeg:
                    results.append(step(f"picture {i + 1}", False))
                    continue
                grabbed = time.time() - started
                analysis = models.analyse(jpeg)
                pose, emotion = (analysis or {}).get("pose"), (analysis or {}).get("emotion")
                seen += bool(pose or emotion)
                print(f"    {i + 1:2d}: picture {grabbed:.2f} s, analysis {time.time() - started - grabbed:.2f} s | "
                      f"pose {pose and (pose['torso_angle'], pose['confidence'])} | "
                      f"mood {emotion and (emotion['label'], emotion['score'])}")
                time.sleep(max(0, 1 - (time.time() - started)))
            results.append(step("pictures from Misty's camera", True))
            results.append(step("a person was seen", seen > 0))
            print("  torso angle: about 0 = upright, 90 = lying down")
        elif stage == "objects":
            # Misty's on-board object detector (2026-12-09): real time, results over the WebSocket.
            from robot.misty_sensors import MistySensorFeed
            feed = MistySensorFeed(robot.pubsub_url)
            feed.start()
            time.sleep(2)
            results.append(step("sensor feed connected", feed.connected))
            results.append(step("object detection started on Misty", robot.set_object_detection(True)))
            print("  Hold a cup or bottle in front of Misty, or stand 1-2 m away. Watching for 15 s...")
            seen = {}
            for _ in range(15):
                time.sleep(1)
                for label, item in feed.recent_objects(max_age=2).items():
                    seen[label] = max(seen.get(label, 0), item.get("confidence") or 0)
                print("    now:", ", ".join(feed.recent_objects(max_age=2)) or "-")
            results.append(step("objects recognised", bool(seen)))
            print(f"  recognised: {seen}")
            print(f"  face detection still on (re-started): {robot.set_face_detection(True)}")
            feed.stop()
        elif stage != "read":
            raise SystemExit("Stage must be read, visual, speech, listen, move, doa, vision, objects or pet.")
    finally:
        robot.stop()  # always leave Misty stopped
    passed = sum(results)
    print(f"\n{passed}/{len(results)} steps OK")
    raise SystemExit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
