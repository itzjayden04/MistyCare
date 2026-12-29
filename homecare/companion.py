"""Aisty's homecare conversations: understanding, asking, exercising, playing and reminding.

Fixed phrases are handled here without the AI, so they are quick, work offline
and never invent a number. Anything else falls through to the normal assistant.
Aisty records what people say; it does not measure, diagnose or call anyone.
"""

import random
import re
import threading
import time
from datetime import datetime, timedelta

from homecare.numbers import digits_in, numbers_in
from homecare.service import KINDS, MOODS
from monitoring.activity import OUT, THINK, activity
from monitoring.error_handler import handle_error

ANSWER_TIME_S = 90.0      # an unanswered question is dropped after this
TICK_EVERY_S = 20.0
DAILY_LATE_MINUTES = 60   # a daily routine is skipped when it is more than an hour late

# (what to say, arms (left, right), head (pitch, roll, yaw), seconds to hold)
ROUTINES = {
    "STRETCH": ("Gentle stretch", [
        ("Sit up tall and relax your shoulders.", (90, 90), (0, 0, 0), 4),
        ("Slowly raise both arms, as high as is comfortable.", (-25, -25), (-15, 0, 0), 5),
        ("And lower them again.", (90, 90), (0, 0, 0), 4),
        ("Turn your head gently to the left.", (90, 90), (0, 0, 45), 5),
        ("And to the right.", (90, 90), (0, 0, -45), 5),
        ("Back to the middle. Tilt your head to one side.", (90, 90), (0, 20, 0), 5),
        ("And to the other side.", (90, 90), (0, -20, 0), 5),
        ("Now open and close your hands five times.", (45, 45), (0, 0, 0), 8),
    ]),
    "BREATHING": ("Calm breathing", [
        ("Get comfortable. We will breathe together three times.", (90, 90), (0, 0, 0), 3),
        ("Breathe in slowly.", (20, 20), (-15, 0, 0), 4), ("Hold.", (20, 20), (-15, 0, 0), 2),
        ("And breathe out.", (90, 90), (10, 0, 0), 5),
        ("Breathe in.", (20, 20), (-15, 0, 0), 4), ("Hold.", (20, 20), (-15, 0, 0), 2),
        ("Breathe out.", (90, 90), (10, 0, 0), 5),
        ("One more. Breathe in.", (20, 20), (-15, 0, 0), 4), ("Hold.", (20, 20), (-15, 0, 0), 2),
        ("And slowly out.", (90, 90), (10, 0, 0), 6),
    ]),
    "ARMS": ("Seated arm exercise", [
        ("Stay seated and follow my arms.", (90, 90), (0, 0, 0), 3),
        ("Left arm up.", (-20, 90), (0, 0, 15), 3), ("And down.", (90, 90), (0, 0, 0), 2),
        ("Right arm up.", (90, -20), (0, 0, -15), 3), ("And down.", (90, 90), (0, 0, 0), 2),
        ("Left again.", (-20, 90), (0, 0, 15), 3), ("Down.", (90, 90), (0, 0, 0), 2),
        ("Right again.", (90, -20), (0, 0, -15), 3), ("Down.", (90, 90), (0, 0, 0), 2),
        ("Both arms out in front, and hold.", (0, 0), (0, 0, 0), 6),
        ("And relax.", (90, 90), (0, 0, 0), 3),
    ]),
}
GAMES = {"MATHS": "Number game", "MEMORY": "Memory game", "WORDS": "Opposites game"}
OPPOSITES = [("hot", "cold"), ("big", "small little tiny"), ("day", "night"), ("up", "down"), ("happy", "sad unhappy"),
             ("open", "closed close shut"), ("fast", "slow"), ("early", "late"), ("full", "empty"), ("old", "new young"),
             ("light", "dark heavy"), ("wet", "dry"), ("left", "right"), ("loud", "quiet soft"), ("first", "last")]
ROUNDS = 5

