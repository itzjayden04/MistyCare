"""Misty's own built-in actions, images and sounds (owner request 2026-12-30).

They already live on the robot; AIstyCARE only starts them by name. The names and
timings were read from the owner's robot (/api/actions, /api/images/list, /api/audio/list).
An action moves the head and arms and changes the face and light. None drives the wheels.
"""

import re

# name on the robot: (label, emoji, seconds, face it shows, arms (left, right) and head
# (pitch, roll, yaw) at the end). The last three are only used by the simulation and the 3D Aisty.
ACTIONS = {
    "body-reset": ("Body Reset", "😀", 1.0, "NEUTRAL", (89, 89), (-5, 0, 0)),
    "hi": ("Hi", "👋", 0.5, "HAPPY", (-89, 89), None),
    "walk-angry": ("Walk Angry", "🚶", 6.0, "WORRIED", (39, -39), (10, -5, -25)),
    "walk-fast": ("Walk Fast", "🏃", 3.5, "CURIOUS", (89, 30), (-5, 5, -15)),
    "love": ("Love", "😍", 1.0, "LOVE", (89, -89), (-5, -10, 3)),
    "look-right": ("Look Right", "👉", 0.7, "CURIOUS", (89, -89), (5, -5, -10)),
    "look-left": ("Look Left", "👈", 0.7, "CURIOUS", (-89, 89), (-5, 5, 10)),
    "head-nod-slow": ("Head Nod Slow", "👍", 5.4, None, (-89, -89), (-5, 0, 0)),
    "listen": ("Listen", "🎧", 3.0, "SURPRISED", None, (-5, 0, 0)),
    "mad": ("Mad", "😾", 2.1, "NEUTRAL", (89, 89), (-5, 0, 0)),
    "hug": ("Hug", "🤲", 1.0, "HAPPY", (-89, -89), (-15, 0, 0)),
    "party": ("Party", "🎉", 5.0, "HAPPY", (89, 89), (-5, 0, 0)),
    "oops": ("Oops", "🙃", 2.0, "SURPRISED", (89, 89), None),
    "sleep": ("Sleep", "💤", 1.5, "SLEEPY", (89, 89), (-25, -30, 40)),
    "self-destruct": ("Self Destruct", "💣", 2.0, "PANIC", None, (-5, 0, 0)),
    "surprise": ("Surprise", "😮", 1.0, "SURPRISED", (-89, -89), None),
    "suspicious": ("Suspicious", "🕵️", 0.7, "CURIOUS", (89, -89), (-5, -20, 0)),
    "terror": ("Terror", "💀", 0.3, "PANIC", (-10, -10), (-5, 0, 0)),
    "think": ("Think", "🧠", 3.7, "CURIOUS", (89, 89), (-5, 0, 0)),
    "cute": ("Cute", "🧸", 4.0, "HAPPY", (89, 89), (-5, 25, 0)),
    "dizzy": ("Dizzy", "💫", 1.0, "SURPRISED", (30, -20), (-15, 15, 15)),
    "cry-fast": ("Cry Fast", "😢", 2.8, "SAD", None, (-5, 0, 0)),
    "cry-slow": ("Cry Slow", "😿", 5.0, "SAD", None, (-5, 0, 0)),
    "confused": ("Confused", "😕", 6.0, "PANIC", (-89, -89), (-5, 0, 0)),
    "concerned": ("Concerned", "😨", 2.0, "WORRIED", (-89, -89), (-5, -25, 0)),
    "admire": ("Admire", "😳", 2.0, "HAPPY", (-89, 89), (-5, 0, 0)),
    "angry": ("Angry", "💢", 0.5, "WORRIED", (-45, -45), (0, 0, 0)),
    "check-surroundings-slow": ("Check Surroundings Slow", "👀", 4.5, "CURIOUS", (89, 89), (-5, 0, 0)),
    "jump": ("Jump", "🚀", 1.7, "PANIC", (29, 29), (-5, 0, 0)),
    "sad": ("Sad", "😞", 2.5, "SAD", (89, 89), (-5, 0, 0)),
}

