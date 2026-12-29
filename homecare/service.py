"""Homecare records, lists, messages, settings and summaries (stored in the local database).

Everything here is what the person or their family typed or said. Nothing is
measured or verified by the robot, and nothing is interpreted medically.
"""

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from database.schema import CareEntry, CareNote, CareSetting
from database.session_manager import transactional_session

# kind: (label, unit, lowest, highest accepted value, needs a second value)
KINDS = {
    "WATER": ("Water", "glasses", 0.25, 20, False),
    "MEAL": ("Meal", "", None, None, False),
    "MOOD": ("Mood", "of 5", 1, 5, False),
    "SLEEP": ("Sleep", "hours", 0, 24, False),
    "PAIN": ("Pain", "of 10", 0, 10, False),
    "BLOOD_PRESSURE": ("Blood pressure", "mmHg", 50, 260, True),
    "HEART_RATE": ("Heart rate", "beats a minute", 25, 250, False),
    "TEMPERATURE": ("Temperature", "°C", 30, 45, False),
    "GLUCOSE": ("Blood sugar", "mmol/L", 1, 40, False),
    "OXYGEN": ("Blood oxygen", "%", 50, 100, False),
    "WEIGHT": ("Weight", "kg", 10, 400, False),
    "EXERCISE": ("Exercise", "minutes", 0, 600, False),
    "GAME": ("Brain game", "% right", 0, 100, False),
}
READINGS = ("BLOOD_PRESSURE", "HEART_RATE", "TEMPERATURE", "GLUCOSE", "OXYGEN", "WEIGHT")
MOODS = {5: "great", 4: "good", 3: "okay", 2: "not so good", 1: "bad"}
NOTE_KINDS = ("SHOPPING", "TODO", "FROM_FAMILY", "TO_FAMILY")

