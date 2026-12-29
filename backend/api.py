"""Authenticated, localhost-only FastAPI interface for AIstyCARE services."""

import threading
import base64
import binascii
import time
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.care_api import build_router
from backend.security import SECURITY_HEADERS, ApiAuditLog, FailedAuthLimiter, TokenAuthorizer
from config import Config
from database.data_audit_repository import DataManagementAuditRepository
from memory.data_management_service import PersonalDataManagementService
from monitoring.activity import IN, activity
from monitoring.diagnostics import diagnostic_events


class APIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ChatRequest(APIRequest):
    message: str = Field(min_length=1, max_length=20000)
    conversation_id: int | None = Field(default=None, ge=1)
    speak_response: bool = False
    self_reported_cue: Literal["UPSET", "ANXIOUS", "LONELY", "LOW_ENERGY", "OKAY"] | None = None


class ActivityRequest(APIRequest):
    activity: Literal["JOKE", "STORY", "TRIVIA"]
    topic: str | None = Field(default=None, max_length=200)
    conversation_id: int | None = Field(default=None, ge=1)
    speak_response: bool = False


class ReadingTextRequest(APIRequest):
    text: str = Field(min_length=1, max_length=4000)


class StoryContinueRequest(APIRequest):
    session_id: int | None = Field(default=None, ge=1)
    topic: str | None = Field(default=None, min_length=1, max_length=200)
    words: int = Field(default=120, ge=40, le=400)
    speak_response: bool = False


class AmbientPresenceRequest(APIRequest):
    enabled: bool
    interval_seconds: int | None = Field(default=None, ge=60, le=1800)
    allow_movement: bool | None = None


class ReadingDiscussionRequest(APIRequest):
    question: str = Field(min_length=1, max_length=20000)
    session_id: int | None = Field(default=None, ge=1)
    speak_response: bool = False


class MovementRoutineRequest(APIRequest):
    routine: Literal["GENTLE_SWAY", "CELEBRATION"]


class CopycatGestureRequest(APIRequest):
    gesture: Literal["WAVE_LEFT", "WAVE_RIGHT", "STEP_FORWARD", "STEP_BACK", "FREEZE"]


class VoiceChatRequest(APIRequest):
    audio_wav_base64: str = Field(min_length=1, max_length=5_333_336)
    conversation_id: int | None = Field(default=None, ge=1)
    speak_response: bool = False


class VoiceSettingsRequest(APIRequest):
    speech_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    pitch: float | None = Field(default=None, ge=0.5, le=2.0)
    volume: int | None = Field(default=None, ge=0, le=100)


class VoiceActivityRequest(APIRequest):
    audio_wav_base64: str = Field(min_length=1, max_length=5_333_336)


class ReminderEscalationRequest(APIRequest):
    enabled: bool
    repeat_minutes: int = Field(default=10, ge=1, le=240)
    max_escalations: int = Field(default=2, ge=0, le=5)


class ReminderCreateRequest(APIRequest):
    title: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=4000)
    scheduled_at: datetime
    recurrence: Literal["NONE", "DAILY", "WEEKLY"] = "NONE"
    kind: Literal["GENERAL", "MEDICATION"] = "GENERAL"
    priority: int = Field(default=3, ge=1, le=5)
    requires_presence: bool = False


class ReminderUpdateRequest(APIRequest):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    message: str | None = Field(default=None, min_length=1, max_length=4000)
    scheduled_at: datetime | None = None
    recurrence: Literal["NONE", "DAILY", "WEEKLY"] | None = None
    kind: Literal["GENERAL", "MEDICATION"] | None = None
    priority: int | None = Field(default=None, ge=1, le=5)
    requires_presence: bool | None = None


class ReminderAcknowledgementRequest(APIRequest):
    acknowledgement: Literal["ACKNOWLEDGED", "TAKEN", "SKIPPED", "UNCERTAIN"] = "ACKNOWLEDGED"
    speak_follow_up: bool = False


class ReminderSnoozeRequest(APIRequest):
    minutes: int = Field(default=10, ge=1, le=1440)


class QuietHoursRequest(APIRequest):
    enabled: bool
    start_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    end_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class CommunicationStyleRequest(APIRequest):
    enabled: bool
    tone: Literal["WARM", "CALM", "DIRECT"]
    verbosity: Literal["BRIEF", "STANDARD", "DETAILED"]


class TopicPreferenceRequest(APIRequest):
    enabled: bool
    topics: list[Literal["FAMILY", "HEALTH_WELLNESS", "HOBBIES", "DAILY_ROUTINE", "FOOD", "MUSIC", "TRAVEL", "TECHNOLOGY", "GENERAL"]] = Field(max_length=9)


class ProactiveEngagementRequest(APIRequest):
    enabled: bool
    interval_minutes: int = Field(ge=60, le=1440)
    daily_limit: int = Field(ge=1, le=6)
    start_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    end_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class SimulatedPresenceRequest(APIRequest):
    present: bool
    duration_minutes: int = Field(default=15, ge=1, le=120)


class CompanionSessionRequest(APIRequest):
    title: str | None = Field(default=None, max_length=200)


class DeleteDataRequest(APIRequest):
    confirmation: Literal["DELETE"]


class PreferenceRequest(APIRequest):
    preference: str = Field(min_length=1, max_length=2000)


class DetectionRequest(APIRequest):
    detection_type: Literal["VISUAL_SMOKE", "VISUAL_FLAME", "SMOKE_ALARM", "SCREAM", "CRASH", "GLASS_BREAK",
                            "FALL_SUSPECTED", "DANGEROUS_ACTION", "UNRECOGNIZED_PERSON", "NIGHT_MOVEMENT"]
    confidence: float = Field(ge=0, le=1)
    source: str = Field(default="SIMULATED_DETECTOR", pattern=r"^[A-Za-z0-9_.:-]{1,100}$")
    zone: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,100}$")


class SmokeAlarmAudioRequest(APIRequest):
    audio_wav_base64: str = Field(min_length=1, max_length=5_333_336)
    zone: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,100}$")


class PoseFrame(APIRequest):
    t: float = Field(ge=0, le=86400)
    torso_y: float = Field(ge=0, le=1)
    torso_angle: float = Field(ge=0, le=180)
    confidence: float = Field(ge=0, le=1)


class FallFramesRequest(APIRequest):
    frames: list[PoseFrame] = Field(min_length=1, max_length=600)
    source: str = Field(default="SIMULATED_POSE_INPUT", pattern=r"^[A-Za-z0-9_.:-]{1,100}$")
    zone: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,100}$")


class SafetyObservationRequest(APIRequest):
    event_type: str = Field(min_length=1, max_length=80)
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    confidence: float = Field(ge=0, le=1)
    source: str = Field(min_length=1, max_length=100)
    details: str | None = Field(default=None, max_length=2000)
    observed_at: datetime | None = None


class FamiliarPersonRequest(APIRequest):
    alias: str = Field(min_length=1, max_length=80)
    consent_confirmed: bool


class SimulatedPersonObservationRequest(APIRequest):
    alias: str | None = Field(default=None, min_length=1, max_length=80)
    confidence: float = Field(ge=0, le=1)
    severity: Literal["INFO", "LOW", "MEDIUM"] = "LOW"


class NightMonitoringSettingsRequest(APIRequest):
    enabled: bool
    start_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    end_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    alert_on_movement: bool = True
    alert_on_presence: bool = True


class NightMonitoringObservationRequest(APIRequest):
    observation_type: Literal["MOVEMENT", "PERSON_PRESENCE", "NO_ACTIVITY"]
    confidence: float = Field(ge=0, le=1)
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH"] = "LOW"
    observed_at: datetime | None = None


class PatrolZoneRequest(APIRequest):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    label: str = Field(min_length=1, max_length=100)
    enabled: bool = True


class PatrolScheduleRequest(APIRequest):
    id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    days: list[int] = Field(min_length=1, max_length=7)
    start_local: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    routine: Literal["ZONE_CHECK", "ROUTE_WALK"]
    zone_ids: list[str] = Field(min_length=1, max_length=50)
    enabled: bool = True


class PatrolConfigurationRequest(APIRequest):
    zones: list[PatrolZoneRequest] = Field(max_length=50)
    schedule: list[PatrolScheduleRequest] = Field(max_length=100)


class SafetyReviewRequest(APIRequest):
    outcome: Literal["CONFIRMED", "FALSE_POSITIVE", "NEEDS_FOLLOW_UP"]
    reviewer: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=500)
    reviewed_at: datetime | None = None


class SafetyActionRequest(APIRequest):
    actor: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class SafetyEscalationRequest(APIRequest):
    priority: int = Field(ge=1, le=5)
    requested_by: str = Field(min_length=1, max_length=100)


