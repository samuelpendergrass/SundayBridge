"""
Weekly schedule: starts and stops captions at set times, and starts them again if they fail.

An entry is {"days": [0..6], "start": "HH:MM", "stop": "HH:MM"} with 0 = Monday, in this
computer's local time. A stop time earlier than the start time means the next day.

What the operator does by hand wins: Stop (or Monitor) during a scheduled time keeps captions off
until the next one, and captions started by hand outside the schedule are left alone.
"""
import re
import sys
import threading
import time
from datetime import datetime, timedelta

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MAX_ENTRIES = 20
RETRY_DELAY = 30.0  # seconds captions must be down before another try
_HHMM = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


def clean_entries(value):
    """Validated copy of a schedule list; raises ValueError."""
    if not isinstance(value, list) or len(value) > MAX_ENTRIES:
        raise ValueError(f"the schedule must be a list of up to {MAX_ENTRIES} entries")
    out = []
    for e in value:
        if not isinstance(e, dict):
            raise ValueError("each schedule entry needs days, start and stop")
        days = sorted({int(d) for d in e.get("days") or []})
        if not days or days[0] < 0 or days[-1] > 6:
            raise ValueError("choose at least one day")
        start, stop = str(e.get("start", "")), str(e.get("stop", ""))
        if not (_HHMM.fullmatch(start) and _HHMM.fullmatch(stop)):
            raise ValueError("times must look like 09:30")
        if start == stop:
            raise ValueError("start and stop times must differ")
        out.append({"days": days, "start": start, "stop": stop})
    return out


def windows(entries, now, dated=()):
    """
    (start, end) datetimes: the weekly entries from yesterday to a week ahead, plus any dated
    (start, end) pairs. Overlapping or touching ones are merged.
    """
    found = [(a, b) for a, b in dated if b > now - timedelta(days=1)]
    for offset in range(-1, 9):
        day = (now + timedelta(days=offset)).date()
        for e in entries:
            if day.weekday() not in e["days"]:
                continue
            a = datetime.combine(day, datetime.strptime(e["start"], "%H:%M").time())
            b = datetime.combine(day, datetime.strptime(e["stop"], "%H:%M").time())
            if b <= a:
                b += timedelta(days=1)
            found.append((a, b))
    merged = []
    for a, b in sorted(found):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def _when(t, now):
    day = DAY_NAMES[t.weekday()]
    if abs((t.date() - now.date()).days) > 6:
        day += f" {t:%b} {t.day}"
    return f"{day} {t.hour % 12 or 12}:{t:%M %p}"


CLEAR_AFTER = 60.0  # seconds phones keep the last lines after captions end