DEFAULTS = {
    "water": {"goal": 8, "remind": False, "every_minutes": 120, "start": "08:00", "end": "21:00"},
    "move": {"remind": False, "every_minutes": 180, "start": "09:00", "end": "19:00"},
    "checkin": {"remind": False, "at": "10:00"},
    "morning": {"remind": False, "at": "08:00"},
    "evening": {"remind": False, "at": "20:30"},
}
LIMITS = {"goal": (1, 20), "every_minutes": (30, 480)}
CARD_FIELDS = ("name", "conditions", "allergies", "medicines", "contact_name", "contact_phone", "doctor", "notes")


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class CareService:

    def __init__(self, clock=None, reminders=None):
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.reminders = reminders

    def now_local(self):
        return self._clock().astimezone()

    # ------------------------------------------------------------------
    # Records
    # ------------------------------------------------------------------

    def log(self, kind, value=None, value2=None, text=None, source="DASHBOARD", occurred_at=None):
        kind = str(kind or "").strip().upper()
        if kind not in KINDS:
            return {"success": False, "error": f"kind must be one of {sorted(KINDS)}."}
        label, unit, low, high, second = KINDS[kind]
        for name, number in (("value", value), ("value2", value2)):
            if number is not None and (isinstance(number, bool) or not isinstance(number, (int, float))):
                return {"success": False, "error": f"{name} must be a number."}
        if low is None:
            if not str(text or "").strip():
                return {"success": False, "error": f"{label} must have a short description."}
        elif value is None or not low <= value <= high:
            return {"success": False, "error": f"{label} must be from {low} to {high} {unit}."}
        if second and (value2 is None or not 30 <= value2 <= 200 or value2 >= value):
            return {"success": False, "error": "Blood pressure must have two numbers, the higher one first."}
        when = _utc(occurred_at if occurred_at is not None else self._clock())
        if when > self._clock() + timedelta(minutes=5):
            return {"success": False, "error": "The time cannot be in the future."}
        with transactional_session() as session:
            row = CareEntry(kind=kind, value=value, value2=value2 if second else None,
                            text=" ".join(str(text).split())[:300] if text else None,
                            source=str(source)[:20], occurred_at=when)
            session.add(row)
            session.flush()
            return {"success": True, "entry": self._entry(row)}

    @staticmethod
    def _entry(row):
        label, unit, *_ = KINDS.get(row.kind, (row.kind, ""))
        number = "" if row.value is None else f"{row.value:g}" + (f"/{row.value2:g}" if row.value2 is not None else "")
        if row.kind == "MOOD" and row.value is not None:
            shown = MOODS.get(int(row.value), number)
        else:
            shown = " ".join(x for x in (number, unit if number else "") if x)
        return {"id": row.id, "kind": row.kind, "label": label, "value": row.value, "value2": row.value2,
                "unit": unit, "shown": shown or row.text or "", "text": row.text, "source": row.source,
                "occurred_at": _utc(row.occurred_at).isoformat()}

    def entries(self, kind=None, days=7, limit=200):
        since = _utc(self._clock()) - timedelta(days=days)
        with transactional_session() as session:
            query = session.query(CareEntry).filter(CareEntry.occurred_at >= since)
            if kind:
                query = query.filter(CareEntry.kind == str(kind).upper())
            return [self._entry(r) for r in query.order_by(CareEntry.occurred_at.desc(), CareEntry.id.desc()).limit(limit)]

    def delete_entry(self, entry_id):
        return self._delete(CareEntry, entry_id)

    @staticmethod
    def _delete(model, record_id):
        with transactional_session() as session:
            row = session.get(model, record_id)
            if row is None:
                return {"success": False, "error": "Record was not found."}
            session.delete(row)
        return {"success": True}

    def _today_start(self):
        return self.now_local().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    def today(self):
        """Today's records, oldest first (local day)."""
        start = self._today_start()
        return [e for e in reversed(self.entries(days=2, limit=500))
                if datetime.fromisoformat(e["occurred_at"]) >= start]

    def water(self):
        logged = [e for e in self.today() if e["kind"] == "WATER"]
        goal = self.settings()["water"]["goal"]
        glasses = round(sum(e["value"] for e in logged), 2)
        return {"glasses": glasses, "goal": goal, "percent": min(100, round(glasses / goal * 100)),
                "last_at": logged[-1]["occurred_at"] if logged else None}

    def summary(self, days=7):
        """Per-day totals for the charts, oldest first."""
        today = self.now_local().date()
        by_day = defaultdict(lambda: defaultdict(list))
        for e in self.entries(days=days + 1, limit=5000):
            by_day[datetime.fromisoformat(e["occurred_at"]).astimezone().date()][e["kind"]].append(e["value"])
        mean = lambda v: round(sum(v) / len(v), 1) if v else None  # noqa: E731
        result = []
        for back in range(days - 1, -1, -1):
            day = today - timedelta(days=back)
            kinds = by_day.get(day, {})
            result.append({"date": day.isoformat(), "water": round(sum(kinds.get("WATER", [])), 2),
                           "mood": mean(kinds.get("MOOD", [])), "sleep": mean(kinds.get("SLEEP", [])),
                           "pain": mean(kinds.get("PAIN", [])), "exercise": round(sum(kinds.get("EXERCISE", [])), 1),
                           "games": len(kinds.get("GAME", [])), "meals": len(kinds.get("MEAL", []))})
        return result

    def latest_readings(self):
        latest = {}
        for e in self.entries(days=180, limit=2000):
            if e["kind"] in READINGS:
                latest.setdefault(e["kind"], e)
        return [latest[k] for k in READINGS if k in latest]

    # ------------------------------------------------------------------
    # Lists and family messages
    # ------------------------------------------------------------------

    def add_note(self, kind, text, sender=None):
        kind, text = str(kind or "").upper(), " ".join(str(text or "").split())
        if kind not in NOTE_KINDS:
            return {"success": False, "error": f"kind must be one of {list(NOTE_KINDS)}."}
        if not 1 <= len(text) <= 500:
            return {"success": False, "error": "text must be 1-500 characters."}
        with transactional_session() as session:
            row = CareNote(kind=kind, text=text, status="OPEN", sender=str(sender).strip()[:60] if sender else None)
            session.add(row)
            session.flush()
            return {"success": True, "note": self._note(row)}

    @staticmethod
    def _note(row):
        return {"id": row.id, "kind": row.kind, "text": row.text, "status": row.status, "sender": row.sender,
                "created_at": _utc(row.created_at).isoformat() if row.created_at else None}

    def notes(self, kind=None, open_only=False, limit=100):
        with transactional_session() as session:
            query = session.query(CareNote)
            if kind:
                query = query.filter(CareNote.kind == kind)
            if open_only:
                query = query.filter(CareNote.status == "OPEN")
            return [self._note(r) for r in query.order_by(CareNote.id.desc()).limit(limit)]

    def finish_note(self, note_id, done=True):
        with transactional_session() as session:
            row = session.get(CareNote, note_id)
            if row is None:
                return {"success": False, "error": "Note was not found."}
            row.status = "DONE" if done else "OPEN"
            session.flush()
            return {"success": True, "note": self._note(row)}

    def delete_note(self, note_id):
        return self._delete(CareNote, note_id)

    # ------------------------------------------------------------------
    # Settings and the emergency card
    # ------------------------------------------------------------------

    @staticmethod
    def _load(name):
        with transactional_session() as session:
            row = session.query(CareSetting).filter_by(name=name).one_or_none()
            return json.loads(row.value_json) if row else {}

    @staticmethod
    def _save(name, value):
        with transactional_session() as session:
            row = session.query(CareSetting).filter_by(name=name).one_or_none()
            if row is None:
                session.add(CareSetting(name=name, value_json=json.dumps(value)))
            else:
                row.value_json = json.dumps(value)

    def settings(self):
        saved = self._load("routine")
        return {name: {**default, **{k: v for k, v in (saved.get(name) or {}).items() if k in default}}
                for name, default in DEFAULTS.items()}

    def update_settings(self, changes):
        current = self.settings()
        for name, values in (changes or {}).items():
            if name not in current or not isinstance(values, dict):
                return {"success": False, "error": f"Settings must be one of {sorted(current)}."}
            for key, value in values.items():
                if key not in current[name]:
                    return {"success": False, "error": f"Unsupported setting: {name}.{key}."}
                if key == "remind":
                    valid = isinstance(value, bool)
                elif key in LIMITS:
                    valid = isinstance(value, int) and not isinstance(value, bool) and LIMITS[key][0] <= value <= LIMITS[key][1]
                else:
                    try:
                        valid = datetime.strptime(value, "%H:%M").strftime("%H:%M") == value
                    except (TypeError, ValueError):
                        valid = False
                if not valid:
                    return {"success": False, "error": f"{name}.{key} must be valid."}
                current[name][key] = value
            if "start" in current[name] and current[name]["start"] >= current[name]["end"]:
                return {"success": False, "error": f"{name}: the start time must be before the end time."}
        self._save("routine", current)
        return {"success": True, "settings": current}

    def fired(self):
        return self._load("fired")

    def mark_fired(self, name, value):
        self._save("fired", {**self.fired(), name: value})

    def card(self):
        saved = self._load("card")
        return {field: saved.get(field, "") for field in CARD_FIELDS}

    def update_card(self, values):
        card = {f: " ".join(str(values.get(f) or "").split())[:300] for f in CARD_FIELDS}
        self._save("card", card)
        return {"success": True, "card": card}

    # ------------------------------------------------------------------
    # Things to say
    # ------------------------------------------------------------------

    @staticmethod
    def say_time(when):
        return when.strftime("%I:%M %p").lstrip("0")

    def reminders_today(self):
        """Active reminders still to come today, as (local time, title)."""
        if self.reminders is None:
            return []
        now, found = self.now_local(), []
        try:
            for r in self.reminders.list_reminders(limit=100, status="ACTIVE").get("reminders", []):
                when = r.get("scheduled_at")
                when = datetime.fromisoformat(when) if isinstance(when, str) else when
                if when is not None:
                    when = _utc(when).astimezone()
                    if when.date() == now.date() and when >= now:
                        found.append((when, r["title"]))
        except Exception:
            return []
        return sorted(found)

    def briefing(self, part):
        now = self.now_local()
        water, reminders = self.water(), self.reminders_today()
        messages = len(self.notes("FROM_FAMILY", open_only=True))
        if part == "evening":
            entries = self.today()
            lines = [f"Good evening. Here is your day. You had {water['glasses']:g} of {water['goal']} glasses of water."]
            minutes = sum(e["value"] or 0 for e in entries if e["kind"] == "EXERCISE")
            if minutes:
                lines.append(f"You exercised for {minutes:g} minutes. Well done.")
            meals = sum(1 for e in entries if e["kind"] == "MEAL")
            if meals:
                lines.append(f"You logged {meals} meal{'s' if meals != 1 else ''}.")
        else:
            lines = [f"Good {'morning' if now.hour < 12 else 'afternoon' if now.hour < 18 else 'evening'}. "
                     f"It is {now.strftime('%A')}, {now.day} {now.strftime('%B')}, {self.say_time(now)}."]
        if reminders:
            listed = ". ".join(f"At {self.say_time(when)}, {title}" for when, title in reminders[:4])
            lines.append(f"{'Still' if part == 'evening' else 'Today you have'} {len(reminders)} "
                         f"reminder{'s' if len(reminders) != 1 else ''}{' to come' if part == 'evening' else ''}. {listed}.")
        else:
            lines.append("There are no more reminders today.")
        if messages:
            lines.append(f"You have {messages} new message{'s' if messages != 1 else ''} from your family. "
                         "Say, read my messages, to hear them.")
        lines.append("Sleep well." if part == "evening" else f"Your water goal is {water['goal']} glasses.")
        return " ".join(lines)
