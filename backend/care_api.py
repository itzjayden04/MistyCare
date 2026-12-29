"""Homecare, live Input & Output and thinking routes (owner request 2026-12-30)."""

from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from homecare.service import CARD_FIELDS, KINDS
from monitoring.activity import CHANNELS, activity

STATIC = Path(__file__).parent / "static"
# Only these files are served; nothing else in the folder can be requested.
ASSETS = {
    "faix-logo.png": "image/png", "utem-logo.svg": "image/svg+xml", "dashboard.css": "text/css",
    "aisty3d.js": "text/javascript", "live.js": "text/javascript", "care.js": "text/javascript",
}
MAX_WAIT = 10


class APIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class CareEntryRequest(APIRequest):
    kind: Literal[tuple(KINDS)]
    value: float | None = None
    value2: float | None = None
    text: str | None = Field(default=None, max_length=300)
    occurred_at: datetime | None = None


class CareNoteRequest(APIRequest):
    kind: Literal["SHOPPING", "TODO", "FROM_FAMILY", "TO_FAMILY"]
    text: str = Field(min_length=1, max_length=500)
    sender: str | None = Field(default=None, max_length=60)


class CareNoteUpdate(APIRequest):
    done: bool


class CareStartRequest(APIRequest):
    what: Literal["EXERCISE", "GAME", "CHECK_IN", "BRIEFING", "MESSAGES"]
    choice: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,20}$")


class CareSettingsRequest(APIRequest):
    settings: dict[str, dict[str, bool | int | str]]


class CareCardRequest(APIRequest):
    name: str = Field(default="", max_length=300)
    conditions: str = Field(default="", max_length=300)
    allergies: str = Field(default="", max_length=300)
    medicines: str = Field(default="", max_length=300)
    contact_name: str = Field(default="", max_length=300)
    contact_phone: str = Field(default="", max_length=300)
    doctor: str = Field(default="", max_length=300)
    notes: str = Field(default="", max_length=300)


class ThinkingRequest(APIRequest):
    enabled: bool