class Scheduler:
    def __init__(self, settings, engine, now=datetime.now, clock=time.monotonic,
                 retry_delay=RETRY_DELAY):
        self.s, self.engine = settings, engine
        self.now, self.clock, self.retry_delay = now, clock, retry_delay
        self.lock = threading.RLock()
        self.dated = lambda: []  # extra (start, end) times, e.g. from Planning Center
        self.inside = False     # we were inside a scheduled time at the last tick
        self.held = False       # the operator stopped captions during this scheduled time
        self.by_hand = False    # captions were started by hand, so the app offers Stop
        self.down_since = None
        self.clear_at = None    # when to clear phones, after captions ended
        self.last_failure = ""
        self._quit = threading.Event()

    def _current(self, now):
        if not self.s.d.get("schedule_on"):
            return None, []
        ws = windows(clean_entries(self.s.d.get("schedule") or []), now, self.dated())
        return next((w for w in ws if w[0] <= now < w[1]), None), ws

    def _alive(self):
        t = self.engine.thread
        return t is not None and t.is_alive()

    def _captioning(self):
        return self._alive() and self.engine.transcribing

    def _clear_when_due(self):
        if self.clear_at is None or self.clock() < self.clear_at:
            return
        self.clear_at = None
        if not self._captioning():
            self.engine.pub_hub.publish({"type": "clear"})

    def lines_to_clear(self):
        """For quitting: True when phones are showing, or still hold, lines from these captions."""
        with self.lock:
            return self.clear_at is not None or self._captioning()

    def tick(self):
        with self.lock:
            self._clear_when_due()
            window, _ = self._current(self.now())
            if not self.s.d.get("schedule_on"):
                self.inside, self.held = False, False  # switching it off stops nothing
                return
            if window is None:
                if self.inside:
                    stopped_by_hand = self.held  # then Stop has already started the countdown
                    self.inside, self.held, self.down_since = False, False, None
                    if self._alive():
                        print("[schedule] stopping captions")
                        self.engine.stop()
                    if not stopped_by_hand:
                        self.clear_at = self.clock() + CLEAR_AFTER
                return
            if not self.inside:
                self.inside, self.held, self.down_since = True, False, None
                self.last_failure = ""
                self._fresh_session()
                if self._alive() and not self.engine.transcribing:
                    self.engine.stop()  # was only monitoring the input
                if not self._alive():
                    self._start()
                return
            if self.held or self._alive():
                self.down_since = None
                return
            if self.down_since is None:
                self.down_since = self.clock()
                self.last_failure = self.engine.error or "captions stopped"
                print(f"[schedule] {self.last_failure}; trying again in "
                      f"{self.retry_delay:.0f} s", file=sys.stderr)
            elif self.clock() - self.down_since >= self.retry_delay:
                self.down_since = None
                self._start()

    def _fresh_session(self):
        """A pause or old lines left from last time must not carry into this one."""
        if self._alive() and self.engine.transcribing:
            return  # already captioning (started by hand): leave the screen as it is
        self.engine.after_settings(self.s.update({"paused": False}))
        self.engine.pub_hub.publish({"type": "clear"})

    def _start(self):
        self.by_hand = False
        self.clear_at = None
        print("[schedule] starting captions")
        self.engine.refresh_devices()
        self.engine.start(True)

    def operator(self, action):
        """Call before carrying out a button press: "start", "stop" or "monitor"."""
        with self.lock:
            if action == "start" and not (self._alive() and self.engine.transcribing):
                # Live captions begins switched on, however it was left
                self.engine.after_settings(self.s.update({"paused": False}))
            if action == "start":  # not "retry now" for a service the schedule is running
                self.by_hand = not self.inside or self.held
                self.clear_at = None
            elif action == "stop" and self._captioning():
                self.clear_at = self.clock() + CLEAR_AFTER
            self.held = action != "start" and self.inside
            self.down_since = None

    def expected(self):
        """True when the schedule says captions should be running right now."""
        return bool(self.inside and not self.held and self.s.d.get("schedule_on"))

    def info(self):
        """The schedule as data, for the app: the window going on now and what comes next."""
        iso = lambda t: t.isoformat(timespec="seconds")
        try:
            now = self.now()
            window, ws = self._current(now)
            weekly = windows(clean_entries(self.s.d.get("schedule") or []), now)
        except (ValueError, TypeError):
            window, ws, weekly = None, [], []
        return {"on": bool(self.s.d.get("schedule_on")), "held": self.held, "by_hand": self.by_hand, "now": iso(self.now()),
                "window": [iso(window[0]), iso(window[1])] if window else None,
                "next": next(([iso(a), iso(b)] for a, b in ws if a > self.now()), None),
                "weekly": [[iso(a), iso(b)] for a, b in weekly if b > self.now()][:12]}

    def status(self):
        """One line for the operator page."""
        try:
            now = self.now()
            window, ws = self._current(now)
        except (ValueError, TypeError) as e:
            return f"The saved schedule can't be read: {e}"
        if not self.s.d.get("schedule_on"):
            return "Schedule is off."
        if window:
            if self.held:
                return f"Stopped by hand. The schedule resumes after {_when(window[1], now)}."
            text = f"Scheduled now, until {_when(window[1], now)}."
            if self.last_failure:
                text += f" Last problem: {self.last_failure}"
            return text
        upcoming = next((w for w in ws if w[0] > now), None)
        if not upcoming:
            return "No times set yet."
        return f"Next: {_when(upcoming[0], now)} to {_when(upcoming[1], now)}."

    def run_forever(self, every=1.0):
        while not self._quit.wait(every):
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001  (the schedule thread must survive)
                print(f"[schedule] {type(e).__name__}: {e}", file=sys.stderr)

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def close(self):
        self._quit.set()
