"""Every kind of event Aisty can act on, sorted into the owner's four importance tiers.

Tier 1 SAFETY      - protect people (and the robot) right now; always wins.
Tier 2 HEALTH      - time-sensitive care and wellbeing.
Tier 3 USER_REQUEST - things the user asked for.
Tier 4 BACKGROUND  - Aisty's own housekeeping; never interrupts anything.

Rule of thumb for a new kind: could someone get hurt if it waits? -> 1.
Is it about the person's health or care schedule? -> 2. Did the user ask for
it? -> 3. Otherwise -> 4. An alert found during background work (for example
a patrol) is raised as its own tier-1 event.
"""

TIER_NAMES = {1: "SAFETY", 2: "HEALTH", 3: "USER_REQUEST", 4: "BACKGROUND"}

# kind: (tier, description)
CATALOGUE = {
    # ---- Tier 1: safety ----
    "SAFETY": (1, "Safety check or general safety alert"),
    "SMOKE_ALARM": (1, "Smoke alarm sound heard (T3 pattern)"),
    "FIRE_SMOKE": (1, "Fire or smoke seen by the camera"),
    "FALL": (1, "Possible fall detected"),
    "HELP_REQUEST": (1, "User asked for help or said it is an emergency"),
    "PERSON_UNWELL": (1, "Person looks or sounds unwell"),
    "DISTRESS_SOUND": (1, "Scream, crash or glass breaking"),
    "DANGEROUS_ACTION": (1, "Possibly dangerous action seen"),
    "UNKNOWN_PERSON": (1, "Unrecognised person detected"),
    "CHARGING": (1, "Battery low: Aisty needs charging"),
    "ROBOT_FAULT": (1, "Robot hardware or sensor problem"),
    "OBSTACLE": (1, "Aisty stopped for an obstacle or drop-off"),
    # ---- Tier 2: health ----
    "MEDICATION": (2, "Medication reminder"),
    "HEALTH_REMINDER": (2, "Health reminder: water, meals, exercise, appointments, rest"),
    "WELLBEING_CHECK": (2, "Gentle check-in after a low mood or 'not feeling well' cue"),
    # ---- Tier 3: user requests ----
    "CONVERSATION": (3, "Chat with Aisty"),
    "ACTIVITY": (3, "Joke, story or trivia"),
    "READING": (3, "Reading companion"),
    "ROUTINE": (3, "Dance or movement routine"),
    "GAME": (3, "Brain games and copycat"),
    "EXERCISE": (3, "Guided stretch, arm exercise or breathing"),
    "BRIEFING": (3, "Morning briefing or evening summary"),
    "FAMILY_MESSAGE": (3, "Message from the family"),
    "REMINDER": (3, "Personal reminder (not health related)"),
    "INFO_REQUEST": (3, "Question about the plan, the time or the battery"),
    "CUSTOM": (3, "Anything else the user scheduled"),
    # ---- Tier 4: background ----
    "AMBIENT": (4, "Ambient expressions and lights"),
    "CHECK_IN": (4, "Proactive check-in"),
    "PATROL": (4, "Routine patrol"),
    "REPORT": (4, "Generating a report"),
    "MAINTENANCE": (4, "Backups, data clean-up and self-checks"),
}

DEFAULT_TIER_BY_KIND = {kind: tier for kind, (tier, _) in CATALOGUE.items()}

# Safety-detection types (surveillance/detection_pipeline.py) -> timeline kind.
DETECTION_KIND = {
    "SMOKE_ALARM": "SMOKE_ALARM",
    "VISUAL_SMOKE": "FIRE_SMOKE",
    "VISUAL_FLAME": "FIRE_SMOKE",
    "FALL_SUSPECTED": "FALL",
    "SCREAM": "DISTRESS_SOUND",
    "CRASH": "DISTRESS_SOUND",
    "GLASS_BREAK": "DISTRESS_SOUND",
    "DANGEROUS_ACTION": "DANGEROUS_ACTION",
    "UNRECOGNIZED_PERSON": "UNKNOWN_PERSON",
    "NIGHT_MOVEMENT": "SAFETY",
}

# What Aisty says when a detection needs attention. Always uncertain, never a diagnosis.
ALERT_SPEECH = {
    "SMOKE_ALARM": "I think I hear a smoke alarm. Please check that everyone is safe. If there is a fire, leave and call 994.",
    "FIRE_SMOKE": "I may be seeing smoke or fire. Please check right away. If there is a fire, leave and call 994.",
    "FALL": "Fall detected! Someone please help! Are you okay? If you are hurt, call 999.",
    "DISTRESS_SOUND": "I heard a loud or worrying sound. Is everything okay?",
    "DANGEROUS_ACTION": "Please be careful. That might not be safe.",
    "UNKNOWN_PERSON": "Hello. I don't think we've met. I've let the owner know someone is here.",
    "PERSON_UNWELL": "You don't seem to be feeling well. Would you like me to remind you to rest, or call someone?",
    "SAFETY": "I noticed something that may need checking.",
}

# Face/gesture to show with each alert.
ALERT_MOMENT = {
    "SMOKE_ALARM": "PANIC", "FIRE_SMOKE": "PANIC", "FALL": "PANIC", "HELP_REQUEST": "PANIC",
    "DISTRESS_SOUND": "WORRIED", "DANGEROUS_ACTION": "WORRIED", "PERSON_UNWELL": "WORRIED",
    "UNKNOWN_PERSON": "ALERT", "SAFETY": "ALERT",
}


def catalogue():
    """The full event list for the API and dashboard."""
    return [
        {"kind": kind, "tier": tier, "tier_name": TIER_NAMES[tier], "description": text}
        for kind, (tier, text) in sorted(CATALOGUE.items(), key=lambda item: (item[1][0], item[0]))
    ]