def build_router(component, service_result, require_access_token, require_admin):
    router = APIRouter()
    viewer, admin = [Depends(require_access_token)], [Depends(require_admin)]

    # ------------------------------ files ------------------------------
    @router.get("/dashboard/assets/{name}", include_in_schema=False)
    def dashboard_asset(name: str):
        if name not in ASSETS or not (STATIC / name).is_file():
            raise HTTPException(status_code=404, detail="File was not found.")
        return FileResponse(STATIC / name, media_type=ASSETS[name], headers={"Cache-Control": "no-cache"})

    # ------------------------------ live -------------------------------
    @router.get("/api/v1/live", dependencies=admin)
    def live(request: Request, after: int = Query(default=0, ge=0), wait: int = Query(default=0, ge=0, le=MAX_WAIT)):
        """New inputs and outputs since ``after``; waits up to ``wait`` seconds for the next one.

        Administrator only: it can contain what people said to the robot."""
        if wait:
            activity.wait(after, wait)
        restarted = after > activity.last_id
        return {"success": True, "last_id": activity.last_id, "restarted": restarted,
                "events": activity.since(0 if restarted else after), "state": dict(activity.state),
                "counts": dict(activity.counts), "channels": CHANNELS, "assistant": _assistant_state(request)}

    @router.get("/api/v1/live/thinking", dependencies=admin)
    def thinking(request: Request, limit: int = Query(default=20, ge=1, le=60)):
        client = getattr(request.app.state.runtime, "deepseek_client", None)
        return {"success": True, "traces": activity.traces(limit),
                "ai_thinking": getattr(client, "thinking", None) is not False, "ai_available": client is not None}

    @router.put("/api/v1/live/thinking", dependencies=admin)
    def set_thinking(payload: ThinkingRequest, request: Request):
        client = getattr(request.app.state.runtime, "deepseek_client", None)
        if client is None:
            raise HTTPException(status_code=503, detail="The AI is unavailable.")
        client.thinking = payload.enabled
        return {"success": True, "ai_thinking": payload.enabled}

    @router.delete("/api/v1/live", dependencies=admin)
    def clear_live():
        activity.clear()
        return {"success": True}

    def _assistant_state(request):
        services = getattr(request.app.state.runtime, "services", None) or {}
        assistant = services.get("assistant")
        if assistant is None:
            return None
        return {"state": assistant.state, "awake": bool(assistant.is_awake()), "care": _companion_status(request)}

    # ------------------------------ care -------------------------------
    def _companion(request):
        companion = getattr(component(request, "assistant"), "care", None)
        if companion is None:
            raise HTTPException(status_code=503, detail="Requested service is unavailable.")
        return companion

    def _companion_status(request):
        services = getattr(request.app.state.runtime, "services", None) or {}
        companion = getattr(services.get("assistant"), "care", None)
        return companion.get_status() if companion is not None else None

    @router.get("/api/v1/care", dependencies=viewer)
    def care_overview(request: Request, days: int = Query(default=7, ge=1, le=31)):
        care = component(request, "care")
        return {"success": True, "water": care.water(), "today": care.today(), "days": care.summary(days),
                "readings": care.latest_readings(), "settings": care.settings(), "companion": _companion_status(request),
                "reminders_today": [{"at": when.isoformat(), "title": title} for when, title in care.reminders_today()],
                "kinds": {k: {"label": v[0], "unit": v[1]} for k, v in KINDS.items()}}

    @router.get("/api/v1/care/entries", dependencies=viewer)
    def care_entries(request: Request, kind: Literal[tuple(KINDS)] | None = None,
                     days: int = Query(default=30, ge=1, le=180), limit: int = Query(default=200, ge=1, le=1000)):
        return {"success": True, "entries": component(request, "care").entries(kind, days, limit)}

    @router.post("/api/v1/care/entries", dependencies=admin)
    def add_care_entry(payload: CareEntryRequest, request: Request):
        values = payload.model_dump()
        if values["occurred_at"] is not None and values["occurred_at"].tzinfo is None:
            raise HTTPException(status_code=422, detail="occurred_at must include a time zone.")
        return service_result(component(request, "care").log(**values))

    @router.delete("/api/v1/care/entries/{entry_id}", dependencies=admin)
    def delete_care_entry(entry_id: int, request: Request):
        return service_result(component(request, "care").delete_entry(entry_id))

    @router.get("/api/v1/care/notes", dependencies=viewer)
    def care_notes(request: Request):
        return {"success": True, "notes": component(request, "care").notes(limit=200)}

    @router.post("/api/v1/care/notes", dependencies=admin)
    def add_care_note(payload: CareNoteRequest, request: Request):
        return service_result(component(request, "care").add_note(payload.kind, payload.text, payload.sender))

    @router.patch("/api/v1/care/notes/{note_id}", dependencies=admin)
    def update_care_note(note_id: int, payload: CareNoteUpdate, request: Request):
        return service_result(component(request, "care").finish_note(note_id, payload.done))

    @router.delete("/api/v1/care/notes/{note_id}", dependencies=admin)
    def delete_care_note(note_id: int, request: Request):
        return service_result(component(request, "care").delete_note(note_id))

    @router.put("/api/v1/care/settings", dependencies=admin)
    def update_care_settings(payload: CareSettingsRequest, request: Request):
        return service_result(component(request, "care").update_settings(payload.settings))

    @router.get("/api/v1/care/card", dependencies=admin)
    def get_card(request: Request):
        return {"success": True, "card": component(request, "care").card()}

    @router.put("/api/v1/care/card", dependencies=admin)
    def save_card(payload: CareCardRequest, request: Request):
        return component(request, "care").update_card({f: getattr(payload, f) for f in CARD_FIELDS})

    @router.post("/api/v1/care/start", dependencies=admin)
    def start_care(payload: CareStartRequest, request: Request):
        """Start an exercise, game, check-in, briefing or message reading on the robot now."""
        companion, assistant = _companion(request), component(request, "assistant")
        if not assistant.get_status()["running"]:
            raise HTTPException(status_code=409, detail="Start the assistant first (System, Modules).")
        found = companion.start_task(payload.what, payload.choice)
        if found is None:
            raise HTTPException(status_code=422, detail="choice must be one of the listed exercises, games or times.")
        added = assistant.timeline.add(found["title"], kind=found["kind"], duration_minutes=2, payload=found["payload"])
        return service_result({"success": bool(added.get("success")), "error": added.get("error"),
                               "task": added.get("task"), "decision": added.get("decision")})

    return router