class SimulatedEscalationAttemptRequest(APIRequest):
    result: Literal["SIMULATED_DELIVERED", "SIMULATED_FAILED", "SIMULATED_NO_RESPONSE"]
    actor: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class SimulatedContactAttemptRequest(APIRequest):
    contact_slot: Literal["PRIMARY_CONTACT", "SECONDARY_CONTACT", "CARE_TEAM"]
    channel: Literal["CALL", "TEXT"]
    result: Literal["CONNECTED", "NO_ANSWER", "FAILED"]
    actor: str = Field(min_length=1, max_length=100)


class MonthlyReportRequest(APIRequest):
    year: int = Field(ge=2000, le=2200)
    month: int = Field(ge=1, le=12)
    include_ai_summary: bool = False


def _component(request: Request, name: str):
    runtime = request.app.state.runtime
    if runtime is None or not runtime.running:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AIstyCARE runtime is not initialized.",
        )
    component = runtime.services.get(name)
    if component is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Requested service is unavailable.",
        )
    return component


# Starlette renamed the 422 constant; keep working on old and new versions.
HTTP_422 = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)

# Explicit machine-readable failure reasons from the conversation engine (2.7.6).
AI_FAILURE_STATUS = {
    "provider_failure": status.HTTP_503_SERVICE_UNAVAILABLE,
    "content_blocked": status.HTTP_502_BAD_GATEWAY,
    "internal_context_echo": status.HTTP_502_BAD_GATEWAY,
    "empty_response": status.HTTP_502_BAD_GATEWAY,
    "invalid_response": status.HTTP_502_BAD_GATEWAY,
}


def _service_result(result):
    if isinstance(result, dict) and result.get("success") is True:
        return result
    error = result.get("error", "Request could not be completed.") if isinstance(result, dict) else "Request could not be completed."
    reason = result.get("reason") if isinstance(result, dict) else None
    if reason in AI_FAILURE_STATUS:
        # AI outages are not the caller's fault: report them as 502/503 with the
        # retry hint and the fixed fallback line the robot can say.
        raise HTTPException(status_code=AI_FAILURE_STATUS[reason], detail={
            "error": str(error),
            "reason": reason,
            "retryable": bool(result.get("retryable")),
            "fallback_response": result.get("fallback_response"),
            "conversation_id": result.get("conversation_id"),
        })
    normalized = str(error).lower()
    if "not found" in normalized:
        code = status.HTTP_404_NOT_FOUND
        detail = "Requested record was not found."
    elif "safety checks failed" in normalized:
        code = status.HTTP_409_CONFLICT
        detail = str(error)
    elif ("already active" in normalized or "already exists" in normalized
          or "no copycat game is active" in normalized or "no speech interaction is active" in normalized
          or "not awaiting" in normalized or "is not awaiting" in normalized or "only a simulated delivered" in normalized
          or "maximum simulated attempts" in normalized or "outside its configured window" in normalized
          or "needs the real aisty" in normalized or "already known" in normalized
          or "training is already active" in normalized):
        code = status.HTTP_409_CONFLICT
        detail = str(error)
    elif "unavailable" in normalized or "not initialized" in normalized:
        code = status.HTTP_503_SERVICE_UNAVAILABLE
        detail = "Requested service is unavailable."
    elif any(word in normalized for word in ("must", "cannot", "unsupported", "provide ", "only valid", "only in simulation", "invalid", "restricted", "required", "consent", "select at least one")):
        code = HTTP_422
        detail = str(error)
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
        detail = "Request could not be completed."
    raise HTTPException(status_code=code, detail=detail)


class RobotExpressionRequest(APIRequest):
    expression: Literal["NEUTRAL", "HAPPY", "LOVE", "SLEEPY", "CURIOUS", "PANIC", "WORRIED", "SAD", "SURPRISED"]


class RobotLedRequest(APIRequest):
    red: int = Field(ge=0, le=255)
    green: int = Field(ge=0, le=255)
    blue: int = Field(ge=0, le=255)


class RetentionRequest(APIRequest):
    conversation_days: int | None = Field(default=None, ge=7, le=3650)
    closed_safety_event_days: int | None = Field(default=None, ge=7, le=3650)
    reminder_event_days: int | None = Field(default=None, ge=7, le=3650)
    dry_run: bool = True


class StandardRetentionRequest(APIRequest):
    important_days: int = Field(default=180, ge=7, le=3650)
    everyday_days: int = Field(default=30, ge=7, le=3650)
    dry_run: bool = True


class TimelineTaskRequest(APIRequest):
    title: str = Field(min_length=1, max_length=200)
    kind: str = Field(default="CUSTOM", pattern=r"^[A-Z_]{2,30}$")
    start_at: datetime | None = None
    duration_minutes: float = Field(default=5, ge=0.1, le=1440)
    tier: int | None = Field(default=None, ge=1, le=4)
    interruptible: bool = True
    note: str | None = Field(default=None, max_length=500)


class TimelineUpdateRequest(APIRequest):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    start_at: datetime | None = None
    duration_minutes: float | None = Field(default=None, ge=0.1, le=1440)
    tier: int | None = Field(default=None, ge=1, le=4)


class NotificationReadRequest(APIRequest):
    notification_id: int | None = Field(default=None, ge=1)


class SayRequest(APIRequest):
    text: str = Field(min_length=1, max_length=500)


class TypedRequest(APIRequest):
    text: str = Field(min_length=1, max_length=500)


class HeadRequest(APIRequest):
    pitch: float = Field(default=0, ge=-25, le=20)
    roll: float = Field(default=0, ge=-30, le=30)
    yaw: float = Field(default=0, ge=-60, le=60)


class ArmsRequest(APIRequest):
    left: float = Field(default=90, ge=-29, le=90)
    right: float = Field(default=90, ge=-29, le=90)


class LedStateRequest(APIRequest):
    state: Literal["IDLE", "LISTENING", "THINKING", "WORKING", "REMINDER", "PAUSED", "LOW_BATTERY", "ALERT",
                   "ERROR", "OFF"]


class ReactionRequest(APIRequest):
    moment: str = Field(pattern=r"^[A-Z_]{2,20}$")


class BuiltinRequest(APIRequest):
    kind: Literal["action", "image", "sound"]
    name: str = Field(min_length=1, max_length=60)


class FaceTrainRequest(APIRequest):
    name: str = Field(min_length=1, max_length=30)
    consent_confirmed: bool


class FaceRecognitionRequest(APIRequest):
    enabled: bool


class AutonomyRequest(APIRequest):
    enabled: bool


class SpeedRequest(APIRequest):
    speed: float = Field(ge=0.2, le=1.0)


class DriveRequest(APIRequest):
    linear: float = Field(ge=-1.0, le=1.0)
    angular: float = Field(ge=-1.0, le=1.0)


class ActionRequest(APIRequest):
    action: str = Field(pattern=r"^[a-z_]{2,30}$")


class ModuleControlRequest(APIRequest):
    action: Literal["start", "stop"]


