
"""
AIstyCARE - Main Application Entry Point

Initializes, manages and shuts down the AIstyCARE application.
Provides centralized application and robot health monitoring.
"""

from pathlib import Path
from config import Config

from monitoring.logger import setup_logger
from monitoring.system_monitor import SystemMonitor
from monitoring.runtime_history import RuntimeHistoryService

from robot import MistySimulation, CompanionMovementService, CopycatMovementGame
from robot.misty_real import MistyRealRobot
from assistant.misty_assistant import MistyAssistant
from assistant.announcer import Announcer
from assistant.faces import FaceService
from assistant.motion import MotionController
from assistant.pet_behaviour import PetBehaviour, SimulatedSensors
from robot.misty_sensors import MistySensorFeed
from assistant.perception import PerceptionService
from assistant.vision import VisionModels, VisionService
from assistant.notifications import NotificationCenter
from assistant.task_store import TaskStore
from assistant.timeline import TaskTimeline
from database import DatabaseManager
from database.backup_service import DatabaseBackupService
from database.diagnostic_event_repository import DiagnosticEventRepository
from monitoring.diagnostics import diagnostic_events
from homecare import CareCompanion, CareService
from monitoring.activity import activity, tap_robot, tap_sensors
from ai import DeepSeekClient, ConversationEngine, CompanionInteractionService, ReadingCompanionService
from memory.memory_service import MemoryService
from memory.validated_context_pipeline import ValidatedContextPipeline
from memory.communication_style import CommunicationStyleService
from memory.topic_preferences import TopicPreferenceService
from memory.retention_service import RetentionScheduler
from speech import SpeechOutputService, SpeechToTextService, SpeechInteractionManager, VoiceActivityDetector, VoiceInteractionPipeline
from reminders import ReminderService, ReminderScheduler, QuietHoursService, ReminderNotificationService
from surveillance import SafetyEventService, SimulatedPresenceService, PatrolService, PersonObservationService, SafetyEscalationService, NightMonitoringService, DetectionPipeline, SmokeAlarmT3Detector, FallDetector
from reports import MonthlyReportService
from companion import ProactiveEngagementService, ProactiveEngagementScheduler, AmbientPresenceService


# ==========================================
# LOGGER
# ==========================================

logger = setup_logger("AIstyCARE.Main")


# ==========================================
# APPLICATION CONTROLLER
# ==========================================