_MOOD_WORDS = (
    (1, r"\b(terrible|awful|very bad|really bad|horrible|worst)\b"),
    (2, r"\b(not (so |very |too |that )?(good|well|great)|bad|sad|down|lonely|unhappy|tired|poorly|unwell|worried)\b"),
    (3, r"\b(okay|ok|fine|alright|all right|so so|not bad|normal|average)\b"),
    (5, r"\b(great|very good|really good|excellent|wonderful|fantastic|amazing|very well|very happy)\b"),
    (4, r"\b(good|well|happy|better|nice)\b"),
)
_NO = re.compile(r"\b(no|none|nothing|not at all|nope|skip|pass|don't know|do not know|not sure)\b")
_NEGATED = re.compile(r"\b(not|never|no|haven't|didn't|don't|forgot|should|want to|need to|can i|could i|if)\b")


def _clean(text):
    return " ".join(re.sub(r"[^a-z0-9.%' ]+", " ", str(text or "").lower()).split())


def mood_from(text):
    text = _clean(text)
    numbers = numbers_in(text)
    if numbers and 1 <= numbers[0] <= 5:
        return int(numbers[0])
    if re.search(r"\bnot bad\b", text):
        return 3
    return next((score for score, pattern in _MOOD_WORDS if re.search(pattern, text)), None)


