"""Turn what the user said after "Hello Aisty" into a task or a control action."""

import re
from datetime import datetime, timedelta

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "forty five": 45, "a": 1, "an": 1, "half an": 0.5,
}


def _number(text):
    text = text.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return float(text)
    return NUMBER_WORDS.get(text)


def parse_when(text, now_local):
    """Find "in 10 minutes", "in two hours" or "at 3", "at 3:30 pm", "at eight o'clock"."""
    m = re.search(r"\bin (\d+(?:\.\d+)?|[a-z]+(?: [a-z]+)?) (minute|minutes|min|hour|hours)\b", text)
    if m and _number(m.group(1)) is not None:
        amount = _number(m.group(1))
        return now_local + (timedelta(hours=amount) if m.group(2).startswith("hour") else timedelta(minutes=amount))
    m = re.search(r"\bat (\d{1,2}|[a-z]+)(?::(\d{2}))?(?: ?o'? ?clock)? ?(am|pm|a m|p m|in the morning|in the afternoon|in the evening|tonight)?\b", text)
    if m:
        hour = _number(m.group(1))
        if hour is None or not 1 <= hour <= 23:
            return None
        hour, minute = int(hour), int(m.group(2) or 0)
        suffix = (m.group(3) or "").replace(" ", "")
        if suffix in ("pm", "intheafternoon", "intheevening", "tonight") and hour < 12:
            hour += 12
        elif suffix in ("am", "inthemorning") and hour == 12:
            hour = 0
        when = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if not suffix and when <= now_local and hour < 12:
            when += timedelta(hours=12)  # "at 3" in the afternoon means 3 pm
        if when <= now_local:
            when += timedelta(days=1)
        return when
    return None