def create_app(runtime=None, api_token=None, viewer_token=None, auth_limiter=None):
    """Build an API app; sensitive endpoints fail closed without a bearer token."""
    token = Config.BACKEND_API_TOKEN if api_token is None else api_token
    viewer = Config.BACKEND_VIEWER_TOKEN if viewer_token is None else viewer_token
    app = FastAPI(
        title="AIstyCARE Local API",
        version="1.0.0",
        description="Local control API. Run on loopback and configure BACKEND_API_TOKEN.",
    )
    app.state.runtime = runtime
    app.state.api_token = token
    app.state.authorizer = TokenAuthorizer(token, viewer)
    app.state.auth_limiter = auth_limiter or FailedAuthLimiter()
    app.state.api_audit = ApiAuditLog()
    app.state.data_audit_repository = DataManagementAuditRepository()
    app.state.personal_data_service = PersonalDataManagementService()
    bearer_scheme = HTTPBearer(auto_error=False)

    def require_access_token(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ):
        authorizer = app.state.authorizer
        limiter = app.state.auth_limiter
        client = request.client.host if request.client else "unknown"
        if not authorizer.configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Backend API authentication is not configured with a sufficiently long token.",
            )
        if limiter.is_locked(client):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed authentication attempts. Try again later.",
            )
        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bearer token required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        role = authorizer.role_for(credentials.credentials)
        if role is None:
            limiter.record_failure(client)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid bearer token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        limiter.record_success(client)
        request.state.role = role
        if not authorizer.allowed(role, request.method):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This token has read-only access.",
            )
        return role

    def require_admin(role: str = Depends(require_access_token)):
        if role != "ADMIN":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="Administrator access is required.")
        return role

    app.include_router(build_router(_component, _service_result, require_access_token, require_admin))

    @app.middleware("http")
    async def security_and_audit(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if request.url.path.startswith("/api/"):
            route = request.scope.get("route")
            path = getattr(route, "path", "UNMATCHED")
            if request.method == "GET" and path == "/api/v1/live" and response.status_code == 200:
                return response  # the live view asks again and again; it would fill the access log
            if request.method != "GET":  # the route only, never the content
                activity.record(IN, "dashboard", f"{request.method} {path.removeprefix('/api/v1/')}",
                                f"answer {response.status_code}", ok=response.status_code < 400, every=0.5)
            app.state.api_audit.record(
                getattr(request.state, "role", None),
                request.method,
                path,
                response.status_code,
                int((time.perf_counter() - started) * 1000),
            )
        return response

    # ------------------------------------------------------------------
    # 9.3 System control, 9.6 settings overview, 9.7 security
    # ------------------------------------------------------------------

    @app.get("/api/v1/system/modules", dependencies=[Depends(require_access_token)])
    def list_modules(request: Request):
        runtime_app = request.app.state.runtime
        if runtime_app is None or not runtime_app.running:
            raise HTTPException(status_code=503, detail="AIstyCARE runtime is not initialized.")
        return {"success": True, "mode": Config.ROBOT_MODE.upper(), "modules": runtime_app.get_module_states()}

    @app.post("/api/v1/system/modules/{module}", dependencies=[Depends(require_admin)])
    def control_module(module: str, payload: ModuleControlRequest, request: Request):
        runtime_app = request.app.state.runtime
        if runtime_app is None or not runtime_app.running:
            raise HTTPException(status_code=503, detail="AIstyCARE runtime is not initialized.")
        return _service_result(runtime_app.control_module(module, payload.action))

    @app.get("/api/v1/settings", dependencies=[Depends(require_access_token)])
    def get_all_settings(request: Request):
        runtime_app = request.app.state.runtime
        if runtime_app is None or not runtime_app.running:
            raise HTTPException(status_code=503, detail="AIstyCARE runtime is not initialized.")
        return {"success": True, "settings": runtime_app.get_settings_overview()}

    # ------------------------------------------------------------------
    # 10.2 Robot dashboard, 10.3 AI dashboard
    # ------------------------------------------------------------------

    def _robot(request):
        runtime_app = request.app.state.runtime
        if runtime_app is None or not runtime_app.running or runtime_app.robot is None:
            raise HTTPException(status_code=503, detail="Robot is unavailable.")
        return runtime_app.robot

    @app.get("/api/v1/robot", dependencies=[Depends(require_access_token)])
    def get_robot_state(request: Request):
        robot = _robot(request)
        movements = request.app.state.runtime.services.get("movements")
        return {
            "success": True,
            "state": robot.get_status(),
            "movement_routine": movements.get_status() if movements is not None else None,
            "commands": ["stop", "expression", "led"],
        }

    @app.post("/api/v1/robot/stop", dependencies=[Depends(require_admin)])
    def robot_safe_stop(request: Request):
        """Safe state: stop routines and motion, stop speech, LED off, neutral face."""
        robot = _robot(request)
        services = request.app.state.runtime.services
        results = {}
        movements = services.get("movements")
        if movements is not None:
            results["movement_routine"] = movements.stop().get("success") is True
        pet = services.get("pet")
        if pet is not None:
            pet.cancel()
        assistant = services.get("assistant")
        if assistant is not None:
            assistant.reactions.cancel()
            assistant.stop_current()  # exercises, games and running tasks end too
        results["motion"] = robot.stop() is True
        speech = services.get("speech_output")
        if speech is not None:
            results["speech"] = speech.stop().get("success") is True
        results["led"] = robot.set_led(0, 0, 0) is True
        results["expression"] = robot.set_expression("NEUTRAL") is True
        return {"success": results["motion"], "results": results, "state": robot.get_status()}

    @app.post("/api/v1/robot/expression", dependencies=[Depends(require_admin)])
    def set_robot_expression(payload: RobotExpressionRequest, request: Request):
        robot = _robot(request)
        if robot.set_expression(payload.expression) is not True:
            raise HTTPException(status_code=409, detail="Robot did not accept the expression.")
        return {"success": True, "state": robot.get_status()}

    @app.post("/api/v1/robot/led", dependencies=[Depends(require_admin)])
    def set_robot_led(payload: RobotLedRequest, request: Request):
        robot = _robot(request)
        if robot.set_led(payload.red, payload.green, payload.blue) is not True:
            raise HTTPException(status_code=409, detail="Robot did not accept the LED colour.")
        return {"success": True, "state": robot.get_status()}

    @app.get("/api/v1/ai/diagnostics", dependencies=[Depends(require_access_token)])
    def get_ai_diagnostics(request: Request, limit: int = Query(default=20, ge=1, le=100)):
        runtime_app = request.app.state.runtime
        if runtime_app is None or not runtime_app.running:
            raise HTTPException(status_code=503, detail="AIstyCARE runtime is not initialized.")
        engine = runtime_app.conversation_engine
        voice = runtime_app.services.get("voice_pipeline")
        return {
            "success": True,
            "engine": engine.get_status() if engine is not None else None,
            "recent_turns": engine.get_turn_diagnostics(limit) if engine is not None else [],
            "response_processing": engine.response_processor.get_status() if engine is not None else None,
            "provider": runtime_app.deepseek_client.get_status() if runtime_app.deepseek_client else None,
            "voice_pipeline": voice.get_metrics_summary() if voice is not None else None,
        }

    @app.post("/api/v1/system/retention", dependencies=[Depends(require_admin)])
    def apply_retention(payload: RetentionRequest):
        """On-demand retention (12.1). Defaults to a dry run that only counts."""
        from memory.retention_service import DataRetentionService
        return _service_result(DataRetentionService().apply(**payload.model_dump()))

    @app.get("/api/v1/system/retention", dependencies=[Depends(require_access_token)])
    def get_retention_status(request: Request):
        runtime_app = request.app.state.runtime
        scheduler = runtime_app.services.get("retention_scheduler") if runtime_app else None
        return {"success": True, "scheduler": scheduler.get_status() if scheduler else None}

    @app.post("/api/v1/system/retention/standard", dependencies=[Depends(require_admin)])
    def apply_standard_retention(payload: StandardRetentionRequest):
        """Owner policy: important data 6 months, everyday data 1 month. Dry run by default."""
        from memory.retention_service import DataRetentionService
        return _service_result(DataRetentionService().apply_standard_policy(**payload.model_dump()))

    # ------------------------------------------------------------------
    # Assistant, task timeline and notifications (owner requirements 2026-12-07)
    # ------------------------------------------------------------------

    @app.get("/api/v1/assistant", dependencies=[Depends(require_access_token)])
    def get_assistant(request: Request):
        return {"success": True, **_component(request, "assistant").get_status()}

    @app.get("/api/v1/timeline/tiers", dependencies=[Depends(require_access_token)])
    def get_timeline_tiers():
        from assistant.tiers import catalogue
        return {"success": True, "events": catalogue()}

    @app.get("/api/v1/timeline", dependencies=[Depends(require_access_token)])
    def get_timeline(request: Request, hours: int = Query(default=24, ge=1, le=168),
                     include_finished: bool = False):
        return {"success": True, **_component(request, "timeline").view(hours, include_finished)}

    @app.post("/api/v1/timeline", dependencies=[Depends(require_admin)])
    def add_timeline_task(payload: TimelineTaskRequest, request: Request):
        text = payload.note or payload.title
        task_payload = {"type": "REMINDER", "text": text} if payload.kind in ("REMINDER", "MEDICATION", "HEALTH_REMINDER") \
            else {"type": "CHAT", "text": text} if payload.kind == "CONVERSATION" else {"type": "CUSTOM"}
        return _service_result(_component(request, "timeline").add(
            payload.title, kind=payload.kind, start_at=payload.start_at, duration_minutes=payload.duration_minutes,
            tier=payload.tier, interruptible=payload.interruptible, payload=task_payload))

    @app.patch("/api/v1/timeline/{task_id}", dependencies=[Depends(require_admin)])
    def update_timeline_task(task_id: int, payload: TimelineUpdateRequest, request: Request):
        return _service_result(_component(request, "timeline").update(task_id, **payload.model_dump()))

    @app.post("/api/v1/timeline/{task_id}/{action}", dependencies=[Depends(require_admin)])
    def finish_timeline_task(task_id: int, action: Literal["cancel", "complete"], request: Request):
        timeline = _component(request, "timeline")
        result = timeline.cancel(task_id) if action == "cancel" else timeline.complete(task_id)
        return _service_result(result)

    @app.get("/api/v1/notifications", dependencies=[Depends(require_access_token)])
    def list_notifications(request: Request, limit: int = Query(default=50, ge=1, le=300), unread_only: bool = False):
        center = _component(request, "notifications")
        return {"success": True, "unread": center.unread_count(), "notifications": center.list(limit, unread_only)}

    @app.post("/api/v1/notifications/read", dependencies=[Depends(require_access_token)])
    def read_notifications(payload: NotificationReadRequest, request: Request):
        return _component(request, "notifications").mark_read(payload.notification_id)

    # ------------------------------------------------------------------
    # Manual controls (owner request 2026-12-07, item 5) and faces (item 2)
    # ------------------------------------------------------------------

    @app.post("/api/v1/robot/say", dependencies=[Depends(require_admin)])
    def robot_say(payload: SayRequest, request: Request):
        return _service_result(_component(request, "speech_output").speak(payload.text))

    @app.post("/api/v1/robot/head", dependencies=[Depends(require_admin)])
    def robot_head(payload: HeadRequest, request: Request):
        robot = _robot(request)
        if robot.move_head(payload.pitch, payload.roll, payload.yaw) is not True:
            raise HTTPException(status_code=409, detail="Robot did not accept the head position.")
        return {"success": True}

    @app.post("/api/v1/robot/arms", dependencies=[Depends(require_admin)])
    def robot_arms(payload: ArmsRequest, request: Request):
        robot = _robot(request)
        if robot.move_arms(payload.left, payload.right) is not True:
            raise HTTPException(status_code=409, detail="Robot did not accept the arm positions.")
        return {"success": True}

    @app.post("/api/v1/robot/led-state", dependencies=[Depends(require_admin)])
    def robot_led_state(payload: LedStateRequest, request: Request):
        from assistant import led_scheme
        if not led_scheme.apply(_robot(request), payload.state):
            raise HTTPException(status_code=409, detail="Robot did not accept the LED state.")
        return {"success": True, "state": payload.state}

    @app.post("/api/v1/robot/reaction", dependencies=[Depends(require_admin)])
    def robot_reaction(payload: ReactionRequest, request: Request):
        from assistant.reactions import REACTIONS
        if payload.moment not in REACTIONS:
            raise HTTPException(status_code=422, detail=f"moment must be one of {sorted(REACTIONS)}.")
        return {"success": _component(request, "assistant").reactions.react(payload.moment)}

    @app.get("/api/v1/robot/builtins", dependencies=[Depends(require_access_token)])
    def list_builtins():
        """Misty's own actions, images and sounds, and when Aisty uses them by itself."""
        from assistant.reactions import BUILTIN, OTHER_TRIGGERS
        from robot.builtins import catalogue
        used = [{"when": when, "action": action, "sound": sound} for action, sound, when in BUILTIN.values()]
        return {"success": True, **catalogue(), "used": used + OTHER_TRIGGERS}

    @app.post("/api/v1/robot/builtins", dependencies=[Depends(require_admin)])
    def run_builtin(payload: BuiltinRequest, request: Request):
        from robot.builtins import ACTIONS, IMAGES, SOUNDS
        if payload.name not in {"action": ACTIONS, "image": IMAGES, "sound": SOUNDS}[payload.kind]:
            raise HTTPException(status_code=422, detail=f"Unknown built-in {payload.kind}.")
        if payload.kind == "action":
            reactions = _component(request, "assistant").reactions
            reason = reactions.busy_reason() or "the robot refused it"
            done = reactions.play_action(payload.name)
        else:
            robot = _robot(request)
            done = (robot.show_image if payload.kind == "image" else robot.play_sound)(payload.name)
            reason = "the robot refused it"
        if done is not True:
            raise HTTPException(status_code=409, detail=f"Not done: {reason}.")
        return {"success": True}

    @app.post("/api/v1/assistant/request", dependencies=[Depends(require_admin)])
    def assistant_typed_request(payload: TypedRequest, request: Request):
        """Type a request instead of saying it after "Hello Aisty"."""
        activity.record(IN, "typed", "Typed request", payload.text)
        return {"success": True, **_component(request, "assistant").handle_request(payload.text, source="typed")}

    @app.post("/api/v1/assistant/wake", dependencies=[Depends(require_admin)])
    def assistant_wake(request: Request):
        """Act as if someone said "Hello Aisty" (Aisty asks and listens)."""
        import threading as _threading
        assistant = _component(request, "assistant")
        if not callable(getattr(assistant.robot, "record_audio", None)):
            raise HTTPException(status_code=409, detail="Listening needs the real Aisty (ROBOT_MODE=REAL).")
        _threading.Thread(target=assistant.handle_wake, daemon=True).start()
        return {"success": True, "message": "Aisty is asking what you need."}

    @app.get("/api/v1/robot/autonomy", dependencies=[Depends(require_access_token)])
    def get_autonomy(request: Request):
        return {"success": True, **_component(request, "motion").get_status()}

    @app.put("/api/v1/robot/autonomy", dependencies=[Depends(require_admin)])
    def set_autonomy(payload: AutonomyRequest, request: Request):
        return _component(request, "motion").set_enabled(payload.enabled)

    @app.get("/api/v1/vision", dependencies=[Depends(require_access_token)])
    def get_vision(request: Request):
        return {"success": True, **_component(request, "vision").get_status()}

    @app.put("/api/v1/vision", dependencies=[Depends(require_admin)])
    def set_vision(payload: AutonomyRequest, request: Request):
        """The camera stays on (owner 2026-12-09: all sensors always on); this only restarts it."""
        if not payload.enabled:
            raise HTTPException(status_code=409, detail="Aisty's sensors, camera included, are always on.")
        vision = _component(request, "vision")
        vision.enabled = True
        vision.start()
        return {"success": True, "enabled": vision.enabled}

    @app.get("/api/v1/perception", dependencies=[Depends(require_access_token)])
    def get_perception(request: Request):
        """What Aisty perceives right now (all sensors together) and what it noticed lately."""
        return {"success": True, **_component(request, "perception").get_status()}

    @app.put("/api/v1/robot/speed", dependencies=[Depends(require_admin)])
    def set_motion_speed(payload: SpeedRequest, request: Request):
        """Self-movement speed, 0.2 (turtle) .. 1.0 (rabbit), within the robot's speed cap."""
        return _component(request, "motion").set_speed(payload.speed)

    @app.post("/api/v1/robot/drive", dependencies=[Depends(require_admin)])
    def drive_pad(payload: DriveRequest, request: Request):
        """Drive pad: send while the button is held; (0, 0) stops. Sensor checks apply."""
        result = _component(request, "pet").manual_drive(payload.linear, payload.angular)
        if not result.get("success"):
            raise HTTPException(status_code=409, detail=f"Not driving: {result.get('reason')}.")
        return result

    @app.get("/api/v1/robot/pet", dependencies=[Depends(require_access_token)])
    def get_pet(request: Request):
        return {"success": True, **_component(request, "pet").get_status()}

    @app.put("/api/v1/robot/pet", dependencies=[Depends(require_admin)])
    def set_pet(payload: AutonomyRequest, request: Request):
        return _component(request, "pet").set_enabled(payload.enabled)

    @app.post("/api/v1/robot/pet/behaviour", dependencies=[Depends(require_admin)])
    def run_pet_behaviour(payload: ActionRequest, request: Request):
        """Start come here / follow me / handshake / look at me (runs in the background)."""
        pet = _component(request, "pet")
        if payload.action == "stay":
            pet.cancel()
            return {"success": True, "behaviour": "stay"}
        reason = pet.check(payload.action)
        if reason:
            raise HTTPException(status_code=409, detail=f"Not started: {reason}.")
        threading.Thread(target=pet.run, args=(payload.action,), daemon=True).start()
        return {"success": True, "behaviour": payload.action}

    @app.post("/api/v1/robot/action", dependencies=[Depends(require_admin)])
    def run_robot_action(payload: ActionRequest, request: Request):
        """Run one safe move from the menu; the same safety checks as DeepSeek's choices apply."""
        result = _component(request, "motion").perform(payload.action, requested=True)
        if not result.get("success"):
            raise HTTPException(status_code=409, detail=f"Move not done: {result.get('reason')}.")
        return result

    @app.get("/api/v1/faces", dependencies=[Depends(require_access_token)])
    def list_faces(request: Request):
        faces = _component(request, "faces")
        result = faces.list_faces()
        return {**result, "status": faces.get_status()} if result.get("success") else _service_result(result)

    @app.post("/api/v1/faces/train", dependencies=[Depends(require_admin)])
    def train_face(payload: FaceTrainRequest, request: Request):
        return _service_result(_component(request, "faces").train(payload.name, payload.consent_confirmed))

    @app.delete("/api/v1/faces/{name}", dependencies=[Depends(require_admin)])
    def forget_face(name: str, request: Request):
        return _service_result(_component(request, "faces").forget(name))

    @app.put("/api/v1/faces/recognition", dependencies=[Depends(require_admin)])
    def set_face_recognition(payload: FaceRecognitionRequest, request: Request):
        return _service_result(_component(request, "faces").set_recognition(payload.enabled))

    @app.get("/api/v1/help", dependencies=[Depends(require_access_token)])
    def get_help():
        from assistant import led_scheme
        from assistant.reactions import REACTIONS
        from assistant.tiers import catalogue
        return {"success": True, "leds": led_scheme.legend(), "tiers": catalogue(),
                "reactions": sorted(REACTIONS)}

    @app.get("/api/v1/system/security", dependencies=[Depends(require_admin)])
    def get_security_status(request: Request):
        authorizer = request.app.state.authorizer
        return {
            "success": True,
            "viewer_token_configured": len(authorizer.viewer_token) >= TokenAuthorizer.MIN_LENGTH,
            "bind_address": "127.0.0.1",
            "failed_auth_limiter": request.app.state.auth_limiter.status(),
            "api_audit": request.app.state.api_audit.summary(),
        }

    @app.get("/api/v1/system/api-audit", dependencies=[Depends(require_admin)])
    def get_api_audit(request: Request, limit: int = Query(default=100, ge=1, le=1000)):
        return {"success": True, "entries": request.app.state.api_audit.recent(limit)}

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "AIstyCARE"}

    @app.get("/dashboard", include_in_schema=False)
    def dashboard():
        dashboard_file = Path(__file__).parent / "static" / "dashboard.html"
        return FileResponse(
            dashboard_file,
            media_type="text/html",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/v1/status", dependencies=[Depends(require_access_token)])
    def get_status(request: Request):
        runtime_app = request.app.state.runtime
        if runtime_app is None or not runtime_app.running:
            raise HTTPException(status_code=503, detail="AIstyCARE runtime is not initialized.")
        result = runtime_app.get_system_status()
        components = {}
        if runtime_app.robot is not None:
            components["robot"] = runtime_app.robot.get_status()
        if runtime_app.deepseek_client is not None:
            components["ai"] = runtime_app.deepseek_client.get_status()
        if runtime_app.conversation_engine is not None:
            components["conversation"] = runtime_app.conversation_engine.get_status()
        if runtime_app.reminder_scheduler is not None:
            components["reminder_scheduler"] = runtime_app.reminder_scheduler.get_status()
        reminder_service = runtime_app.services.get("reminders")
        if reminder_service is not None:
            components["reminders"] = reminder_service.get_status()
        reminder_notifications = runtime_app.services.get("reminder_notifications")
        if reminder_notifications is not None:
            components["reminder_notifications"] = reminder_notifications.get_status()
        if runtime_app.proactive_scheduler is not None:
            components["proactive_scheduler"] = runtime_app.proactive_scheduler.get_status()
        report_service = runtime_app.services.get("reports")
        if report_service is not None:
            components["reports"] = report_service.get_status()
        speech_service = runtime_app.services.get("speech_to_text")
        if speech_service is not None:
            components["speech_input"] = speech_service.get_status()
        voice_activity = runtime_app.services.get("voice_activity")
        if voice_activity is not None:
            components["voice_activity"] = voice_activity.get_status()
        speech_interaction = runtime_app.services.get("speech_interaction")
        if speech_interaction is not None:
            components["speech_interaction"] = speech_interaction.get_status()
        speech_output = runtime_app.services.get("speech_output")
        if speech_output is not None:
            components["speech_output"] = speech_output.get_status()
        voice_pipeline = runtime_app.services.get("voice_pipeline")
        if voice_pipeline is not None:
            components["voice_pipeline"] = voice_pipeline.get_status()
        communication_style = runtime_app.services.get("communication_style")
        if communication_style is not None:
            components["communication_style"] = communication_style.get_status()
        topic_preferences = runtime_app.services.get("topic_preferences")
        if topic_preferences is not None:
            components["topic_preferences"] = topic_preferences.get_status()
        database_backups = runtime_app.services.get("database_backups")
        if database_backups is not None:
            components["database_backups"] = database_backups.get_status()
        runtime_history = runtime_app.services.get("runtime_history")
        if runtime_history is not None:
            components["runtime_history"] = runtime_history.get_status()
        maintenance_repository = runtime_app.services.get("maintenance_events")
        if maintenance_repository is not None:
            components["maintenance_events"] = maintenance_repository.get_status()
        proactive_service = runtime_app.services.get("proactive_engagement")
        if proactive_service is not None:
            components["proactive_engagement"] = proactive_service.get_status()
        patrol_service = runtime_app.services.get("patrol")
        if patrol_service is not None:
            components["patrol"] = patrol_service.get_status()
        person_observations = runtime_app.services.get("person_observations")
        if person_observations is not None:
            components["person_observations"] = person_observations.get_status()
        safety_escalations = runtime_app.services.get("safety_escalations")
        if safety_escalations is not None:
            components["safety_escalations"] = safety_escalations.get_status()
        night_monitoring = runtime_app.services.get("night_monitoring")
        if night_monitoring is not None:
            components["night_monitoring"] = night_monitoring.get_status()
        movement_service = runtime_app.services.get("movements")
        if movement_service is not None:
            components["movements"] = movement_service.get_status()
        copycat_service = runtime_app.services.get("copycat_game")
        if copycat_service is not None:
            components["copycat_game"] = copycat_service.get_status()
        reading_service = runtime_app.services.get("reading")
        if reading_service is not None:
            components["reading"] = reading_service.get_status()
        quiet_hours_service = runtime_app.services.get("quiet_hours")
        if quiet_hours_service is not None:
            components["quiet_hours"] = quiet_hours_service.get_status()
        simulated_presence = runtime_app.services.get("simulated_presence")
        if simulated_presence is not None:
            components["presence"] = simulated_presence.get_status()
        diagnostics_repository = runtime_app.services.get("diagnostics_repository")
        components["diagnostics"] = (
            diagnostics_repository.get_status()
            if diagnostics_repository is not None
            else diagnostic_events.get_status()
        )
        result["components"] = components
        return result

    @app.get("/api/v1/system/backups", dependencies=[Depends(require_access_token)])
    def list_database_backups(request: Request, limit: int = Query(default=50, ge=1, le=100)):
        return _service_result(_component(request, "database_backups").list_backups(limit))

    @app.post("/api/v1/system/backups", dependencies=[Depends(require_access_token)])
    def create_database_backup(request: Request):
        return _service_result(_component(request, "database_backups").create_backup())

    @app.post("/api/v1/system/backups/{filename}/verify", dependencies=[Depends(require_access_token)])
    def verify_database_backup(filename: str, request: Request):
        result = _component(request, "database_backups").verify_backup(filename)
        if not result.get("success"):
            raise HTTPException(status_code=404, detail=result.get("error", "Backup file was not found."))
        return result

    @app.get("/api/v1/system/maintenance-events", dependencies=[Depends(require_access_token)])
    def list_maintenance_events(request: Request, limit: int = Query(default=100, ge=1, le=500)):
        try:
            events = _component(request, "maintenance_events").list_recent(limit)
        except Exception:
            raise HTTPException(status_code=503, detail="Maintenance history is unavailable.")
        return {"success": True, "events": events}

    @app.post("/api/v1/chat", dependencies=[Depends(require_access_token)])
    def chat(payload: ChatRequest, request: Request):
        service = _component(request, "companion")
        chat_arguments = {
            "conversation_id": payload.conversation_id,
            "speak_response": payload.speak_response,
        }
        if payload.self_reported_cue is not None:
            chat_arguments["self_reported_cue"] = payload.self_reported_cue
        return _service_result(service.chat(payload.message, **chat_arguments))

    @app.post("/api/v1/activities", dependencies=[Depends(require_access_token)])
    def companion_activity(payload: ActivityRequest, request: Request):
        return _service_result(_component(request, "companion").create_activity(
            payload.activity,
            topic=payload.topic,
            conversation_id=payload.conversation_id,
            speak_response=payload.speak_response,
        ))

    @app.post("/api/v1/reading/sessions", dependencies=[Depends(require_access_token)])
    def start_reading_session(payload: CompanionSessionRequest, request: Request):
        return _service_result(_component(request, "reading").start_session(payload.title))

    @app.get("/api/v1/reading/sessions/{session_id}", dependencies=[Depends(require_access_token)])
    def get_reading_session(session_id: int, request: Request):
        return _service_result(_component(request, "reading").get_session_summary(session_id))

    @app.post("/api/v1/reading/sessions/{session_id}/end", dependencies=[Depends(require_access_token)])
    def end_reading_session(session_id: int, request: Request):
        return _service_result(_component(request, "reading").end_session(session_id))

    @app.post("/api/v1/reading/read-aloud", dependencies=[Depends(require_access_token)])
    def read_aloud(payload: ReadingTextRequest, request: Request):
        return _service_result(_component(request, "reading").read_aloud(payload.text))

    @app.post("/api/v1/reading/discuss", dependencies=[Depends(require_access_token)])
    def discuss_reading(payload: ReadingDiscussionRequest, request: Request):
        return _service_result(_component(request, "reading").discuss(
            payload.question,
            session_id=payload.session_id,
            speak_response=payload.speak_response,
        ))

    @app.post("/api/v1/reading/continue", dependencies=[Depends(require_access_token)])
    def continue_reading_story(payload: StoryContinueRequest, request: Request):
        return _service_result(_component(request, "reading").continue_story(
            session_id=payload.session_id,
            topic=payload.topic,
            words=payload.words,
            speak_response=payload.speak_response,
        ))

    @app.get("/api/v1/companion/ambient", dependencies=[Depends(require_access_token)])
    def get_ambient_presence(request: Request):
        return _component(request, "ambient_presence").get_status()

    @app.put("/api/v1/companion/ambient", dependencies=[Depends(require_access_token)])
    def configure_ambient_presence(payload: AmbientPresenceRequest, request: Request):
        return _service_result(_component(request, "ambient_presence").configure(
            payload.enabled,
            interval_seconds=payload.interval_seconds,
            allow_movement=payload.allow_movement,
        ))

    @app.post("/api/v1/companion/movements", dependencies=[Depends(require_access_token)])
    def start_companion_movement(payload: MovementRoutineRequest, request: Request):
        return _service_result(_component(request, "movements").start(payload.routine))

    @app.post("/api/v1/companion/movements/stop", dependencies=[Depends(require_access_token)])
    def stop_companion_movement(request: Request):
        return _service_result(_component(request, "movements").stop())

    @app.post("/api/v1/companion/copycat/start", dependencies=[Depends(require_access_token)])
    def start_copycat_game(request: Request):
        return _service_result(_component(request, "copycat_game").start())

    @app.post("/api/v1/companion/copycat/observe", dependencies=[Depends(require_access_token)])
    def submit_copycat_gesture(payload: CopycatGestureRequest, request: Request):
        return _service_result(_component(request, "copycat_game").observe(payload.gesture))

    @app.post("/api/v1/companion/copycat/cancel", dependencies=[Depends(require_access_token)])
    def cancel_copycat_game(request: Request):
        return _service_result(_component(request, "copycat_game").cancel())

    @app.post("/api/v1/voice/transcribe", dependencies=[Depends(require_access_token)])
    def transcribe_voice(payload: VoiceChatRequest, request: Request):
        try:
            audio = base64.b64decode(payload.audio_wav_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(
                status_code=HTTP_422,
                detail="audio_wav_base64 must be valid base64 WAV audio.",
            )
        return _service_result(_component(request, "speech_to_text").transcribe_wav(audio))

    @app.post("/api/v1/voice/activity", dependencies=[Depends(require_access_token)])
    def analyze_voice_activity(payload: VoiceActivityRequest, request: Request):
        try:
            audio = base64.b64decode(payload.audio_wav_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(
                status_code=HTTP_422,
                detail="audio_wav_base64 must be valid base64 WAV audio.",
            )
        return _service_result(_component(request, "voice_activity").analyze_wav(audio))

    @app.post("/api/v1/voice/chat", dependencies=[Depends(require_access_token)])
    def voice_chat(payload: VoiceChatRequest, request: Request):
        """Voice turn: WAV -> speech detection -> transcription -> AI -> optional speech (7.3)."""
        try:
            audio = base64.b64decode(payload.audio_wav_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(
                status_code=HTTP_422,
                detail="audio_wav_base64 must be valid base64 WAV audio.",
            )
        return _service_result(_component(request, "voice_pipeline").process(
            audio,
            conversation_id=payload.conversation_id,
            speak_response=payload.speak_response,
        ))

    @app.get("/api/v1/voice/settings", dependencies=[Depends(require_access_token)])
    def get_voice_settings(request: Request):
        return _component(request, "speech_output").get_status()

    @app.put("/api/v1/voice/settings", dependencies=[Depends(require_access_token)])
    def update_voice_settings(payload: VoiceSettingsRequest, request: Request):
        return _service_result(_component(request, "speech_output").configure_voice(
            speech_rate=payload.speech_rate, pitch=payload.pitch, volume=payload.volume,
        ))

    @app.post("/api/v1/voice/stop", dependencies=[Depends(require_access_token)])
    def stop_voice_playback(request: Request):
        return _service_result(_component(request, "speech_output").stop())

    @app.get("/api/v1/voice/state", dependencies=[Depends(require_access_token)])
    def get_voice_interaction_state(request: Request):
        return _component(request, "speech_interaction").get_status()

    @app.post("/api/v1/voice/interrupt", dependencies=[Depends(require_access_token)])
    def interrupt_voice_interaction(request: Request):
        return _service_result(_component(request, "speech_interaction").interrupt())

    @app.post("/api/v1/sessions", dependencies=[Depends(require_access_token)])
    def start_companion_session(payload: CompanionSessionRequest, request: Request):
        return _service_result(_component(request, "companion").start_session(payload.title))

    @app.get("/api/v1/sessions", dependencies=[Depends(require_access_token)])
    def list_companion_sessions(request: Request, limit: int = Query(default=50, ge=1, le=200)):
        sessions = app.state.personal_data_service.list_sessions(limit=limit)
        return {"success": True, "sessions": sessions}

    @app.get("/api/v1/sessions/{session_id}", dependencies=[Depends(require_access_token)])
    def get_companion_session(
        session_id: int,
        request: Request,
        include_ai_summary: bool = Query(default=False),
    ):
        if session_id < 1:
            raise HTTPException(status_code=422, detail="session_id must be a positive integer.")
        companion = _component(request, "companion")
        try:
            session_data = app.state.personal_data_service.get_session_summary_data(
                session_id,
                include_messages=include_ai_summary,
            )
        except Exception:
            raise HTTPException(status_code=503, detail="Session summary data is unavailable.")
        if session_data is None:
            raise HTTPException(status_code=404, detail="Requested record was not found.")
        return _service_result(companion.get_session_summary(
            session_id,
            include_ai_summary=include_ai_summary,
            session_data=session_data,
        ))

    @app.get("/api/v1/sessions/{session_id}/messages", dependencies=[Depends(require_access_token)])
    def export_companion_session(session_id: int, request: Request, limit: int = Query(default=1000, ge=1, le=5000)):
        messages = app.state.personal_data_service.export_session_messages(session_id, limit=limit)
        if messages is None:
            raise HTTPException(status_code=404, detail="Requested record was not found.")
        return {
            "success": True,
            "session_id": session_id,
            "messages": messages,
        }

    @app.post("/api/v1/sessions/{session_id}/end", dependencies=[Depends(require_access_token)])
    def end_companion_session(session_id: int, request: Request):
        return _service_result(_component(request, "companion").end_session(session_id))

    @app.delete("/api/v1/sessions/{session_id}", dependencies=[Depends(require_access_token)])
    def delete_companion_session(session_id: int, payload: DeleteDataRequest, request: Request):
        deleted = app.state.personal_data_service.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Requested record was not found.")
        return {"success": True, "session_id": session_id, "deleted": True}

    @app.get("/api/v1/memories", dependencies=[Depends(require_access_token)])
    def list_memories(request: Request, limit: int = Query(default=100, ge=1, le=500)):
        memories = app.state.personal_data_service.list_memories(limit=limit)
        return {"success": True, "memories": memories}

    @app.delete("/api/v1/memories/{memory_id}", dependencies=[Depends(require_access_token)])
    def delete_memory(memory_id: int, payload: DeleteDataRequest, request: Request):
        deleted = app.state.personal_data_service.delete_memory(memory_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Requested record was not found.")
        return {"success": True, "memory_id": memory_id, "deleted": True}

    @app.get("/api/v1/preferences", dependencies=[Depends(require_access_token)])
    def get_preferences(request: Request):
        return app.state.personal_data_service.list_preferences()

    @app.post("/api/v1/preferences", dependencies=[Depends(require_access_token)])
    def save_preference(payload: PreferenceRequest, request: Request):
        return app.state.personal_data_service.save_preference(payload.preference)

    @app.get("/api/v1/audit/data", dependencies=[Depends(require_access_token)])
    def list_data_audit(limit: int = Query(default=100, ge=1, le=500)):
        try:
            return {"success": True, "events": app.state.data_audit_repository.list_recent(limit)}
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Data audit storage is unavailable.",
            )

    @app.get("/api/v1/diagnostics/events", dependencies=[Depends(require_access_token)])
    def list_diagnostic_events(
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        module: str | None = Query(default=None, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$"),
        kind: Literal["MODULE_STATUS", "MODULE_ERROR"] | None = None,
    ):
        runtime_app = request.app.state.runtime
        repository = (
            runtime_app.services.get("diagnostics_repository")
            if runtime_app is not None and runtime_app.running
            else None
        )
        if repository is None:
            return {
                "success": True,
                "persistent": False,
                "events": diagnostic_events.list_recent(limit=limit, module=module, kind=kind),
            }
        try:
            events = repository.list_recent(limit=limit, module=module, kind=kind)
        except Exception:
            raise HTTPException(status_code=503, detail="Diagnostic history is unavailable.")
        return {"success": True, "persistent": True, "events": events}

    @app.get("/api/v1/reminders", dependencies=[Depends(require_access_token)])
    def list_reminders(
        request: Request,
        limit: int = Query(default=100, ge=1, le=100),
        reminder_status: Literal["ACTIVE", "COMPLETED", "CANCELLED"] | None = Query(default=None, alias="status"),
    ):
        return _service_result(_component(request, "reminders").list_reminders(limit, reminder_status))

    @app.get("/api/v1/settings/quiet-hours", dependencies=[Depends(require_access_token)])
    def get_quiet_hours(request: Request):
        return _component(request, "quiet_hours").get_settings()

    @app.put("/api/v1/settings/quiet-hours", dependencies=[Depends(require_access_token)])
    def update_quiet_hours(payload: QuietHoursRequest, request: Request):
        try:
            return _component(request, "quiet_hours").update_settings(
                payload.enabled,
                payload.start_local,
                payload.end_local,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.get("/api/v1/settings/communication-style", dependencies=[Depends(require_access_token)])
    def get_communication_style(request: Request):
        return _service_result(_component(request, "communication_style").get_settings())

    @app.put("/api/v1/settings/communication-style", dependencies=[Depends(require_access_token)])
    def update_communication_style(payload: CommunicationStyleRequest, request: Request):
        return _service_result(_component(request, "communication_style").update_settings(
            payload.enabled,
            payload.tone,
            payload.verbosity,
        ))

    @app.get("/api/v1/settings/topic-preferences", dependencies=[Depends(require_access_token)])
    def get_topic_preferences(request: Request):
        return _service_result(_component(request, "topic_preferences").get_settings())

    @app.put("/api/v1/settings/topic-preferences", dependencies=[Depends(require_access_token)])
    def update_topic_preferences(payload: TopicPreferenceRequest, request: Request):
        return _service_result(_component(request, "topic_preferences").update_settings(
            payload.enabled,
            payload.topics,
        ))

    @app.get("/api/v1/settings/proactive-engagement", dependencies=[Depends(require_access_token)])
    def get_proactive_engagement_settings(request: Request):
        return _service_result(_component(request, "proactive_engagement").get_settings())

    @app.put("/api/v1/settings/proactive-engagement", dependencies=[Depends(require_access_token)])
    def update_proactive_engagement_settings(payload: ProactiveEngagementRequest, request: Request):
        return _service_result(_component(request, "proactive_engagement").update_settings(
            payload.enabled,
            payload.interval_minutes,
            payload.daily_limit,
            payload.start_local,
            payload.end_local,
        ))

    @app.get("/api/v1/proactive-engagement/events", dependencies=[Depends(require_access_token)])
    def list_proactive_engagement_events(request: Request, limit: int = Query(default=50, ge=1, le=200)):
        return _service_result(_component(request, "proactive_engagement").list_events(limit))

    @app.get("/api/v1/presence", dependencies=[Depends(require_access_token)])
    def get_presence(request: Request):
        return _component(request, "simulated_presence").get_status()

    @app.put("/api/v1/presence/simulation", dependencies=[Depends(require_access_token)])
    def set_simulated_presence(payload: SimulatedPresenceRequest, request: Request):
        return _service_result(_component(request, "simulated_presence").set_presence(
            payload.present,
            payload.duration_minutes,
        ))

    @app.post("/api/v1/reminders", dependencies=[Depends(require_access_token)])
    def create_reminder(payload: ReminderCreateRequest, request: Request):
        return _service_result(_component(request, "reminders").create_reminder(**payload.model_dump()))

    @app.get("/api/v1/reminders/status", dependencies=[Depends(require_access_token)])
    def get_reminder_service_status(request: Request):
        return _component(request, "reminders").get_status()

    @app.get("/api/v1/reminder-events", dependencies=[Depends(require_access_token)])
    def list_recent_reminder_events(request: Request, limit: int = Query(default=100, ge=1, le=500)):
        return _service_result(_component(request, "reminders").list_recent_events(limit))

    @app.get("/api/v1/reminders/escalation", dependencies=[Depends(require_access_token)])
    def get_reminder_escalation(request: Request):
        return {"success": True, "escalation": _component(request, "reminders").get_escalation_settings()}

    @app.put("/api/v1/reminders/escalation", dependencies=[Depends(require_access_token)])
    def update_reminder_escalation(payload: ReminderEscalationRequest, request: Request):
        return _service_result(_component(request, "reminders").configure_escalation(
            payload.enabled, payload.repeat_minutes, payload.max_escalations,
        ))

    @app.get("/api/v1/reminders/adherence", dependencies=[Depends(require_access_token)])
    def get_medication_adherence(request: Request, days: int = Query(default=30, ge=1, le=366)):
        return _service_result(_component(request, "reminders").get_adherence_summary(days))

    @app.get("/api/v1/reminders/{reminder_id}", dependencies=[Depends(require_access_token)])
    def get_reminder(reminder_id: int, request: Request):
        return _service_result(_component(request, "reminders").get_reminder(reminder_id))

    @app.get("/api/v1/reminders/{reminder_id}/events", dependencies=[Depends(require_access_token)])
    def get_reminder_events(reminder_id: int, request: Request):
        return _service_result(_component(request, "reminders").get_reminder_events(reminder_id))

    @app.patch("/api/v1/reminders/{reminder_id}", dependencies=[Depends(require_access_token)])
    def update_reminder(reminder_id: int, payload: ReminderUpdateRequest, request: Request):
        return _service_result(_component(request, "reminders").update_reminder(
            reminder_id,
            **payload.model_dump(exclude_unset=True),
        ))

    @app.delete("/api/v1/reminders/{reminder_id}", dependencies=[Depends(require_access_token)])
    def delete_reminder(reminder_id: int, request: Request):
        return _service_result(_component(request, "reminders").delete_reminder(reminder_id))

    @app.post("/api/v1/reminders/{reminder_id}/cancel", dependencies=[Depends(require_access_token)])
    def cancel_reminder(reminder_id: int, request: Request):
        return _service_result(_component(request, "reminders").cancel_reminder(reminder_id))

    @app.post("/api/v1/reminders/{reminder_id}/acknowledge", dependencies=[Depends(require_access_token)])
    def acknowledge_reminder(
        reminder_id: int,
        payload: ReminderAcknowledgementRequest,
        request: Request,
    ):
        return _service_result(_component(request, "reminders").acknowledge_reminder(
            reminder_id,
            acknowledgement=payload.acknowledgement,
            speak_follow_up=payload.speak_follow_up,
        ))

    @app.post("/api/v1/reminders/{reminder_id}/snooze", dependencies=[Depends(require_access_token)])
    def snooze_reminder(reminder_id: int, payload: ReminderSnoozeRequest, request: Request):
        return _service_result(_component(request, "reminders").snooze_reminder(
            reminder_id,
            minutes=payload.minutes,
        ))

    @app.get("/api/v1/safety/events", dependencies=[Depends(require_access_token)])
    def list_safety_events(
        request: Request,
        limit: int = Query(default=100, ge=1, le=500),
        event_status: str | None = Query(default=None, alias="status"),
        start_at: datetime | None = None,
        end_at: datetime | None = None,
    ):
        return _service_result(_component(request, "safety_events").list_events(
            limit=limit,
            status=event_status,
            start_at=start_at,
            end_at=end_at,
        ))

    @app.get("/api/v1/safety/patrol", dependencies=[Depends(require_access_token)])
    def get_patrol_configuration(request: Request):
        return _service_result(_component(request, "patrol").get_configuration())

    @app.put("/api/v1/safety/patrol", dependencies=[Depends(require_access_token)])
    def update_patrol_configuration(payload: PatrolConfigurationRequest, request: Request):
        return _service_result(_component(request, "patrol").update_configuration(
            [zone.model_dump() for zone in payload.zones],
            [entry.model_dump() for entry in payload.schedule],
        ))

    @app.post("/api/v1/safety/patrol/start", dependencies=[Depends(require_access_token)])
    def start_patrol(request: Request):
        return _service_result(_component(request, "patrol").start())

    @app.post("/api/v1/safety/patrol/stop", dependencies=[Depends(require_access_token)])
    def stop_patrol(request: Request):
        return _service_result(_component(request, "patrol").stop())

    @app.post("/api/v1/safety/events", dependencies=[Depends(require_access_token)])
    def record_safety_event(payload: SafetyObservationRequest, request: Request):
        result = _service_result(_component(request, "safety_events").record_observation(**payload.model_dump()))
        result["emergency_confirmed"] = False
        return result

    @app.get("/api/v1/safety/detections/status", dependencies=[Depends(require_access_token)])
    def get_detection_status(request: Request):
        return _component(request, "detection_pipeline").get_status()

    @app.post("/api/v1/safety/detections", dependencies=[Depends(require_access_token)])
    def ingest_detection(payload: DetectionRequest, request: Request):
        """Detector output (or simulated detector input) -> policy -> reviewed event."""
        return _service_result(_component(request, "detection_pipeline").ingest(
            payload.detection_type, payload.confidence, payload.source, zone=payload.zone,
        ))

    @app.post("/api/v1/safety/detect/smoke-alarm", dependencies=[Depends(require_access_token)])
    def detect_smoke_alarm(payload: SmokeAlarmAudioRequest, request: Request):
        try:
            audio = base64.b64decode(payload.audio_wav_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=HTTP_422,
                                detail="audio_wav_base64 must be valid base64 WAV audio.")
        analysis = _service_result(_component(request, "smoke_alarm_detector").analyze_wav(audio))
        decision = None
        if analysis.get("detected"):
            decision = _component(request, "detection_pipeline").ingest(
                "SMOKE_ALARM", analysis["confidence"], "T3_AUDIO_DETECTOR", zone=payload.zone)
        return {"success": True, "analysis": analysis, "decision": decision}

    @app.post("/api/v1/safety/detect/fall", dependencies=[Depends(require_access_token)])
    def detect_fall(payload: FallFramesRequest, request: Request):
        frames = [frame.model_dump() for frame in payload.frames]
        analysis = _service_result(_component(request, "fall_detector").classify(frames))
        decision = None
        if analysis.get("fall_suspected"):
            decision = _component(request, "detection_pipeline").ingest(
                "FALL_SUSPECTED", analysis["confidence"], payload.source, zone=payload.zone)
        return {"success": True, "analysis": analysis, "decision": decision}

    @app.get("/api/v1/safety/familiar-people", dependencies=[Depends(require_access_token)])
    def list_familiar_people(request: Request):
        return _service_result(_component(request, "person_observations").list_familiar_people())

    @app.post("/api/v1/safety/familiar-people", dependencies=[Depends(require_access_token)])
    def add_familiar_person(payload: FamiliarPersonRequest, request: Request):
        return _service_result(_component(request, "person_observations").add_familiar_person(
            payload.alias,
            payload.consent_confirmed,
        ))

    @app.delete("/api/v1/safety/familiar-people/{person_id}", dependencies=[Depends(require_access_token)])
    def remove_familiar_person(person_id: int, request: Request):
        return _service_result(_component(request, "person_observations").remove_familiar_person(person_id))

    @app.post("/api/v1/safety/person-observations", dependencies=[Depends(require_access_token)])
    def record_simulated_person_observation(payload: SimulatedPersonObservationRequest, request: Request):
        return _service_result(_component(request, "person_observations").record_simulated_observation(
            payload.alias,
            payload.confidence,
            payload.severity,
        ))

    @app.get("/api/v1/safety/night-monitoring/settings", dependencies=[Depends(require_access_token)])
    def get_night_monitoring_settings(request: Request):
        return _service_result(_component(request, "night_monitoring").get_settings())

    @app.put("/api/v1/safety/night-monitoring/settings", dependencies=[Depends(require_access_token)])
    def update_night_monitoring_settings(payload: NightMonitoringSettingsRequest, request: Request):
        return _service_result(_component(request, "night_monitoring").update_settings(**payload.model_dump()))

    @app.post("/api/v1/safety/night-monitoring/simulate-observation", dependencies=[Depends(require_access_token)])
    def record_night_monitoring_observation(payload: NightMonitoringObservationRequest, request: Request):
        return _service_result(_component(request, "night_monitoring").record_simulated_observation(
            payload.observation_type,
            payload.confidence,
            payload.severity,
            payload.observed_at,
        ))

    @app.get("/api/v1/safety/events/{event_id}", dependencies=[Depends(require_access_token)])
    def get_safety_event(event_id: int, request: Request):
        return _service_result(_component(request, "safety_events").get_event(event_id))

    @app.get("/api/v1/safety/events/{event_id}/triage", dependencies=[Depends(require_access_token)])
    def triage_safety_event(event_id: int, request: Request):
        return _service_result(_component(request, "safety_events").triage_event(event_id))

    @app.get("/api/v1/safety/events/{event_id}/audit", dependencies=[Depends(require_access_token)])
    def get_safety_event_audit(event_id: int, request: Request):
        return _service_result(_component(request, "safety_events").get_audit_history(event_id))

    @app.post("/api/v1/safety/events/{event_id}/review", dependencies=[Depends(require_access_token)])
    def review_safety_event(event_id: int, payload: SafetyReviewRequest, request: Request):
        return _service_result(_component(request, "safety_events").review_event(
            event_id,
            **payload.model_dump(),
        ))

    @app.post("/api/v1/safety/events/{event_id}/acknowledge", dependencies=[Depends(require_access_token)])
    def acknowledge_safety_event(event_id: int, payload: SafetyActionRequest, request: Request):
        return _service_result(_component(request, "safety_events").acknowledge_event(
            event_id,
            **payload.model_dump(),
        ))

    @app.post("/api/v1/safety/events/{event_id}/close", dependencies=[Depends(require_access_token)])
    def close_safety_event(event_id: int, payload: SafetyActionRequest, request: Request):
        return _service_result(_component(request, "safety_events").close_event(
            event_id,
            **payload.model_dump(),
        ))

    @app.get("/api/v1/safety/escalations", dependencies=[Depends(require_access_token)])
    def list_safety_escalations(request: Request, limit: int = Query(default=100, ge=1, le=200)):
        return _service_result(_component(request, "safety_escalations").list_escalations(limit))

    @app.post("/api/v1/safety/events/{event_id}/escalations", dependencies=[Depends(require_access_token)])
    def request_safety_escalation(event_id: int, payload: SafetyEscalationRequest, request: Request):
        return _service_result(_component(request, "safety_escalations").request_escalation(
            event_id,
            payload.priority,
            payload.requested_by,
        ))

    @app.post("/api/v1/safety/escalations/{escalation_id}/simulate-attempt", dependencies=[Depends(require_access_token)])
    def record_simulated_escalation_attempt(
        escalation_id: int,
        payload: SimulatedEscalationAttemptRequest,
        request: Request,
    ):
        return _service_result(_component(request, "safety_escalations").record_simulated_attempt(
            escalation_id,
            payload.result,
            payload.actor,
            payload.note,
        ))

    @app.get("/api/v1/safety/escalations/{escalation_id}/contact-attempts", dependencies=[Depends(require_access_token)])
    def list_simulated_contact_attempts(escalation_id: int, request: Request):
        return _service_result(_component(request, "safety_escalations").list_contact_attempts(escalation_id))

    @app.post("/api/v1/safety/escalations/{escalation_id}/contact-attempts", dependencies=[Depends(require_access_token)])
    def record_simulated_contact_attempt(
        escalation_id: int,
        payload: SimulatedContactAttemptRequest,
        request: Request,
    ):
        return _service_result(_component(request, "safety_escalations").record_simulated_contact_attempt(
            escalation_id,
            payload.contact_slot,
            payload.channel,
            payload.result,
            payload.actor,
        ))

    @app.post("/api/v1/safety/escalations/{escalation_id}/acknowledge", dependencies=[Depends(require_access_token)])
    def acknowledge_safety_escalation(escalation_id: int, payload: SafetyActionRequest, request: Request):
        return _service_result(_component(request, "safety_escalations").acknowledge(
            escalation_id,
            payload.actor,
            payload.note,
        ))

    @app.delete("/api/v1/safety/events/{event_id}", dependencies=[Depends(require_access_token)])
    def delete_safety_event(event_id: int, request: Request):
        return _service_result(_component(request, "safety_events").delete_event(event_id))

    @app.get("/api/v1/reports", dependencies=[Depends(require_access_token)])
    def list_monthly_reports(
        request: Request,
        limit: int = Query(default=36, ge=1, le=120),
    ):
        return _service_result(_component(request, "reports").list_reports(limit))

    @app.post("/api/v1/reports/monthly/generate", dependencies=[Depends(require_access_token)])
    def generate_monthly_report(payload: MonthlyReportRequest, request: Request):
        return _service_result(_component(request, "reports").generate_monthly_report(
            year=payload.year,
            month=payload.month,
            include_ai_summary=payload.include_ai_summary,
        ))

    @app.get("/api/v1/reports/{year}/{month}", dependencies=[Depends(require_access_token)])
    def get_monthly_report(
        year: int,
        month: int,
        request: Request,
        output_format: Literal["json", "csv", "pdf"] = Query(default="json", alias="format"),
    ):
        exported = _service_result(_component(request, "reports").export_report(year, month, output_format))
        return Response(
            content=exported["content"],
            media_type=exported["media_type"],
            headers={"Content-Disposition": f'attachment; filename="{exported["filename"]}"'},
        )

    return app


def run_local():
    """Start the application and API on loopback only."""
    import uvicorn

    if len(Config.BACKEND_API_TOKEN) < 32:
        raise RuntimeError("Configure BACKEND_API_TOKEN with at least 32 characters before starting the local API.")

    from main import MistyCareApplication

    runtime = MistyCareApplication()
    if not runtime.initialize():
        runtime.shutdown()
        raise RuntimeError("AIstyCARE runtime initialization failed.")
    try:
        uvicorn.run(create_app(runtime), host="127.0.0.1", port=8000)
    finally:
        runtime.shutdown()


if __name__ == "__main__":
    run_local()