class MistyCareApplication:

    """
    Central application controller.

    Responsible for:
    - Application initialization
    - Robot initialization
    - Module health registration
    - System status monitoring
    - Application shutdown
    """

    def __init__(self):

        self.robot = None
        self.system_monitor = SystemMonitor()
        self.services = {}
        self.deepseek_client = None
        self.reminder_scheduler = None
        self.proactive_scheduler = None
        self.conversation_engine = None
        self.runtime_history = None
        self.running = False

        logger.info(
            "%s application controller initialized.",
            Config.APP_NAME
        )

    # --------------------------------------
    # INITIALIZATION
    # --------------------------------------

    def initialize(self):

        logger.info(
            "Initializing %s...",
            Config.APP_NAME
        )

        # --------------------------------------
        # APPLICATION HEALTH
        # --------------------------------------

        self.system_monitor.register_module(
            module_name="Application",
            status="HEALTHY",
            message="Application controller initialized."
        )

        # --------------------------------------
        # ROBOT MODE VALIDATION
        # --------------------------------------

        robot_mode = Config.ROBOT_MODE.upper()

        if robot_mode == "SIMULATION":

            logger.info(
                "Simulation mode detected."
            )

            # Create robot simulation
            self.robot = MistySimulation()

            # Connect simulation
            robot_connected = self.robot.connect()

            if not robot_connected:

                logger.error(
                    "Robot simulation connection failed."
                )

                self.system_monitor.register_module(
                    module_name="Robot",
                    status="UNHEALTHY",
                    message="Robot simulation connection failed."
                )

                self.robot = None

                return False

            # --------------------------------------
            # ROBOT HEALTH
            # --------------------------------------

            self.system_monitor.register_module(
                module_name="Robot",
                status="HEALTHY",
                message="Robot simulation connected successfully."
            )

        elif robot_mode == "REAL":

            # Phase 12: real Misty 2 over its local REST API.
            self.robot = MistyRealRobot(
                Config.MISTY_IP,
                port=Config.MISTY_PORT,
                max_speed_percent=Config.MISTY_MAX_SPEED_PERCENT,
            )
            if not self.robot.connect():
                logger.error("Could not connect to Misty 2 at the configured MISTY_IP.")
                self.system_monitor.register_module(
                    module_name="Robot",
                    status="UNHEALTHY",
                    message="Misty 2 is unreachable; check MISTY_IP and Wi-Fi.",
                )
                self.robot = None
                return False
            self.system_monitor.register_module(
                module_name="Robot",
                status="HEALTHY",
                message="Connected to the real Misty 2.",
            )

        else:

            logger.error(
                "Invalid ROBOT_MODE configuration: %s",
                Config.ROBOT_MODE
            )

            self.system_monitor.register_module(
                module_name="Robot",
                status="UNHEALTHY",
                message="Invalid robot mode configuration."
            )

            return False

        activity.reopen()
        tap_robot(self.robot)  # every command to the robot shows in Input & Output

        # --------------------------------------
        # DATABASE INITIALIZATION
        # --------------------------------------

        if not DatabaseManager.initialize():
            self.system_monitor.register_module(
                module_name="Database",
                status="ERROR",
                message="Database initialization failed."
            )
            self.robot.disconnect()
            self.robot = None
            DatabaseManager.shutdown()
            return False

        self.system_monitor.register_module(
            module_name="Database",
            status="HEALTHY",
            message="Database initialized successfully."
        )
        diagnostic_repository = DiagnosticEventRepository()
        diagnostic_events.configure_persistence(diagnostic_repository.record)
        self.system_monitor.register_module(
            module_name="Diagnostics",
            status="HEALTHY",
            message="Privacy-safe diagnostic metadata persistence is available."
        )
        self.runtime_history = RuntimeHistoryService()
        runtime_history_result = self.runtime_history.start()
        self.system_monitor.register_module(
            module_name="RuntimeHistory",
            status="HEALTHY" if runtime_history_result.get("success") else "WARNING",
            message=("Runtime interval recording is available."
                     if runtime_history_result.get("success")
                     else "Runtime interval history is unavailable."),
        )

        # --------------------------------------
        # AI, MEMORY AND COMPANION SERVICES
        # --------------------------------------

        memory_service = MemoryService()
        context_pipeline = ValidatedContextPipeline()
        communication_style_service = CommunicationStyleService()
        topic_preference_service = TopicPreferenceService()
        self.system_monitor.register_module(
            module_name="CommunicationStyle",
            status="HEALTHY",
            message="Allowlisted communication adaptations are available and disabled by default.",
        )
        self.system_monitor.register_module(
            module_name="TopicPreferences",
            status="HEALTHY",
            message="Allowlisted topic preferences are available and disabled by default.",
        )
        self.deepseek_client = DeepSeekClient()
        deepseek_ready = self.deepseek_client.initialize()

        if deepseek_ready:
            self.system_monitor.register_module(
                module_name="DeepSeek",
                status="HEALTHY",
                message="DeepSeek client initialized."
            )
        else:
            self.system_monitor.register_module(
                module_name="DeepSeek",
                status="WARNING",
                message="DeepSeek is unavailable; text generation is disabled."
            )

        self.conversation_engine = ConversationEngine(
            ai_client=self.deepseek_client if deepseek_ready else None,
            context_pipeline=context_pipeline,
            memory_service=memory_service,
            communication_style_provider=communication_style_service.get_prompt_profile,
            topic_preference_provider=topic_preference_service.get_prompt_profile,
        )
        engine_result = self.conversation_engine.initialize()
        self.system_monitor.register_module(
            module_name="ConversationEngine",
            status="HEALTHY" if engine_result["success"] else "WARNING",
            message=(
                "Conversation engine initialized."
                if engine_result["success"]
                else "Conversation engine is unavailable until DeepSeek is configured."
            )
        )

        speech_output = SpeechOutputService(self.robot)
        speech_result = speech_output.initialize()
        self.system_monitor.register_module(
            module_name="SpeechOutput",
            status="HEALTHY" if speech_result["success"] else "WARNING",
            message="Simulation speech output is ready."
            if speech_result["success"]
            else "Speech output is unavailable."
        )

        notifications = NotificationCenter()

        def announce_detection(kind, severity, event_id):
            """Item 3: every safety detection is spoken, with a fitting face."""
            assistant_service = self.services.get("assistant")
            if assistant_service is not None and assistant_service.get_status()["running"]:
                return assistant_service.raise_detection(kind, severity, event_id)  # tier-1 task
            from assistant.tiers import ALERT_MOMENT, ALERT_SPEECH, DETECTION_KIND
            timeline_kind = DETECTION_KIND.get(kind, "SAFETY")
            notifications.announcer and notifications.announcer.announce(
                ALERT_SPEECH.get(timeline_kind, ALERT_SPEECH["SAFETY"]),
                moment=ALERT_MOMENT.get(timeline_kind, "ALERT"), priority=severity == "CRITICAL")
            return None
        speech_to_text = SpeechToTextService(Config.SPEECH_MODEL_PATH or None)
        transcription_result = speech_to_text.initialize()
        self.system_monitor.register_module(
            module_name="SpeechToText",
            status="HEALTHY" if transcription_result["success"] else "WARNING",
            message=("Offline speech recognition is ready."
                     if transcription_result["success"]
                     else "Offline speech recognition is unavailable; configure its optional local model."),
        )

        speech_interaction = SpeechInteractionManager(playback_stopper=speech_output.stop)
        voice_activity = VoiceActivityDetector()

        movement_service = CompanionMovementService(self.robot, mode=robot_mode)
        copycat_game = CopycatMovementGame(mode=robot_mode)

        companion_service = CompanionInteractionService(
            conversation_engine=self.conversation_engine,
            memory_service=memory_service,
            speech_output=speech_output,
        )
        reading_service = ReadingCompanionService(companion_service)
        reminder_notifications = ReminderNotificationService(
            robot=self.robot,
            mode=robot_mode,
        )
        reminder_service = ReminderService(
            speech_output=speech_output,
            notification_service=reminder_notifications,
        )
        quiet_hours_service = QuietHoursService()

        def user_busy():
            """True while the user is mid-interaction (voice turn, routine or speech)."""
            return (
                speech_interaction.get_status().get("active") is True
                or movement_service.get_status().get("running") is True
                or speech_output.get_playback_state().get("state") == "SPEAKING"
            )
        proactive_engagement = ProactiveEngagementService(
            speech_output=speech_output,
            mode=robot_mode,
        )
        safety_event_service = SafetyEventService()
        patrol_service = PatrolService(mode=robot_mode)
        person_observation_service = PersonObservationService(
            event_service=safety_event_service,
            mode=robot_mode,
        )
        safety_escalation_service = SafetyEscalationService(mode=robot_mode)
        night_monitoring_service = NightMonitoringService(
            event_service=safety_event_service,
            mode=robot_mode,
        )
        simulated_presence = SimulatedPresenceService(mode=robot_mode)
        monthly_report_service = MonthlyReportService(
            ai_client=self.deepseek_client if deepseek_ready else None,
        )
        database_backup_service = DatabaseBackupService()
        self.services = {
            "memory": memory_service,
            "context_pipeline": context_pipeline,
            "communication_style": communication_style_service,
            "topic_preferences": topic_preference_service,
            "speech_output": speech_output,
            "speech_to_text": speech_to_text,
            "speech_interaction": speech_interaction,
            "voice_activity": voice_activity,
            "voice_pipeline": VoiceInteractionPipeline(
                speech_to_text=speech_to_text,
                companion=companion_service,
                interaction_manager=speech_interaction,
                speech_output=speech_output,
                voice_activity=voice_activity,
            ),
            "movements": movement_service,
            "ambient_presence": AmbientPresenceService(
                self.robot,
                quiet_hours_provider=quiet_hours_service.is_active,
                busy_provider=user_busy,
                mode=robot_mode,
            ),
            "copycat_game": copycat_game,
            "companion": companion_service,
            "reading": reading_service,
            "reminders": reminder_service,
            "reminder_notifications": reminder_notifications,
            "quiet_hours": quiet_hours_service,
            "proactive_engagement": proactive_engagement,
            "safety_events": safety_event_service,
            "detection_pipeline": DetectionPipeline(
                safety_event_service,
                on_record=lambda kind, severity, event_id: (
                    notifications.notify(
                        f"Safety: {kind.replace('_', ' ').lower()} needs review (event {event_id})",
                        level="CRITICAL" if severity == "CRITICAL" else "WARNING", category="SAFETY"),
                    announce_detection(kind, severity, event_id),
                ),
            ),
            "smoke_alarm_detector": SmokeAlarmT3Detector(),
            "fall_detector": FallDetector(),
            "patrol": patrol_service,
            "person_observations": person_observation_service,
            "safety_escalations": safety_escalation_service,
            "night_monitoring": night_monitoring_service,
            "simulated_presence": simulated_presence,
            "reports": monthly_report_service,
            "database_backups": database_backup_service,
            "maintenance_events": database_backup_service.maintenance_repository,
            "diagnostics_repository": diagnostic_repository,
            "runtime_history": self.runtime_history,
        }

        self.reminder_scheduler = ReminderScheduler(
            reminder_service=reminder_service,
            # Presence is an explicit, temporary user input in simulation mode;
            # it never represents sensor detection.
            presence_provider=simulated_presence.is_present,
            quiet_hours_provider=quiet_hours_service.is_active,
            busy_provider=user_busy,
        )
        self.reminder_scheduler.start()
        self.system_monitor.register_module(
            module_name="ReminderScheduler",
            status="HEALTHY",
            message="Reminder polling worker started; simulated presence defaults to unknown."
        )

        self.proactive_scheduler = ProactiveEngagementScheduler(
            service=proactive_engagement,
            presence_provider=simulated_presence.is_present,
            quiet_hours_provider=quiet_hours_service.is_active,
        )
        self.proactive_scheduler.start()
        # Ambient presence is disabled by default; the worker only acts once enabled.
        self.services["ambient_presence"].start()

        # Daily data retention (12.1): important 6 months, everyday 1 month.
        retention = RetentionScheduler(
            important_days=Config.RETENTION_IMPORTANT_DAYS,
            everyday_days=Config.RETENTION_EVERYDAY_DAYS,
        )
        self.services["retention_scheduler"] = retention
        if Config.RETENTION_ENABLED:
            retention.start()

        # Owner requirements 2026-12-07: task timeline + always-on "Hello Aisty".
        timeline = TaskTimeline(store=TaskStore())
        assistant = MistyAssistant(
            self.robot, speech_to_text, speech_output, timeline,
            companion=companion_service, notifications=notifications, movements=movement_service,
        )
        notifications.announcer = Announcer(speech_output, assistant.reactions)
        motion = MotionController(
            self.robot, enabled=Config.PATROL_MODE, speed=Config.MOTION_SPEED,
            charging_provider=assistant._is_charging,
            alert_provider=lambda: any(t.get("tier") == 1 for t in timeline.running()),
            notifications=notifications,
        )
        assistant.motion = motion
        motion.player = assistant.reactions.play_action
        self.conversation_engine.action_guidance_provider = motion.prompt_guidance
        faces = FaceService(self.robot, notifications=notifications,
                            detection_pipeline=self.services.get("detection_pipeline"))
        # Pet-like behaviour (2026-12-08): turn to the voice, look at people, come/follow/handshake.
        if robot_mode == "REAL" and getattr(self.robot, "pubsub_url", None):
            sensors = MistySensorFeed(self.robot.pubsub_url)
        else:
            sensors = SimulatedSensors()
        tap_sensors(sensors)
        pet = PetBehaviour(
            self.robot, sensors, motion=motion, say=speech_output.speak,
            doa_front=Config.DOA_FRONT_DEGREES, doa_left_positive=Config.DOA_LEFT_IS_POSITIVE,
            face_left_positive=Config.FACE_LEFT_IS_POSITIVE,
        )
        pet.enabled = Config.PET_BEHAVIOUR
        assistant.pet = pet
        pet.play_sound = assistant.reactions.play_sound
        self.conversation_engine.action_guidance_provider = lambda: motion.prompt_guidance(pet.prompt_actions())
        assistant.reactions.yaw_provider = lambda: pet.head_yaw
        if robot_mode == "REAL":
            # Owner request 2026-12-08: all sensors always on. The camera runs face
            # recognition (which also gives face positions); if that fails, plain
            # face detection still lets Aisty look at people.
            camera_on = Config.FACE_RECOGNITION_AT_START and faces.set_recognition(True, announce=False).get("success")
            # Detectors (faces, objects) are switched on again whenever Aisty reconnects.
            pet.start(detect_faces=not camera_on, detect_objects=Config.OBJECT_DETECTION,
                      rearm=(lambda: faces.set_recognition(True, announce=False))
                      if Config.FACE_RECOGNITION_AT_START else None)
        # Camera safety and mood (approved 2026-12-08): falls, lying still, mood.
        model_dir = Path(Config.VISION_MODEL_DIR)
        if not model_dir.is_absolute():
            model_dir = Config.BASE_DIR / model_dir
        vision = VisionService(
            self.robot, models_factory=lambda: VisionModels(model_dir),
            detection_pipeline=self.services.get("detection_pipeline"), on_mood=assistant.handle_mood,
            busy_provider=assistant.is_busy_listening, interval=Config.VISION_INTERVAL_S,
            enabled=Config.VISION_ENABLED,
        )
        self.services["vision"] = vision
        if robot_mode == "REAL" and Config.VISION_ENABLED:
            started = vision.start()
            self.system_monitor.register_module(
                module_name="CameraSafety", status="HEALTHY" if started.get("success") else "WARNING",
                message="Camera checks for falls, lying still and mood (pictures are never saved)."
                if started.get("success") else started.get("error", "Camera analysis unavailable."))
        # Perception (2026-12-09): all sensors put together, pet-like reactions, live
        # facts and abilities for DeepSeek, "what do you see?".
        perception = PerceptionService(
            sensors, robot=self.robot, pet=pet, vision=vision, motion=motion, say=speech_output.speak,
            busy_provider=lambda: assistant.is_busy_listening() or bool(timeline.current()),
            battery_provider=lambda: getattr(assistant, "_battery_cache", None),
        )
        assistant.perception = perception
        self.conversation_engine.action_guidance_provider = (
            lambda: motion.prompt_guidance(pet.prompt_actions()) + " " + perception.context())
        if robot_mode == "REAL":
            perception.start()
        if robot_mode == "REAL" and Config.PET_BEHAVIOUR:
            pet.start_patrol(assistant.patrol_allowed, waiting_for=assistant.patrol_waiting_for)  # roams only when patrol mode is on
        # Homecare (2026-12-30): water, check-ins, readings, exercise, games, lists, family, briefings.
        care = CareService(reminders=reminder_service)
        assistant.care = CareCompanion(
            care, robot=self.robot, say=assistant._say, add_task=timeline.add,
            notify=lambda title, level="INFO": notifications.notify(title, level=level, category="CARE"),
            quiet=quiet_hours_service.is_active,
        )
        assistant.reactions.quiet_provider = quiet_hours_service.is_active
        assistant.care.on_cheer = lambda: assistant.reactions.play_action("party", force=True)
        self.services.update({"care": care, "timeline": timeline, "notifications": notifications, "assistant": assistant,
                              "faces": faces, "announcer": notifications.announcer, "motion": motion,
                              "pet": pet, "perception": perception})
        assistant.typed_only = robot_mode != "REAL"
        if Config.ASSISTANT_ENABLED:
            started = assistant.start()
            if not started.get("success"):
                notifications.notify(started.get("error", "Assistant could not start."), "WARNING", "ASSISTANT")
        self.system_monitor.register_module(
            module_name="Assistant",
            status="HEALTHY" if assistant.get_status()["running"] or robot_mode != "REAL" else "WARNING",
            message=("Ready for typed requests (simulation has no microphone)."
                     if assistant.get_status()["running"] and assistant.typed_only
                     else "Listening for \"Hello Aisty\"." if assistant.get_status()["running"]
                     else "Assistant needs the real robot and a speech model."),
        )
        self.system_monitor.register_module(
            module_name="ProactiveEngagement",
            status="HEALTHY",
            message="Proactive check-ins are disabled by default and require simulated presence.",
        )

        self.system_monitor.register_module(
            module_name="QuietHours",
            status="HEALTHY",
            message="Quiet-hours preferences are available; disabled by default.",
        )

        self.system_monitor.register_module(
            module_name="SafetyEvents",
            status="HEALTHY",
            message="Safety event recording is available; no detectors are configured."
        )

        # --------------------------------------
        # APPLICATION STARTUP COMPLETED
        # --------------------------------------

        self.running = True

        self.system_monitor.register_module(
            module_name="Application",
            status="HEALTHY",
            message="Application started successfully."
        )

        logger.info(
            "%s initialization completed successfully.",
            Config.APP_NAME
        )

        return True

    # --------------------------------------
    # SYSTEM STATUS
    # --------------------------------------

    # --------------------------------------
    # MODULE CONTROL (9.3)
    # --------------------------------------

    CONTROLLABLE_MODULES = ("assistant", "reminder_scheduler", "proactive_scheduler", "ambient_presence",
                            "retention_scheduler")

    def _worker(self, name):
        if name == "reminder_scheduler":
            return self.reminder_scheduler
        if name == "proactive_scheduler":
            return self.proactive_scheduler
        if name == "ambient_presence":
            return self.services.get("ambient_presence")
        if name == "retention_scheduler":
            return self.services.get("retention_scheduler")
        if name == "assistant":
            return self.services.get("assistant")
        return None

    def get_module_states(self):
        """Status of each controllable background worker."""
        states = {}
        for name in self.CONTROLLABLE_MODULES:
            worker = self._worker(name)
            if worker is None:
                states[name] = {"available": False, "running": False}
                continue
            status = worker.get_status()
            running = status.get("running", status.get("worker_running", False))
            states[name] = {"available": True, "running": bool(running)}
        return states

    def control_module(self, name, action):
        """Start or stop one background worker without restarting AIstyCARE."""
        if name not in self.CONTROLLABLE_MODULES:
            return {"success": False, "error": "Module is not controllable or was not found."}
        if action not in ("start", "stop"):
            return {"success": False, "error": "action must be start or stop."}
        worker = self._worker(name)
        if worker is None:
            return {"success": False, "error": "Module is unavailable."}
        result = worker.start() if action == "start" else worker.stop()
        if not isinstance(result, dict) or result.get("success") is not True:
            return {"success": False, "error": "Module did not change state."}
        self.system_monitor.register_module(
            module_name=name,
            status="HEALTHY" if action == "start" else "WARNING",
            message=f"{name} {'started' if action == 'start' else 'stopped'} by operator.",
        )
        logger.info("Module %s %s by operator.", name, "started" if action == "start" else "stopped")
        return {"success": True, "module": name, "action": action, "state": self.get_module_states()[name]}

    # --------------------------------------
    # SETTINGS OVERVIEW (9.6)
    # --------------------------------------

    def get_settings_overview(self):
        """One read-only view of every user-configurable setting."""
        overview = {"robot_mode": Config.ROBOT_MODE.upper()}

        def read(key, getter):
            try:
                value = getter()
                if isinstance(value, dict):
                    value = value.get("settings", value)
                overview[key] = value
            except Exception:
                overview[key] = None

        services = self.services
        if services.get("quiet_hours"):
            read("quiet_hours", services["quiet_hours"].get_settings)
        if services.get("communication_style"):
            read("communication_style", services["communication_style"].get_settings)
        if services.get("topic_preferences"):
            read("topic_preferences", services["topic_preferences"].get_settings)
        if services.get("proactive_engagement"):
            read("proactive_engagement", services["proactive_engagement"].get_settings)
        if services.get("night_monitoring"):
            read("night_monitoring", services["night_monitoring"].get_settings)
        if services.get("speech_output"):
            read("voice", lambda: services["speech_output"].voice)
        if services.get("ambient_presence"):
            ambient = services["ambient_presence"].get_status()
            overview["ambient_presence"] = {k: ambient[k] for k in ("enabled", "interval_seconds", "allow_movement")}
        if services.get("reminders"):
            read("reminder_escalation", services["reminders"].get_escalation_settings)
        return overview

    def get_system_status(self):

        """
        Retrieve centralized system health status.
        """

        logger.info(
            "Retrieving system health status."
        )

        return self.system_monitor.get_system_status()

    # --------------------------------------
    # SHUTDOWN
    # --------------------------------------

    def shutdown(self):

        logger.info(
            "Shutting down %s...",
            Config.APP_NAME
        )
        activity.close()  # let waiting dashboards go

        if self.reminder_scheduler is not None:
            scheduler_result = self.reminder_scheduler.stop()
            if not scheduler_result.get("success"):
                logger.warning("Reminder scheduler shutdown did not complete cleanly.")
            self.reminder_scheduler = None

        if self.proactive_scheduler is not None:
            scheduler_result = self.proactive_scheduler.stop()
            if not scheduler_result.get("success"):
                logger.warning("Proactive engagement scheduler shutdown did not complete cleanly.")
            self.proactive_scheduler = None

        if self.conversation_engine is not None:
            self.conversation_engine.shutdown()
            self.conversation_engine = None

        for service_name in ("speech_to_text", "speech_output"):
            speech_service = self.services.get(service_name)
            if speech_service is not None:
                try:
                    speech_service.shutdown()
                except Exception:
                    logger.warning("Speech service shutdown did not complete cleanly: %s", service_name)

        retention = self.services.get("retention_scheduler")
        if retention is not None:
            retention.stop()

        assistant = self.services.get("assistant")
        if assistant is not None:
            assistant.stop()
        vision = self.services.get("vision")
        if vision is not None:
            vision.stop()
        perception = self.services.get("perception")
        if perception is not None:
            perception.stop()
        pet = self.services.get("pet")
        if pet is not None:
            pet.stop_patrol()
            pet.cancel()
            stopper = getattr(pet.sensors, "stop", None)
            if callable(stopper):
                stopper()
        for name in ("faces", "announcer"):
            service = self.services.get(name)
            if service is not None:
                service.shutdown() if name == "faces" else service.stop()

        ambient = self.services.get("ambient_presence")
        if ambient is not None:
            try:
                ambient.stop()
            except Exception:
                logger.warning("Ambient presence shutdown did not complete cleanly.")

        movement_service = self.services.get("movements")
        if movement_service is not None:
            try:
                movement_service.shutdown()
            except Exception:
                logger.warning("Movement service shutdown did not complete cleanly.")

        reminder_notifications = self.services.get("reminder_notifications")
        if reminder_notifications is not None:
            try:
                notification_result = reminder_notifications.shutdown()
                if not notification_result.get("success"):
                    logger.warning("Reminder visual state could not be fully reset during shutdown.")
            except Exception:
                logger.warning("Reminder notification service shutdown did not complete cleanly.")

        if self.deepseek_client is not None:
            self.deepseek_client.shutdown()
            self.deepseek_client = None

        # --------------------------------------
        # ROBOT DISCONNECTION
        # --------------------------------------

        if self.robot is not None:

            try:

                disconnect_result = self.robot.disconnect()

                if disconnect_result:

                    logger.info(
                        "Robot disconnected successfully."
                    )

                else:

                    logger.warning(
                        "Robot disconnection returned False."
                    )

            except Exception as error:

                logger.exception(
                    "Robot shutdown error: %s",
                    error
                )

                self.system_monitor.register_module(
                    module_name="Robot",
                    status="UNHEALTHY",
                    message="Robot shutdown encountered an error."
                )

        # --------------------------------------
        runtime_history = self.runtime_history
        if runtime_history is not None:
            runtime_result = runtime_history.stop()
            if not runtime_result.get("success"):
                logger.warning("Application runtime interval could not be recorded cleanly.")
            self.runtime_history = None

        # --------------------------------------
        # APPLICATION STATUS
        # --------------------------------------

        self.robot = None
        self.services = {}
        self.running = False

        DatabaseManager.shutdown()

        self.system_monitor.register_module(
            module_name="Application",
            status="HEALTHY",
            message="Application shut down successfully."
        )

        logger.info(
            "%s shutdown completed.",
            Config.APP_NAME
        )

        return True


# ==========================================
# APPLICATION ENTRY POINT
# ==========================================

if __name__ == "__main__":

    application = MistyCareApplication()

    try:

        startup_result = application.initialize()

        if startup_result:

            logger.info(
                "AIstyCARE is running."
            )

            # Display system status
            system_status = application.get_system_status()

            print("\n========== AISTYCARE SYSTEM STATUS ==========")

            print(system_status)

        else:

            logger.error(
                "AIstyCARE startup failed."
            )

    except Exception as error:

        logger.exception(
            "Unexpected application error: %s",
            error
        )

    finally:

        if (
            application.running
            or application.robot is not None
            or application.deepseek_client is not None
        ):

            application.shutdown()
