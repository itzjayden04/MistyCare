# ==========================================
# MISTYCARE - COMPANION & INTERACTION TEST
# Roadmap 4.1 - 4.10
# ==========================================
#
# Offline: real memory/database (use a scratch DATABASE_PATH), robot
# simulation, and a fake AI provider. No live API calls.

import random
import time
from datetime import datetime, timedelta, timezone

from config import BASE_DIR, Config
from ai.companion_service import CompanionInteractionService
from ai.conversation_engine import ConversationEngine
from ai.reading_companion import ReadingCompanionService
from companion import AmbientPresenceService, ProactiveEngagementService
from database import DatabaseManager
from database.schema import ProactiveEngagementEvent
from database.session_manager import transactional_session
from memory.communication_style import CommunicationStyleService
from memory.memory_service import MemoryService
from memory.topic_preferences import TopicPreferenceService
from memory.validated_context_pipeline import ValidatedContextPipeline
from robot import CompanionMovementService, CopycatMovementGame, MistySimulation
from speech import SpeechOutputService


class Provider:
    def __init__(self):
        self.requests = []
        self.reply = "Okay!"

    def generate_response(self, messages):
        self.requests.append(messages)
        return {"success": True, "model": "fake", "response": self.reply, "finish_reason": "stop"}

    def last_user(self):
        return self.requests[-1][-1]["content"]

    def system(self):
        return self.requests[-1][0]["content"]


def connected_robot():
    robot = MistySimulation()
    assert robot.connect()
    return robot