class CareCompanion:

    CHECK_IN = (
        ("MOOD", "How are you feeling today: great, good, okay, not so good, or bad?"),
        ("SLEEP", "How many hours did you sleep last night?"),
        ("PAIN", "Do you have any pain? Zero means none and ten is the worst. Which number is it?"),
        ("WATER", "How many glasses of water have you had so far today?"),
    )

    def __init__(self, service, robot=None, say=None, add_task=None, notify=None, quiet=None,
                 monotonic=time.monotonic, sleep=None, rng=None):
        self.service = service
        self.robot = robot
        self._say = say or (lambda text: None)
        self._add_task = add_task
        self._notify = notify or (lambda title, level="INFO": None)
        self._quiet = quiet or (lambda: False)
        self._mono = monotonic
        self._sleep_override = sleep
        self._random = rng or random.Random()
        self._lock = threading.RLock()
        self._session = None
        self._stop_job = threading.Event()
        self._last_tick = -1e9
        self._told_messages = None
        self.exercising = None
        self.on_cheer = None  # called when there is something to celebrate

    def _cheer(self):
        try:
            if self.on_cheer is not None:
                self.on_cheer()
        except Exception as exc:
            handle_error("Homecare.Cheer", exc)

    # ------------------------------------------------------------------
    # Understanding
    # ------------------------------------------------------------------

    def expecting(self):
        with self._lock:
            if self._session and self._mono() - self._session["asked_at"] > ANSWER_TIME_S:
                self._session = None
            return self._session is not None

    def parse(self, request):
        """A homecare request -> {"say": reply} (done at once), {"task": ...} or None (not homecare)."""
        text = _clean(request)
        for handler in (self._parse_time, self._parse_lists, self._parse_family, self._parse_card,
                        self._parse_programmes, self._parse_records):
            found = handler(text)
            if found is not None:
                return found
        return None

    @staticmethod
    def _task(what, title, kind, **payload):
        return {"task": {"title": title, "kind": kind, "payload": {"type": "CARE", "what": what, **payload}}}

    def _parse_time(self, text):
        now = self.service.now_local()
        if re.search(r"\bwhat('s| is)? (the )?time\b|\bwhat time is it\b|\btell me the time\b", text):
            return {"say": f"It is {self.service.say_time(now)}."}
        if re.search(r"\bwhat (day|date) is (it|today)\b|\bwhat('s| is) (the |today's )(date|day)\b", text):
            return {"say": f"Today is {now.strftime('%A')}, {now.day} {now.strftime('%B %Y')}."}
        return None

    def _parse_lists(self, text):
        which = re.search(r"\b(shopping|grocery|groceries|to do|todo|task) list\b", text)
        if not which:
            return None
        kind = "TODO" if which.group(1) in ("to do", "todo", "task") else "SHOPPING"
        name = "to-do list" if kind == "TODO" else "shopping list"
        added = re.search(r"\b(?:add|put|write)\s+(.+?)\s+(?:to|on|in|onto)\s+(?:my |the |our )?"
                          r"(?:shopping|grocery|groceries|to do|todo|task) list", text)
        if added:
            items = [i.strip() for i in re.split(r"\s+and\s+", added.group(1)) if i.strip()] \
                if kind == "SHOPPING" else [added.group(1)]
            for item in items:
                self.service.add_note(kind, item)
            return {"say": f"I added {' and '.join(items)} to your {name}."}
        open_items = self.service.notes(kind, open_only=True)
        removed = re.search(r"\b(?:remove|delete|take|cross|tick)\s+(?:off\s+)?(.+?)\s+(?:from|off|on)\s+", text)
        if removed:
            wanted = removed.group(1).strip()
            match = next((n for n in open_items if wanted in n["text"].lower() or n["text"].lower() in wanted), None)
            if match is None:
                return {"say": f"I can't find {wanted} on your {name}."}
            self.service.finish_note(match["id"])
            return {"say": f"I ticked {match['text']} off your {name}."}
        if re.search(r"\b(clear|empty)\b", text):
            for note in open_items:
                self.service.finish_note(note["id"])
            return {"say": f"Your {name} is clear now."}
        if not open_items:
            return {"say": f"Your {name} is empty."}
        return {"say": f"On your {name}: {', '.join(n['text'] for n in reversed(open_items[:15]))}."}

    def _parse_family(self, text):
        if re.search(r"\b(read|play|hear|check|any|have)\b.*\bmessages?\b", text) \
                and not re.search(r"\b(send|leave|tell)\b", text):
            return self._task("MESSAGES", "Read family messages", "FAMILY_MESSAGE")
        sent = re.search(r"\b(?:tell|send(?: a message)? to|leave (?:a )?message for|message)\s+(?:my |the )?"
                         r"(family|daughter|son|wife|husband|children|kids|sister|brother|caregiver|carer|nurse)"
                         r"\s+(?:that\s+|saying\s+|to\s+)?(.+)", text)
        if sent:
            self.service.add_note("TO_FAMILY", sent.group(2), sender="Aisty's person")
            self._notify(f"Message for your {sent.group(1)} is waiting under Family", "INFO")
            return {"say": f"Okay. I left a message for your {sent.group(1)} on the dashboard: {sent.group(2)}."}
        return None

    @staticmethod
    def asks_for_card(request):
        return re.search(r"\b(read|show|tell me|what('s| is)|who('s| is))\b.*\bemergency (card|contact|information|details)\b"
                         r"|\bwhat are my allergies\b", _clean(request)) is not None

    def _parse_card(self, text):
        if not self.asks_for_card(text):
            return None
        return {"say": self.card_text()}

    def card_text(self):
        card = self.service.card()
        parts = [f"{label}: {card[key]}" for key, label in (
            ("name", "Name"), ("contact_name", "Emergency contact"), ("contact_phone", "Phone"),
            ("doctor", "Doctor"), ("conditions", "Conditions"), ("allergies", "Allergies"),
            ("medicines", "Medicines")) if card[key]]
        return (". ".join(parts) + "." if parts else "The emergency card is empty. Your family can fill it in on the "
                "dashboard.") + " In an emergency, call 999."

    def _parse_programmes(self, text):
        if re.search(r"\b(breathing|breathe with me|breath with me|calm me down|help me relax|relaxation)\b", text):
            return self._exercise("BREATHING")
        if re.search(r"\barm (exercise|exercises|workout)\b", text):
            return self._exercise("ARMS")
        if re.search(r"\bstretch(es|ing)?\b", text):
            return self._exercise("STRETCH")
        if re.search(r"\b(let's|lets|start|do some|do an?|begin|want to|time to)\b.*\b(exercise|exercises|workout)\b"
                     r"|^(exercise|exercises|workout)$|\bexercise with me\b", text):
            return self._exercise("ARMS")
        if re.search(r"\b(maths?|number|sums?) (game|quiz)\b", text):
            return self._game("MATHS")
        if re.search(r"\bmemory (game|quiz|test)\b", text):
            return self._game("MEMORY")
        if re.search(r"\b(opposites?|word) (game|quiz)\b", text):
            return self._game("WORDS")
        if re.search(r"\bbrain (game|games|training)\b", text):
            return self._game(self._random.choice(sorted(GAMES)))
        if re.search(r"\b(daily |health )?check ?in\b|\bcheck up on me\b|\bask me how i am\b", text):
            return self._task("CHECK_IN", "Daily check-in", "WELLBEING_CHECK")
        if re.fullmatch(r"(aisty )?good morning( aisty)?", text) \
                or re.search(r"\b(my|daily|morning) briefing\b|\bwhat('s| is) my day\b|\bplan for today\b", text):
            return self._task("BRIEFING", "Morning briefing", "BRIEFING", part="morning")
        if re.search(r"\bhow was my day\b|\bevening (briefing|summary)\b|\bsummary of my day\b", text):
            return self._task("BRIEFING", "Evening summary", "BRIEFING", part="evening")
        return None

    def _exercise(self, routine):
        return self._task("EXERCISE", ROUTINES[routine][0], "EXERCISE", routine=routine)

    def _game(self, game):
        return self._task("GAME", GAMES[game], "GAME", game=game)

    def _parse_records(self, text):
        if re.search(r"\bhow much (water|have i (drunk|drank|had to drink))|\bhow many glasses\b", text):
            water = self.service.water()
            left = water["goal"] - water["glasses"]
            return {"say": f"You have had {water['glasses']:g} of {water['goal']} glasses of water today."
                           + (f" {left:g} to go." if left > 0 else " You reached your goal. Well done!")}
        if _NEGATED.search(text):
            return None
        numbers = numbers_in(text)
        if re.search(r"\b(log|record|note|i|i've|i just|just)\b.*\b(drank|drunk|drink|had|log|record)\b.*\bwater\b"
                     r"|\b(log|record)\b.*\bwater\b", text) and "?" not in text:
            glasses = numbers[0] if numbers and re.search(r"\b(glass|glasses|cup|cups)\b", text) else 1
            return self._save("WATER", glasses, reply=self._water_reply)
        if re.search(r"\bi( have|'ve)? slept\b", text) and numbers:
            return self._save("SLEEP", numbers[0])
        if re.search(r"\bblood pressure\b", text) and len(numbers) >= 2:
            return self._save("BLOOD_PRESSURE", numbers[0], numbers[1])
        for kind, pattern in (("TEMPERATURE", r"\bmy (body )?temperature\b"), ("HEART_RATE", r"\bmy (heart rate|pulse|heartbeat)\b"),
                              ("GLUCOSE", r"\bmy (blood )?(sugar|glucose)\b"), ("OXYGEN", r"\bmy (blood )?oxygen\b"),
                              ("WEIGHT", r"\bmy weight\b|\bi weigh\b"), ("PAIN", r"\b(my )?pain (is|level|score)\b")):
            if re.search(pattern, text) and numbers:
                return self._save(kind, numbers[0])
        meal = re.search(r"\bi( have|'ve| just)*\s+(ate|eaten|had|finished)\b(.*)\b(breakfast|lunch|dinner|supper|snack|meal)\b", text)
        if meal:
            food = re.sub(r"\b(my|a|an|some|for|the)\b", " ", meal.group(3)).strip()
            return self._save("MEAL", text=" ".join(f"{meal.group(4)} {('- ' + food) if food else ''}".split()))
        return None

    def _water_reply(self):
        water = self.service.water()
        if water["glasses"] >= water["goal"]:
            self._cheer()
        return (f"Good, that makes {water['glasses']:g} of {water['goal']} glasses today."
                + (" You reached your goal!" if water["glasses"] >= water["goal"] else ""))

    def _save(self, kind, value=None, value2=None, text=None, reply=None):
        result = self.service.log(kind, value, value2, text, source="VOICE")
        if not result["success"]:
            return {"say": f"I heard {KINDS[kind][0].lower()}, but the number doesn't look right. "
                           "Could you say it again?"}
        entry = result["entry"]
        activity.record(THINK, "care", f"Saved {entry['label'].lower()}", entry["shown"])
        if kind == "PAIN" and value >= 7:
            self._notify(f"Reported pain {value:g} of 10", "WARNING")
            return {"say": f"I noted a pain level of {value:g}. That sounds hard. If it is sudden or severe, "
                           "please call your doctor, or 999."}
        return {"say": reply() if reply else f"I noted {entry['label'].lower()}: {entry['shown']}."}

    # ------------------------------------------------------------------
    # Questions and answers
    # ------------------------------------------------------------------

    def _ask(self, session, question):
        session["asked_at"] = self._mono()
        session["question"] = question
        with self._lock:
            self._session = session
        return question

    def answer(self, request, intent=None):
        """Use ``request`` as the answer to an open question; None when it isn't one."""
        if not self.expecting():
            return None
        with self._lock:
            session = self._session
        text = _clean(request)
        kind = (intent or {}).get("kind")
        if session["type"] == "GAME" and session["game"] == "WORDS" and len(text.split()) <= 4 \
                and set(text.split()) & set(session["expected"]):
            return self._answer_game(session, text)  # "quiet" answers "loud"; it isn't the stop command here
        clear_command = (intent or {}).get("action") == "CONTROL" or kind not in (None, "CONVERSATION", "WELLBEING_CHECK")
        if session["type"] == "CHECK_IN":
            if clear_command or (kind == "WELLBEING_CHECK" and mood_from(text) is None):
                self._end()
                return None
            return self._answer_check_in(session, text)
        if clear_command:
            self._end()
            return None
        return self._answer_game(session, text)

    def _end(self):
        with self._lock:
            self._session = None

    def _answer_check_in(self, session, text):
        kind = self.CHECK_IN[session["step"]][0]
        numbers, skipped = numbers_in(text), False
        if kind == "MOOD":
            value = mood_from(text)
        elif numbers:
            value = numbers[0]
        elif _NO.search(text) and kind in ("PAIN", "WATER") and not re.search(r"\b(skip|pass|know|sure)\b", text):
            value = 0
        else:
            value = None
        if value is None:
            skipped = bool(_NO.search(text))
            if not skipped and session["retries"] < 1:
                session["retries"] += 1
                return self._ask(session, f"Sorry, I didn't get that. {session['question']}")
        said = "Okay."
        if value is not None:
            if kind == "WATER":  # they give today's total; keep only what isn't logged yet
                more = value - self.service.water()["glasses"]
                saved = self.service.log("WATER", more, source="CHECK_IN") if more >= 0.25 else {"success": True}
            else:
                saved = self.service.log(kind, value, source="CHECK_IN")
            if saved["success"]:
                session["answers"][kind] = value
                if kind == "MOOD":
                    said = "I'm glad to hear that." if value >= 4 else "Thank you for telling me." if value == 3 \
                        else "I'm sorry to hear that. I'm here if you want to talk."
                elif kind == "PAIN" and value >= 7:
                    said = "That sounds hard. If it is sudden or severe, please call your doctor, or 999."
                else:
                    said = "Noted."
            else:
                said = "That number doesn't look right, so I left it out."
        session["step"] += 1
        session["retries"] = 0
        if session["step"] < len(self.CHECK_IN):
            return f"{said} " + self._ask(session, self.CHECK_IN[session["step"]][1])
        self._end()
        answers = session["answers"]
        low = answers.get("MOOD", 5) <= 2 or answers.get("PAIN", 0) >= 7
        self._notify("Daily check-in finished" + (f": feeling {MOODS[answers['MOOD']]}" if "MOOD" in answers else "")
                     + (f", pain {answers['PAIN']:g} of 10" if answers.get("PAIN") else ""), "WARNING" if low else "SUCCESS")
        return f"{said} Thank you, that's everything for today's check-in."

    def _new_round(self, session):
        game = session["game"]
        if game == "MATHS":
            a, b = self._random.randint(2, 12), self._random.randint(1, 9)
            plus = self._random.random() < 0.6 or a <= b
            session["expected"] = a + b if plus else a - b
            return f"What is {a} {'plus' if plus else 'minus'} {b}?"
        if game == "MEMORY":
            digits = [self._random.randint(1, 9) for _ in range(3 + session["round"] // 2)]
            session["expected"] = digits
            return f"Listen: {', '.join(map(str, digits))}. Can you say them back?"
        word, opposites = session["words"][session["round"]]
        session["expected"] = opposites.split()
        return f"What is the opposite of {word}?"

    def _answer_game(self, session, text):
        expected = session["expected"]
        if session["game"] == "MATHS":
            numbers = numbers_in(text)
            right, shown = bool(numbers) and numbers[-1] == expected, str(expected)
        elif session["game"] == "MEMORY":
            right, shown = digits_in(text) == expected, ", ".join(map(str, expected))
        else:
            right, shown = any(w in text.split() for w in expected), expected[0]
        session["score"] += right
        session["round"] += 1
        said = self._random.choice(("Correct!", "Well done!", "That's right!")) if right else f"Good try. It was {shown}."
        if session["round"] < ROUNDS:
            return f"{said} " + self._ask(session, self._new_round(session))
        self._end()
        score = session["score"]
        self.service.log("GAME", score * 100 / ROUNDS, text=GAMES[session["game"]], source="GAME")
        if score >= 4:
            self._cheer()
        return f"{said} You got {score} out of {ROUNDS}. " + ("Fantastic!" if score >= 4 else "Thanks for playing with me!")

    # ------------------------------------------------------------------
    # Running tasks
    # ------------------------------------------------------------------

    def run(self, payload):
        """Start a homecare task: (what to say, face/gesture, function to run afterwards or None)."""
        what = payload.get("what")
        if what == "EXERCISE":
            title, steps = ROUTINES[payload["routine"]]
            stop = self._stop_job = threading.Event()
            return (f"Let's do some {title.lower()}. Stop if anything hurts.", "SPEAKING",
                    lambda: self._exercise_job(title, steps, stop))
        if what == "GAME":
            game = payload["game"]
            session = {"type": "GAME", "game": game, "round": 0, "score": 0}
            if game == "WORDS":
                session["words"] = self._random.sample(OPPOSITES, ROUNDS)
            return f"Let's play the {GAMES[game].lower()}. " + self._ask(session, self._new_round(session)), "JOKE", None
        if what == "CHECK_IN":
            session = {"type": "CHECK_IN", "step": 0, "retries": 0, "answers": {}}
            return "Time for your daily check-in. " + self._ask(session, self.CHECK_IN[0][1]), "GREET_FRIEND", None
        if what == "BRIEFING":
            return self.service.briefing(payload.get("part", "morning")), "SPEAKING", None
        if what == "MESSAGES":
            waiting = list(reversed(self.service.notes("FROM_FAMILY", open_only=True)))[:5]
            if not waiting:
                return "You have no new messages.", "SPEAKING", None
            for note in waiting:
                self.service.finish_note(note["id"])
            return " ".join(f"Message from {n['sender'] or 'your family'}: {n['text']}." for n in waiting), "GREET_FRIEND", None
        return payload.get("text") or "I'm here.", payload.get("moment", "REMINDER"), None

    def _exercise_job(self, title, steps, stop):
        started = self._mono()
        wait = self._sleep_override or stop.wait
        self.exercising = title
        try:
            wait(5)
            for index, (line, arms, head, hold) in enumerate(steps):
                if stop.is_set():
                    return
                activity.record(OUT, "care", f"{title}: step {index + 1} of {len(steps)}", line)
                self._say(line)
                if self.robot is not None:
                    self.robot.move_arms(*arms)
                    self.robot.move_head(*head)
                wait(hold + len(line.split()) / 2.5)
            if stop.is_set():
                return
            minutes = max(1, round((self._mono() - started) / 60))
            self.service.log("EXERCISE", minutes, text=title, source="ROBOT")
            self._cheer()
            self._say("Well done! That was a good exercise.")
            wait(3)
        except Exception as exc:
            handle_error("Homecare.Exercise", exc)
        finally:
            if self.exercising == title:
                self.exercising = None

    def pause(self):
        """Something more important started: stop the exercise (it starts again when resumed)."""
        self._stop_job.set()

    def cancel(self):
        """The user said stop: end the exercise, game or check-in. True when there was one."""
        active = self.expecting() or self.exercising is not None
        self._stop_job.set()
        self._end()
        return active

    # ------------------------------------------------------------------
    # Routines (all off until switched on in the dashboard)
    # ------------------------------------------------------------------

    def tick(self):
        if self._mono() - self._last_tick < TICK_EVERY_S or self._add_task is None:
            return []
        self._last_tick = self._mono()
        try:
            return self._due()
        except Exception as exc:
            handle_error("Homecare.Routine", exc)
            return []

    def _add(self, task):
        self._add_task(task["title"], kind=task["kind"], duration_minutes=1, payload=task["payload"])

    def _due(self):
        if self._quiet() or self.expecting() or self.exercising:
            return []
        started, now = [], self.service.now_local()
        settings, fired = self.service.settings(), self.service.fired()

        waiting = {n["id"]: n for n in self.service.notes("FROM_FAMILY", open_only=True)}
        if self._told_messages is None:
            self._told_messages = set()
        new = [n for i, n in waiting.items() if i not in self._told_messages]
        if new:
            self._told_messages |= set(waiting)
            senders = " and ".join(sorted({n["sender"] or "your family" for n in new}))
            self._add({"title": "New family message", "kind": "FAMILY_MESSAGE", "payload": {
                "type": "CARE", "what": "SAY", "moment": "GREET_FRIEND",
                "text": f"You have a new message from {senders}. Say, read my messages, to hear it."}})
            started.append("messages")

        for name, task in (("morning", self._task("BRIEFING", "Morning briefing", "BRIEFING", part="morning")),
                           ("checkin", self._task("CHECK_IN", "Daily check-in", "WELLBEING_CHECK")),
                           ("evening", self._task("BRIEFING", "Evening summary", "BRIEFING", part="evening"))):
            if not settings[name]["remind"] or fired.get(name) == now.date().isoformat():
                continue
            hour, minute = map(int, settings[name]["at"].split(":"))
            planned = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if planned <= now < planned + timedelta(minutes=DAILY_LATE_MINUTES):
                self.service.mark_fired(name, now.date().isoformat())
                self._add(task["task"])
                started.append(name)

        water = self.service.water()
        exercise = [e for e in self.service.today() if e["kind"] == "EXERCISE"]
        for name, last, needed, title, line in (
                ("water", water["last_at"], water["glasses"] < water["goal"], "Water reminder",
                 f"It's time for some water. You have had {water['glasses']:g} of {water['goal']} glasses today."),
                ("move", exercise[-1]["occurred_at"] if exercise else None, True, "Time to move",
                 "You have been still for a while. Would you like to stretch with me? Say, let's stretch.")):
            rule = settings[name]
            if not rule["remind"] or not needed or not rule["start"] <= now.strftime("%H:%M") < rule["end"]:
                continue
            hour, minute = map(int, rule["start"].split(":"))
            since = [now.replace(hour=hour, minute=minute, second=0, microsecond=0)]
            since += [datetime.fromisoformat(v).astimezone() for v in (last, fired.get(name)) if v]
            if now - max(since) >= timedelta(minutes=rule["every_minutes"]):
                self.service.mark_fired(name, now.isoformat())
                self._add({"title": title, "kind": "HEALTH_REMINDER",
                           "payload": {"type": "CARE", "what": "SAY", "text": line, "moment": "REMINDER"}})
                started.append(name)
        return started

    def start_task(self, what, choice=None):
        """The timeline task for a dashboard button, or None when the choice doesn't exist."""
        choice = str(choice or "").upper()
        if what == "EXERCISE":
            found = self._exercise(choice) if choice in ROUTINES else None
        elif what == "GAME":
            found = self._game(choice) if choice in GAMES else None
        elif what == "CHECK_IN":
            found = self._task("CHECK_IN", "Daily check-in", "WELLBEING_CHECK")
        elif what == "MESSAGES":
            found = self._task("MESSAGES", "Read family messages", "FAMILY_MESSAGE")
        else:
            part = "evening" if choice == "EVENING" else "morning"
            found = self._task("BRIEFING", "Evening summary" if part == "evening" else "Morning briefing",
                               "BRIEFING", part=part)
        return found["task"] if found else None

    def get_status(self):
        with self._lock:
            session = self._session
        return {"asking": session["question"] if session and self.expecting() else None,
                "activity": session["type"] if session else None, "exercising": self.exercising,
                "routines": [{"id": k, "title": v[0], "steps": len(v[1])} for k, v in ROUTINES.items()],
                "games": [{"id": k, "title": v} for k, v in GAMES.items()]}
