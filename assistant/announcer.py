"""Misty says important status out loud (owner request 2026-12-07, item 3).

Notifications can carry a ``speak`` sentence and a reaction ``moment``. The
announcer plays them one at a time on a background thread, waits until
Misty is not already talking, and drops repeats of the same sentence within
a short window so Misty does not nag.
"""

import queue
import threading
import time

from monitoring.error_handler import handle_error


class Announcer:

    REPEAT_WINDOW_SECONDS = 120

    def __init__(self, speech, reactions=None, monotonic=None, sleep=None):
        self.speech = speech
        self.reactions = reactions
        self._mono = monotonic or time.monotonic
        self._sleep = sleep or time.sleep
        self._queue = queue.Queue(maxsize=50)
        self._recent = {}
        self._thread = None
        self._stop = threading.Event()
        self.spoken = 0

    def announce(self, text, moment=None, priority=False):
        """Queue a sentence. Returns False when it repeats something said moments ago."""
        if not text:
            return False
        now = self._mono()
        if now - self._recent.get(text, -1e9) < self.REPEAT_WINDOW_SECONDS:
            return False
        self._recent[text] = now
        if priority:  # safety: say it now, interrupting other speech
            self._say(text, moment, interrupt=True)
            return True
        try:
            self._queue.put_nowait((text, moment))
        except queue.Full:
            return False
        self._ensure_thread()
        return True

    def _ensure_thread(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="MistyAnnouncer", daemon=True)
            self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                text, moment = self._queue.get(timeout=1)
            except queue.Empty:
                continue
            waited = 0
            while self._speaking() and waited < 20:
                self._sleep(0.5)
                waited += 0.5
            self._say(text, moment)

    def drain(self):
        """Speak everything queued now (used by tests and on shutdown)."""
        while True:
            try:
                text, moment = self._queue.get_nowait()
            except queue.Empty:
                return
            self._say(text, moment)

    def _speaking(self):
        try:
            return self.speech.get_playback_state().get("state") == "SPEAKING"
        except Exception:
            return False

    def _say(self, text, moment, interrupt=False):
        try:
            if interrupt and self._speaking():
                self.speech.stop()
            if moment and self.reactions is not None:
                self.reactions.react(moment)
            if self.speech.speak(text).get("success"):
                self.spoken += 1
        except Exception as exc:
            handle_error("Announcer", exc)

    def stop(self):
        self._stop.set()
        return {"success": True}