def run_tests():

    print("\n==========================================")
    print("TEST: COMPANION & INTERACTION (4.1 - 4.10)")
    print("==========================================\n")

    # This test clears proactive-engagement history, so never run it on real data.
    if Config.DATABASE_PATH.resolve() == (BASE_DIR / "data" / "mistycare.db").resolve():
        raise SystemExit("Refusing to run: set DATABASE_PATH to a scratch database first.")
    assert DatabaseManager.initialize()
    memory = MemoryService()
    robot = connected_robot()
    speech = SpeechOutputService(robot)
    speech.initialize()
    provider = Provider()
    style_service = CommunicationStyleService()
    topic_service = TopicPreferenceService()
    engine = ConversationEngine(
        ai_client=provider, context_pipeline=ValidatedContextPipeline(), memory_service=memory,
        retry_delay_seconds=0,
        communication_style_provider=style_service.get_prompt_profile,
        topic_preference_provider=topic_service.get_prompt_profile,
    )
    assert engine.initialize()["success"]
    companion = CompanionInteractionService(engine, memory, speech)
    conversations, memories = [], []

    try:
        # ------------------------------------------
        # 4.1 Conversational chat
        # ------------------------------------------
        print("[4.1] Conversational chat...")
        provider.reply = "**Hello** Ali! How was your day?"
        result = companion.chat("Hi Misty, I'm Ali.", speak_response=True)
        conversations.append(result["conversation_id"])
        assert result["success"] and result["speech"]["success"]
        assert result["speech"]["characters"] == len("Hello Ali! How was your day?")  # Markdown-free
        provider.reply = "That sounds lovely."
        follow = companion.chat("It was good.", conversation_id=result["conversation_id"])
        assert follow["context_summary"]["history_count"] == 2
        assert companion.chat("   ")["success"] is False
        assert companion.chat("Hi", speak_response="yes")["success"] is False
        print("Chat passed.")

        # ------------------------------------------
        # 4.2 Jokes / stories / trivia
        # ------------------------------------------
        print("\n[4.2] Activities...")
        for activity, phrase in (("joke", "family-friendly joke"), ("STORY", "short, gentle story"),
                                 ("Trivia", "trivia question")):
            result = companion.create_activity(activity, topic="cats")
            conversations.append(result["conversation_id"])
            assert result["success"] and result["activity"] == activity.upper()
            assert phrase in provider.last_user() and "cats" in provider.last_user()
        follow = companion.chat("Tell me another one!", conversation_id=result["conversation_id"])
        assert follow["success"] and follow["context_summary"]["history_count"] == 2  # follow-up
        for bad in (("DANCE", None), ("JOKE", ""), ("JOKE", "x" * 201), (5, None)):
            assert companion.create_activity(*bad)["success"] is False, bad
        print("Activities passed.")

        # ------------------------------------------
        # 4.3 Dance / movement routines
        # ------------------------------------------
        print("\n[4.3] Movement routines...")
        movement_robot = connected_robot()
        movements = CompanionMovementService(movement_robot)
        assert movements.start("GENTLE_SWAY")["success"]
        assert movements.start("CELEBRATION")["success"] is False  # one at a time
        time.sleep(0.3)
        assert movements.get_status()["running"] is True
        assert movement_robot.get_status()["expression"] in {"HAPPY", "CURIOUS"}
        stopped = movements.stop()
        assert stopped["success"] and stopped["status"] == "STOPPED"
        state = movement_robot.get_status()
        assert state["moving"] is False and state["led_color"] == {"red": 0, "green": 0, "blue": 0}
        assert state["expression"] == "NEUTRAL"  # safe state after stop

        assert movements.start("CELEBRATION")["success"]
        deadline = time.time() + 5
        while movements.get_status()["running"] and time.time() < deadline:
            time.sleep(0.1)
        assert movements.get_status()["status"] == "COMPLETED"
        assert movements.start("BACKFLIP")["success"] is False
        assert CompanionMovementService(movement_robot, mode="REAL").start("GENTLE_SWAY")["success"] is False
        movement_robot.disconnect()
        assert movements.start("GENTLE_SWAY")["success"] is False
        print("Movement routines passed.")

        # ------------------------------------------
        # 4.4 Copycat movement game
        # ------------------------------------------
        print("\n[4.4] Copycat game...")
        game = CopycatMovementGame(rng=random.Random(4))
        started = game.start()
        assert started["success"] and started["round"] == 1 and started["score"] == 0
        assert game.start()["success"] is False
        matched = game.observe(started["target_gesture"])
        assert matched["matched"] is True and matched["feedback"] == "MATCH" and matched["score"] == 1
        wrong = next(g for g in CopycatMovementGame.GESTURES if g != matched["target_gesture"])
        missed = game.observe(wrong)
        assert missed["matched"] is False and missed["feedback"] == "TRY_NEXT" and missed["score"] == 1
        for _ in range(3):
            last = game.observe("FREEZE")
        assert last["status"] == "COMPLETED" and last["round"] == 5
        assert game.observe("FREEZE")["success"] is False
        assert game.observe("JUMP")["success"] is False
        game.start()
        assert game.cancel()["status"] == "CANCELLED"
        assert game.get_status()["sensor_detection_available"] is False
        assert CopycatMovementGame(mode="REAL").start()["success"] is False
        print("Copycat passed.")

        # ------------------------------------------
        # 4.5 Reading companion
        # ------------------------------------------
        print("\n[4.5] Reading companion...")
        reading = ReadingCompanionService(companion)
        session = reading.start_session()
        session_id = session["session_id"]
        conversations.append(session_id)
        aloud = reading.read_aloud("Once upon a time, a small robot learned to read.")
        assert aloud["success"] and aloud["text_retained"] is False
        assert reading.read_aloud("x" * 4001)["success"] is False

        provider.reply = "The robot is called Pip."
        discussed = reading.discuss("What is the robot called?", session_id=session_id)
        assert discussed["success"]

        provider.reply = "Pip opened the next book and found a map..."
        cont = reading.continue_story(session_id=session_id, words=100, speak_response=True)
        assert cont["success"] and cont["reading_action"] == "STORY_CONTINUED"
        assert "continue the story" in provider.last_user() and "about 100 words" in provider.last_user()
        assert ("assistant", "The robot is called Pip.") in [(m["role"], m["content"]) for m in provider.requests[-1]]
        assert cont["speech"]["success"]

        new_story = reading.continue_story(topic="a brave turtle")
        conversations.append(new_story["conversation_id"])
        assert new_story["reading_action"] == "STORY_STARTED" and "a brave turtle" in provider.last_user()
        for kwargs in ({"words": 5}, {"words": 1000}, {"topic": ""}, {"speak_response": 1}):
            assert reading.continue_story(**kwargs)["success"] is False, kwargs

        summary = reading.get_session_summary(session_id)
        assert summary["success"] and summary["user_message_count"] == 2
        assert reading.end_session(session_id)["status"] == "COMPLETED"
        print("Reading companion passed.")

        # ------------------------------------------
        # 4.6 Ambient presence
        # ------------------------------------------
        print("\n[4.6] Ambient presence...")
        ambient_robot = connected_robot()
        clock = [0.0]
        quiet = [False]
        busy = [False]
        spoken = []
        ambient_robot.speak = lambda text: spoken.append(text) or True
        ambient = AmbientPresenceService(
            ambient_robot, quiet_hours_provider=lambda: quiet[0], busy_provider=lambda: busy[0],
            clock=lambda: clock[0], rng=random.Random(1), sleep=lambda s: None,
        )
        assert ambient.tick()["action"] == "DISABLED"
        for bad in ({"enabled": "yes"}, {"enabled": True, "interval_seconds": 10},
                    {"enabled": True, "allow_movement": 1}):
            assert ambient.configure(**bad)["success"] is False, bad
        assert ambient.configure(True, interval_seconds=60)["success"]
        assert ambient.tick()["action"] == "WAITING"
        clock[0] = 61
        step = ambient.tick()
        assert step["action"] == "BEHAVIOUR" and step["moved"] is False
        first_expression = ambient_robot.get_status()["expression"]
        assert ambient.tick()["action"] == "WAITING"  # rate limited
        clock[0] = 122
        second = ambient.tick()
        assert second["behaviour"] != step["behaviour"]  # varies
        busy[0] = True
        clock[0] = 183
        assert ambient.tick()["action"] == "SKIPPED_BUSY"
        busy[0] = False
        quiet[0] = True
        assert ambient.tick()["action"] == "REST"
        assert ambient_robot.get_status()["expression"] == "SLEEPY"
        clock[0] = 1000
        assert ambient.tick()["action"] == "QUIET"  # no changes during quiet hours
        quiet[0] = False
        assert ambient.tick()["action"] == "WAKE"
        ambient.configure(True, allow_movement=True)
        clock[0] = 2000
        moved = ambient.tick()
        assert moved["moved"] is True and ambient_robot.get_status()["moving"] is False  # stopped after turn
        assert spoken == []  # ambient mode never speaks
        assert ambient.configure(False)["enabled"] is False
        assert ambient_robot.get_status()["led_color"] == {"red": 0, "green": 0, "blue": 0}
        assert AmbientPresenceService(ambient_robot, mode="REAL").configure(True)["success"] is False
        print(ambient.get_status())
        assert first_expression in {"NEUTRAL", "HAPPY", "CURIOUS"}

        worker = AmbientPresenceService(ambient_robot)
        assert worker.start(poll_seconds=0.05)["success"] and worker.get_status()["worker_running"]
        assert worker.stop()["success"]
        print("Ambient presence passed.")

        # ------------------------------------------
        # 4.7 Personalized interaction
        # ------------------------------------------
        print("\n[4.7] Personalization...")
        saved = companion.save_preference("I prefer to be called Uncle Ali.")
        assert saved["success"]
        memories.append(saved["memory_id"])
        prefs = companion.get_preferences()
        assert any("Uncle Ali" in str(p) for p in prefs["preferences"])
        assert companion.save_preference("  ")["success"] is False

        assert style_service.update_settings(True, "DIRECT", "DETAILED")["success"]
        assert topic_service.update_settings(True, ["TRAVEL"])["success"]
        result = companion.chat("Any ideas for the weekend?")
        conversations.append(result["conversation_id"])
        assert "direct wording" in provider.system() and "Travel is a user-selected interest" in provider.system()
        assert style_service.update_settings(True, "SHOUTY", "BRIEF")["success"] is False
        assert topic_service.update_settings(True, [])["success"] is False
        style_service.update_settings(False, "WARM", "STANDARD")
        topic_service.update_settings(False, [])
        result = companion.chat("Hello again")
        conversations.append(result["conversation_id"])
        assert "USER-SELECTED" not in provider.system()  # opt-out respected
        print("Personalization passed.")

        # ------------------------------------------
        # 4.8 Proactive engagement
        # ------------------------------------------
        print("\n[4.8] Proactive engagement...")
        with transactional_session() as session:
            session.query(ProactiveEngagementEvent).delete()
        proactive_robot = connected_robot()
        said = []
        proactive_robot.speak = lambda text: said.append(text) or True
        proactive_speech = SpeechOutputService(proactive_robot)
        proactive_speech.initialize()
        proactive = ProactiveEngagementService(speech_output=proactive_speech)
        later = datetime.now(timezone.utc) + timedelta(hours=2)

        assert proactive.update_settings(False, 60, 2, "00:00", "23:59")["success"]
        assert proactive.check_and_dispatch(True, False, now=later)["reason"] == "DISABLED"
        assert proactive.update_settings(True, 60, 2, "00:00", "23:59")["success"]
        assert proactive.check_and_dispatch(False, False, now=later)["reason"] == "PRESENCE_UNKNOWN"
        assert proactive.check_and_dispatch(True, True, now=later)["reason"] == "QUIET_HOURS"
        sent = proactive.check_and_dispatch(True, False, now=later)
        print(sent, said)
        assert sent["dispatched"] is True
        assert said and said[0].endswith(ProactiveEngagementService.CHECK_IN_TEXT)
        greeting = ProactiveEngagementService.check_in_text(later.astimezone())
        assert said[0] == greeting
        assert proactive.check_and_dispatch(True, False, now=datetime.now(timezone.utc) + timedelta(minutes=30))["reason"] == "MINIMUM_INTERVAL"
        assert ProactiveEngagementService.check_in_text(datetime(2026, 1, 1, 8)).startswith("Good morning!")
        assert ProactiveEngagementService.check_in_text(datetime(2026, 1, 1, 19)).startswith("Good evening!")
        for bad in ((True, 30, 2, "09:00", "17:00"), (True, 60, 9, "09:00", "17:00"),
                    (True, 60, 2, "9am", "17:00"), (True, 60, 2, "09:00", "09:00")):
            assert proactive.update_settings(*bad)["success"] is False, bad
        assert ProactiveEngagementService(speech_output=proactive_speech, mode="REAL").check_and_dispatch(True, False)["reason"] == "SIMULATION_ONLY"
        proactive.update_settings(False, 240, 2, "10:00", "20:00")
        print("Proactive engagement passed.")

        # ------------------------------------------
        # 4.9 Emotional & conversational adaptation
        # ------------------------------------------
        print("\n[4.9] Emotional adaptation...")
        result = companion.chat("I miss my family.", self_reported_cue="LONELY")
        conversations.append(result["conversation_id"])
        assert "explicitly reported feeling lonely" in provider.system()
        assert "not a diagnosis" in provider.system()
        result = companion.chat("Hello", conversation_id=result["conversation_id"])
        assert "REPORTED CURRENT FEELING" not in provider.system()  # request-scoped only
        assert companion.chat("Hi", self_reported_cue="DEPRESSED")["success"] is False
        print("Emotional adaptation passed.")

        # ------------------------------------------
        # 4.10 Session management and interaction quality
        # ------------------------------------------
        print("\n[4.10] Sessions...")
        session = companion.start_session("Afternoon chat")
        sid = session["session_id"]
        conversations.append(sid)
        provider.reply = "Hi there!"
        companion.chat("Hello!", conversation_id=sid)
        companion.chat("How are you?", conversation_id=sid)
        memory.store_message(sid, "USER", "Are you there?")  # unanswered turn
        summary = companion.get_session_summary(sid)
        print(summary)
        quality = summary["interaction_quality"]
        assert summary["message_count"] == 5 and summary["status"] == "ACTIVE"
        assert quality["exchanges"] == 2 and quality["unanswered_user_turns"] == 1
        assert quality["response_rate"] == 0.667
        assert quality["average_response_seconds"] is not None
        assert quality["average_user_message_characters"] == round((6 + 12 + 14) / 3)
        assert "Hello" not in str(quality)
        assert companion.end_session(sid)["status"] == "COMPLETED"
        assert companion.get_session_summary(sid)["status"] == "COMPLETED"
        assert companion.end_session(99999999)["success"] is False
        assert companion.get_session_summary(0)["success"] is False
        print("Sessions passed.")

        print("\nALL COMPANION & INTERACTION TESTS PASSED.")

    finally:
        for cid in conversations:
            try:
                memory.delete_conversation(cid)
            except Exception:
                pass
        for mid in memories:
            try:
                memory.delete_memory(mid)
            except Exception:
                pass


if __name__ == "__main__":
    run_tests()
