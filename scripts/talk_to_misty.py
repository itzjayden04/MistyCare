"""Push-to-talk conversation with the real Misty (roadmap 7.3 + 8.6).

    python scripts/talk_to_misty.py            # 6 seconds of listening per turn
    python scripts/talk_to_misty.py 8          # listen for 8 seconds

Press Enter, speak while Misty's light is blue, and Misty answers aloud.
Type q then Enter to quit. English only. Conversations are saved to your
database and sent to DeepSeek, like any other chat. Audio is not kept.
"""

import sys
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


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 6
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
        while input("\nPress Enter to talk (q to quit): ").strip().lower() != "q":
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