def parse(transcript, now_local=None):
    """Return a dict: {"action": "CONTROL"|"TASK", ...}."""
    now_local = now_local or datetime.now().astimezone()
    text = " ".join(re.sub(r"[^a-z0-9: ']+", " ", str(transcript or "").lower()).split())
    if not text:
        return {"action": "NONE"}

    # Patrol mode by voice (2026-12-09); checked before "stop" so "stop patrol" turns it off.
    if re.search(r"\b(stop|turn off|switch off|end|exit|leave|deactivate|disable|cancel|quit)( the| your)? "
                 r"(patrol|patrolling)( mode)?\b|\bstop (wandering|roaming)\b", text):
        return {"action": "CONTROL", "control": "PATROL_OFF"}
    if re.search(r"\b(start|turn on|switch on|go into|go in to|get into|enter|begin|activate|enable|use)( the| your)? "
                 r"(patrol|patrolling)( mode)?\b|\bgo (on )?(patrol|patrolling)\b|\bpatrol (the |my |this )?"
                 r"(house|home|room|area|place|around)\b|\b(start|go) (wandering|roaming|exploring)\b"
                 r"|\bwander around\b", text):
        return {"action": "CONTROL", "control": "PATROL_ON"}
    if re.search(r"\bwhat (do|can) you see\b|\bwhat are you (looking at|seeing)\b|\bwho (do|can) you see\b"
                 r"|\bwhat('s| is) (in front of you|around you)\b|\bdo you see (anyone|anybody|someone|somebody|me)\b",
                 text):
        return {"action": "CONTROL", "control": "DESCRIBE_SEEN"}
    if (re.search(r"\b(stop|cancel|never mind|nevermind|be quiet|quiet|stop following)\b", text)
            or re.fullmatch(r"(?:(?:ok |okay )?aisty )?(?:stay|wait)(?: there| here)?(?: aisty)?(?: please)?", text)):
        return {"action": "CONTROL", "control": "CANCEL_CURRENT"}
    if re.search(r"\b(what are you doing|what('s| is) next|my schedule|what('s| is) on|your plan|task list)\b", text):
        return {"action": "CONTROL", "control": "DESCRIBE_PLAN"}
    if re.search(r"\b(battery|charge level|how much power)\b", text):
        return {"action": "CONTROL", "control": "BATTERY"}
    if re.search(r"\b(help me|emergency|i fell|i have fallen|can't breathe|cannot breathe|chest pain|fire)\b", text):
        return {"action": "TASK", "kind": "HELP_REQUEST", "title": "Help request", "duration": 1,
                "payload": {"type": "HELP"}}
    if re.search(r"\b(i feel|i'm feeling|i am feeling|feeling)\b.*\b(sick|unwell|dizzy|ill|pain|bad|sad|lonely|down|tired)\b"
                 r"|\b(not feeling well|don't feel well|do not feel well)\b", text):
        return {"action": "TASK", "kind": "WELLBEING_CHECK", "title": "Wellbeing check", "duration": 3,
                "payload": {"type": "CHAT", "text": str(transcript).strip()[:2000], "wellbeing": True}}

    reminder = re.search(r"\bremind me (?:to )?(.+)", text)
    if reminder:
        body = reminder.group(1)
        when = parse_when(body, now_local)
        what = re.sub(r"\b(in \S+(?: \S+)? (?:minutes?|min|hours?)|at \S+(?::\d{2})?(?: ?o'? ?clock)?(?: ?(?:am|pm|a m|p m|in the \w+|tonight))?)\b", "", body)
        what = " ".join(what.split()) or "your reminder"
        if re.search(r"\b(medicine|medication|pill|pills|tablet|tablets|insulin)\b", body):
            kind = "MEDICATION"
        elif re.search(r"\b(water|drink|eat|meal|lunch|dinner|breakfast|exercise|walk|stretch|doctor|"
                       r"clinic|appointment|rest|sleep|blood pressure)\b", body):
            kind = "HEALTH_REMINDER"
        else:
            kind = "REMINDER"
        if when is None:
            return {"action": "CONTROL", "control": "ASK_TIME", "what": what}
        return {"action": "TASK", "kind": kind, "title": f"Reminder: {what}"[:200], "start": when,
                "duration": 2, "payload": {"type": "REMINDER", "text": what}}

    for word, activity in (("joke", "JOKE"), ("story", "STORY"), ("trivia", "TRIVIA"), ("quiz", "TRIVIA")):
        if re.search(rf"\b{word}\b", text):
            topic = re.search(r"\babout (.+)", text)
            return {"action": "TASK", "kind": "ACTIVITY", "title": f"{activity.title()}", "duration": 3,
                    "payload": {"type": "ACTIVITY", "activity": activity,
                                "topic": topic.group(1)[:100] if topic else None}}
    pets = (
        (r"\bfollow (me|us)\b|\bcome with me\b", "follow", "Follow me"),
        (r"\b(find|look for|search for|go find|go to|move towards?|go towards?)( a| an| the| some| any)? "
         r"(human|person|people|someone|somebody|anyone|anybody|him|her)\b|\bfind me\b", "find_person", "Find someone"),
        (r"\b(shake|shake my|give me your|give me a) hands?\b|\bhandshake\b", "handshake", "Handshake"),
        (r"\blook at me\b|\bface me\b|\bturn to me\b|\bturn around\b", "face_person", "Look at me"),
        (r"\bcome (here|closer|to me|over)\b|\b(go|move|drive|roll) to me\b|\bcome (and )?see me\b", "approach", "Come here"),
    )
    for pattern, behaviour, title in pets:
        if re.search(pattern, text):
            return {"action": "TASK", "kind": "ROUTINE", "title": title,
                    "duration": 3 if behaviour == "follow" else 0.5,
                    "payload": {"type": "PET", "behaviour": behaviour}}
    moves = (
        (r"\b(move|go|roll|drive) (forward|forwards|closer|ahead)\b", "come_closer"),
        (r"\b(move|go|roll|drive) back(ward|wards)?\b|\bback up\b", "back_up"),
        (r"\bturn (to the |to your )?left\b", "turn_left"),
        (r"\bturn (to the |to your )?right\b", "turn_right"),
        (r"\blook around\b", "look_around"),
        (r"\bwave\b", "wave"),
        (r"\bnod\b", "nod"),
    )
    for pattern, move in moves:
        if re.search(pattern, text):
            return {"action": "TASK", "kind": "ROUTINE", "title": move.replace("_", " ").capitalize(),
                    "duration": 0.5, "payload": {"type": "MOVE", "action": move}}
    if re.search(r"\b(copycat|play a game|game)\b", text):
        return {"action": "TASK", "kind": "GAME", "title": "Copycat game", "duration": 3,
                "payload": {"type": "CHAT", "text": "Let's play a simple word game."}}
    if re.search(r"\b(dance|celebrate|celebration)\b", text):
        return {"action": "TASK", "kind": "ROUTINE", "title": "Dance", "duration": 1,
                "payload": {"type": "ROUTINE", "routine": "CELEBRATION"}}

    return {"action": "TASK", "kind": "CONVERSATION", "title": "Conversation", "duration": 2,
            "payload": {"type": "CHAT", "text": str(transcript).strip()[:2000]}}