# file on the robot: (label, emoji, closest AIstyCARE expression for the 3D Aisty)
IMAGES = {
    "e_DefaultContent.jpg": ("Default", "😀", "NEUTRAL"),
    "e_Joy.jpg": ("Joy", "😂", "HAPPY"),
    "e_Anger.jpg": ("Anger", "😠", "WORRIED"),
    "e_Sadness.jpg": ("Sadness", "😢", "SAD"),
    "e_Amazement.jpg": ("Amazement", "😮", "SURPRISED"),
    "e_Aggressiveness.jpg": ("Aggressiveness", "😈", "WORRIED"),
    "e_Contempt.jpg": ("Contempt", "🤔", "CURIOUS"),
    "e_Love.jpg": ("Love", "❤️", "LOVE"),
    "e_JoyGoofy.jpg": ("Joy Goofy", "🤣", "HAPPY"),
    "e_JoyGoofy2.jpg": ("Joy Goofy 2", "😂", "HAPPY"),
    "e_JoyGoofy3.jpg": ("Joy Goofy 3", "😹", "HAPPY"),
    "e_Sleepy.jpg": ("Sleepy", "😴", "SLEEPY"),
    "e_Surprise.jpg": ("Surprise", "🤯", "SURPRISED"),
    "e_Terror.jpg": ("Terror", "😨", "PANIC"),
    "e_Admiration.jpg": ("Admiration", "😳", "HAPPY"),
    "e_ContentLeft.jpg": ("Content Left", "👈", "CURIOUS"),
    "e_ContentRight.jpg": ("Content Right", "👉", "CURIOUS"),
    "e_Joy2.jpg": ("Joy 2", "😂", "HAPPY"),
    "e_Fear.jpg": ("Fear", "💀", "PANIC"),
    "e_Disoriented.jpg": ("Disoriented", "💫", "SURPRISED"),
    "e_EcstacyStarryEyed.jpg": ("Starry Eyes", "🤩", "HAPPY"),
    "e_EcstacyHilarious.jpg": ("Ecstacy Hilarious", "🥰", "HAPPY"),
    "e_Rage.jpg": ("Rage 1", "😡", "WORRIED"),
    "e_Rage2.jpg": ("Rage 2", "😤", "WORRIED"),
    "e_Rage3.jpg": ("Rage 3", "💢", "WORRIED"),
    "e_Rage4.jpg": ("Rage 4", "💭", "WORRIED"),
    "e_Sleeping.jpg": ("Sleeping", "😪", "SLEEPY"),
    "e_SleepingZZZ.jpg": ("Sleeping Zzz", "😴", "SLEEPY"),
    "e_SystemCamera.jpg": ("Camera", "📷", None),
}

# file on the robot: (label, emoji)
SOUNDS = {
    "s_Love.wav": ("Love", "❤️"),
    "s_Fear.wav": ("Fear", "😱"),
    "s_Awe.wav": ("Awe", "🤩"),
    "s_Awe2.wav": ("Awe 2", "😳"),
    "s_Awe3.wav": ("Awe 3", "😵"),
    "s_Sleepy.wav": ("Sleepy", "💤"),
    "s_Sadness.wav": ("Sadness", "😭"),
    "s_Sadness2.wav": ("Sadness 2", "🙁"),
    "s_PhraseOwOwOw.wav": ("Ow ow ow", "😖"),
    "s_Annoyance.wav": ("Annoyance", "🙄"),
    "s_Ecstacy.wav": ("Ecstacy", "🥰"),
    "s_Ecstacy2.wav": ("Ecstacy 2", "😹"),
    "s_PhraseHello.wav": ("Hello", "👋"),
    "s_PhraseOopsy.wav": ("Oopsy", "😅"),
    "s_DisorientedConfused.wav": ("Disoriented Confused", "💫"),
    "s_DisorientedConfused2.wav": ("Disoriented Confused 2", "😨"),
    "s_Distraction.wav": ("Distraction", "😎"),
    "s_Joy.wav": ("Joy", "😂"),
    "s_Rage.wav": ("Rage", "😡"),
    "s_PhraseEvilAhHa.wav": ("Evil Ah Ha", "💣"),
    "s_PhraseByeBye.wav": ("Bye Bye", "👋"),
    "s_PhraseUhOh.wav": ("Uh Oh", "🙃"),
    "s_PhraseNoNoNo.wav": ("No!", "💭"),
    "s_SleepySnore.wav": ("Sleepy Snore", "😴"),
    "s_Grief.wav": ("Grief", "😩"),
    "s_Loathing.wav": ("Loathing", "🤢"),
    "s_Disgust.wav": ("Disgust", "😠"),
    "s_Disapproval.wav": ("Disapproval", "🤔"),
    "s_Acceptance.wav": ("Acceptance", "😀"),
}

# Actions can be edited on the robot, so each script is checked before it is used: only
# these commands may appear (no driving, skills, camera, speech or hazard settings).
SAFE_COMMANDS = {"ARMS", "ARM", "HEAD", "IMAGE", "LED", "LED-PATTERN", "PAUSE", "AUDIO", "STOP-FOLLOW",
                 "RESET-EYES", "RESET-LAYERS"}


def script_is_safe(script):
    commands = set(re.findall(r"[A-Z][A-Z-]+(?=\s*[:;])", str(script or "")))
    return bool(commands) and commands <= SAFE_COMMANDS


def catalogue():
    return {"actions": [{"name": n, "label": a[0], "emoji": a[1], "seconds": a[2]} for n, a in ACTIONS.items()],
            "images": [{"name": n, "label": i[0], "emoji": i[1]} for n, i in IMAGES.items()],
            "sounds": [{"name": n, "label": s[0], "emoji": s[1]} for n, s in SOUNDS.items()]}
