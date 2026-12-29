"""Which of Aisty's body parts a task needs (owner request 2026-12-09).

Tasks that need different parts run at the same time: Aisty can follow you
(wheels + head) while telling a joke (voice), or wave (arms) while it drives.
Two tasks that need the same part take turns, by importance tier as before.
"""

WHEELS, HEAD, ARMS, VOICE = "WHEELS", "HEAD", "ARMS", "VOICE"
ALL = (WHEELS, HEAD, ARMS, VOICE)

PET_PARTS = {
    "follow": (WHEELS, HEAD),
    "approach": (WHEELS, HEAD),
    "find_person": (WHEELS, HEAD),
    "face_person": (WHEELS, HEAD),
    "handshake": (ARMS, HEAD),
}
MOVE_PARTS = {"nod": (HEAD,), "look_around": (HEAD,), "wave": (ARMS,)}


def parts_for(kind, payload=None, tier=None):
    """The body parts a task holds while it runs (speech lines inside a movement don't count)."""
    payload = payload or {}
    kind_of = payload.get("type")
    if tier == 1 or kind_of == "SAFETY_ALERT":
        return list(ALL)  # safety first: everything stops for an alert
    if kind_of == "PET":
        return list(PET_PARTS.get(payload.get("behaviour"), (WHEELS, HEAD)))
    if kind_of == "MOVE":
        return list(MOVE_PARTS.get(payload.get("action"), (WHEELS,)))
    if kind_of == "CARE" and payload.get("what") == "EXERCISE":
        return [VOICE, HEAD, ARMS]
    if kind_of == "ROUTINE":
        return [WHEELS, HEAD, ARMS]
    return [VOICE]  # conversation, activities, reminders, help, check-ins, charging
