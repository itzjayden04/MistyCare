"""Push-to-talk conversation with the real Misty (roadmap 7.3 + 8.6).

    python scripts/talk_to_misty.py            # 6 seconds of listening per turn
    python scripts/talk_to_misty.py 8          # listen for 8 seconds
    python scripts/talk_to_misty.py --wake     # hands-free: say "Hello Misty"

Wake mode: while the light is green, say "Hello Misty", wait for "Yes?",
then ask your question when the light turns blue. Ctrl+C quits. The
microphone records short clips continuously; clips are deleted, and
nothing heard before the wake phrase is shown, saved or sent.

Press Enter, speak while Misty's light is blue, and Misty answers aloud.
Type q then Enter to quit. English only. Conversations are saved to your
database and sent to DeepSeek, like any other chat. Audio is not kept.
"""

import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai import CompanionInteractionService, ConversationEngine, DeepSeekClient  # noqa: E402
from config import Config  # noqa: E402
from database import DatabaseManager  # noqa: E402
from memory.communication_style import CommunicationStyleService  # noqa: E402
from memory.memory_service import MemoryService  # noqa: E402
from memory.topic_preferences import TopicPreferenceService  # noqa: E402
from memory.validated_context_pipeline import ValidatedContextPipeline  # noqa: E402
from robot.misty_real import MistyRealRobot  # noqa: E402
from speech import (SpeechInteractionManager, SpeechOutputService, SpeechToTextService,  # noqa: E402
                    VoiceInteractionPipeline)
from speech.audio_convert import to_mono_pcm16  # noqa: E402


def listen_once(robot, pipeline, seconds, conversation_id):
    """One turn. Returns (conversation_id, pipeline result or None)."""
    robot.set_led(0, 90, 255)
    robot.set_expression("CURIOUS")
    print(f"  Listening for {seconds} s - speak now...")
    recording = robot.record_audio(seconds)
    robot.set_led(255, 140, 0)
    if not recording:
        print(f"  Could not record from Misty (error: {robot.last_error}).")
        return conversation_id, None
    try:
        audio = to_mono_pcm16(recording)
    except ValueError as exc:
        print(f"  {exc}")
        return conversation_id, None
    print("  Thinking...")
    result = pipeline.process(audio, conversation_id=conversation_id, speak_response=True)
    if not result.get("success"):
        print(f"  {result.get('error')}")
        return conversation_id, result
    print(f"  You said : {result.get('transcript') or '(nothing heard)'}")
    conversation = result.get("conversation") or {}
    reply = conversation.get("response") or result.get("reply_text")
    print(f"  Misty    : {reply or '(no reply)'}")
    robot.set_expression("HAPPY" if result.get("outcome") == "RESPONDED" else "NEUTRAL")
    return conversation.get("conversation_id") or conversation_id, result


# "Hello Misty" plus the ways the small English model commonly mishears it.
WAKE_PHRASE = re.compile(
    r"\b(?:hello|hallo|hullo)\s+(?:misty|misti|mistie|missy|mister|mystery|mist|miss\s+(?:tea|t|the))\b")
WAKE_WINDOW_SECONDS = 4
WAKE_REPLY = "Yes?"


def is_wake_phrase(transcript):
    cleaned = re.sub(r"[^a-z ]+", " ", str(transcript or "").lower())
    return WAKE_PHRASE.search(" ".join(cleaned.split())) is not None


def wake_loop(robot, recognizer, speech, pipeline, seconds, sleep=time.sleep, max_windows=None):
    """Wait for "Hello Misty", then run one conversation turn; repeat."""
    conversation_id, failures, windows = None, 0, 0
    robot.set_led(0, 60, 0)
    while max_windows is None or windows < max_windows:
        windows += 1
        recording = robot.record_audio(WAKE_WINDOW_SECONDS)
        if not recording:
            failures += 1
            if failures >= 3:
                print(f"Stopping: Misty could not record (error: {robot.last_error}).")
                break
            sleep(2)
            continue
        failures = 0
        try:
            heard = recognizer.transcribe_wav(to_mono_pcm16(recording))
        except ValueError as exc:
            print(f"  {exc}")
            break
        if not is_wake_phrase(heard.get("transcript")):
            continue
        print("\nWake phrase heard.")
        spoken = speech.speak(WAKE_REPLY)
        sleep(spoken.get("estimated_duration_seconds", 1.0))
        conversation_id, result = listen_once(robot, pipeline, seconds, conversation_id)
        # Wait until Misty finishes talking so it does not hear itself.
        reply = ((result or {}).get("conversation") or {}).get("speech") or (result or {}).get("speech") or {}
        sleep(reply.get("estimated_duration_seconds", 0) + 1.0)
        robot.set_led(0, 60, 0)
        print('Waiting for "Hello Misty"...')
    return conversation_id


def main():
    wake = "--wake" in sys.argv[1:]
    numbers = [a for a in sys.argv[1:] if a.isdigit()]
    seconds = int(numbers[0]) if numbers else 6
    robot = MistyRealRobot(Config.MISTY_IP, Config.MISTY_PORT, Config.MISTY_MAX_SPEED_PERCENT)
    if not robot.connect():
        raise SystemExit(f"Cannot reach Misty at {Config.MISTY_IP}.")
    if not DatabaseManager.initialize():
        raise SystemExit("Database could not be opened.")
    recognizer = SpeechToTextService(Config.SPEECH_MODEL_PATH or None)
    if not recognizer.initialize().get("success"):
        raise SystemExit("Speech model is not available; check SPEECH_MODEL_PATH.")
    client = DeepSeekClient()
    if not client.initialize():
        raise SystemExit("DeepSeek is not configured.")
    memory = MemoryService()
    engine = ConversationEngine(
        ai_client=client, context_pipeline=ValidatedContextPipeline(), memory_service=memory,
        communication_style_provider=CommunicationStyleService().get_prompt_profile,
        topic_preference_provider=TopicPreferenceService().get_prompt_profile,
    )
    engine.initialize()
    speech = SpeechOutputService(robot)
    speech.initialize()
    pipeline = VoiceInteractionPipeline(
        speech_to_text=recognizer,
        companion=CompanionInteractionService(engine, memory, speech),
        interaction_manager=SpeechInteractionManager(playback_stopper=speech.stop),
        speech_output=speech,
    )
    conversation_id = None
    try:
        if wake:
            print('Waiting for "Hello Misty" (green light). Press Ctrl+C to quit.')
            wake_loop(robot, recognizer, speech, pipeline, seconds)
        while not wake and input("\nPress Enter to talk (q to quit): ").strip().lower() != "q":
            conversation_id, _ = listen_once(robot, pipeline, seconds, conversation_id)
            robot.set_led(0, 0, 0)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        robot.set_led(0, 0, 0)
        robot.set_expression("NEUTRAL")
        robot.disconnect()
        client.shutdown()
        DatabaseManager.shutdown()


if __name__ == "__main__":
    main()
