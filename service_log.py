"""
A log of each service: its captions in English and Spanish, and how many people were watching.

Each service has two files in the data folder's "services" folder, named by when it starts:
  20261220-0900.json            what it was, its custom vocabulary and settings, and the viewers
  20261220-0900.captions.jsonl  one line for each caption, translation and filtered-out text

A finished service is also sent to this campus's relay with its campus key, without the filtered-out
text. The relay keeps it where only the server's administrator can read it, for the monitoring website. The
app shows only its own campus. Nothing here is ever on the public caption pages.

Viewers: the phones connected are counted every 15 seconds. For a Planning Center service only the time
between its start and end counts, not the minutes captions run before and after.
"""
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import planning
import words

FOLDER = "services"
ID = re.compile(r"\d{8}-\d{4}(?:\d\d)?")
SAMPLE_EVERY, SEND_EVERY, GRACE = 15.0, 300.0, 60.0
NOTICE_FOR = timedelta(days=3)  # how long a finished service is offered for download
OLD_GAP = 600.0  # a silence this long in the old single log starts another service
MAX_SEND = 4_500_000  # the relay takes 5 MB


def stamp(t):
    return datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def zoned(local_time):
    return local_time.astimezone().isoformat(timespec="seconds")


def viewers(summary):
    """Averages over the service from its minutes: [minute, average, most, Spanish average or None]."""
    rows = [m for m in summary.get("minutes") or []]
    if summary.get("start") and summary.get("end"):
        a, b = (datetime.fromisoformat(summary[k]).timestamp() // 60 for k in ("start", "end"))
        rows = [m for m in rows if a <= m[0] < b] or rows
    if not rows:
        return {"avg": None, "peak": None, "en": None, "es": None}
    mean = lambda values: round(sum(values) / len(values), 1)
    split = [m for m in rows if m[3] is not None]
    return {"avg": mean([m[1] for m in rows]), "peak": max(m[2] for m in rows),
            "en": mean([max(0, m[1] - m[3]) for m in split]) if split else None,
            "es": mean([m[3] for m in split]) if split else None}


def read_captions(records):
    """[{"t", "en", "es"}] from the log's records. Spanish for several lines sits beside the first."""
    lines, by_seq = [], {}
    for r in records:
        if r.get("type") == "final" and r.get("text"):
            lines.append({"t": r.get("t"), "en": str(r["text"]), "es": ""})
            if r.get("seq") is not None:
                by_seq[r["seq"]] = lines[-1]  # numbers start again when the app does
        elif r.get("type") == "translation" and r.get("es"):
            if r.get("keys"):
                rows = [by_seq[k] for k in r["keys"] if k in by_seq]
            else:  # the old log has no numbers: find the lines the sentence was made of
                rows = [x for x in lines[-8:] if x["en"] in str(r.get("text") or "")]
            for i, row in enumerate(rows):
                row["es"] = "" if i else str(r["es"])
    return lines


def as_text(summary, lines, campus, lang="both"):
    """The file people download: "en", "es", or "both" with the Spanish under each line."""
    if lang == "es" and not any(x.get("es") for x in lines):
        raise ValueError("No Español was logged for this service.")
    when = datetime.fromisoformat(summary["start"])
    out = [summary.get("title") or "Captions",
           " · ".join(x for x in (campus, f"{when:%A, %B} {when.day}, {when.year}", planning.clock(when)) if x)]
    v = viewers(summary)
    if v["avg"] is not None:
        out.append(f"Viewers: {v['avg']:g} on average, {v['peak']} at most")
        if v["es"] is not None:
            out.append(f"English {v['en']:g} on average, Español {v['es']:g} on average")
    out.append("")
    for x in lines:
        at = f"{datetime.fromtimestamp(x['t']):%-I:%M:%S %p}" if x.get("t") else ""
        if lang == "both":
            out += [f"[{at}] {x['en']}"] + ([f"    ES: {x['es']}"] if x.get("es") else []) + [""]
        elif x.get(lang):
            out += [f"[{at}] {x[lang]}", ""]
    return "\n".join(out)


def week_of(summary):
    """The Monday of the service's week."""
    d = datetime.fromisoformat(summary["start"]).date()
    return d - timedelta(days=d.weekday())


def averages(services, today):
    """
    For the services of one campus, or of all: the average service and the average week. A week is the
    sum of its services' averages. Only scheduled services count, and a week counts once it is over
    (unless there is no other). The app does not show these; they are for the website.
    """
    counted = [(s, viewers(s)) for s in services if s.get("scheduled") and s.get("ended")]
    counted = [(s, v) for s, v in counted if v["avg"] is not None]
    if not counted:
        return {"services": 0, "avg": None, "peak": None, "en": None, "es": None, "week": None, "weeks": 0}
    mean = lambda values: round(sum(values) / len(values), 1) if values else None
    weeks = {}
    for s, v in counted:
        weeks[week_of(s)] = weeks.get(week_of(s), 0) + v["avg"]
    over = [n for w, n in weeks.items() if w + timedelta(days=7) <= today] or list(weeks.values())
    return {"services": len(counted), "avg": mean([v["avg"] for _, v in counted]),
            "peak": max(v["peak"] for _, v in counted),
            "en": mean([v["en"] for _, v in counted if v["en"] is not None]),
            "es": mean([v["es"] for _, v in counted if v["es"] is not None]),
            "week": mean(over), "weeks": len(over)}


class ServiceLog:
    def __init__(self, app, folder, clock=time.time, opener=urllib.request.urlopen):
        self.app, self.data = app, Path(folder)
        self.folder = self.data / FOLDER
        self.clock, self.opener = clock, opener
        self.lock = threading.RLock()
        self.index = None      # id -> summary, read from the folder once
        self.cur = None        # the service going on
        self.file = None       # its captions file
        self.off_since = None
        self.samples = []      # this minute's (everyone, Spanish or None)
        self.minute = None
        self.sent = {}         # id -> the version the relay has
        self.asked = ""        # the relay `sent` is about
        self.problem = ""      # why services are not reaching the server
        self.complained = False
        self.wake, self._quit = threading.Event(), threading.Event()

    # ---- files --------------------------------------------------------------------
    def _path(self, ident, captions=False):
        if not ID.fullmatch(str(ident)):
            raise ValueError("There is no such service.")
        return self.folder / (f"{ident}.captions.jsonl" if captions else f"{ident}.json")

    def _save(self, summary, news=True):
        """`news`: something the server should hear about."""
        if news:
            summary["rev"] = int(summary.get("rev") or 0) + 1
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self._path(summary["id"])
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        self._all()[summary["id"]] = summary

    def _all(self):
        if self.index is None:
            self.index = {}
            for p in self.folder.glob("*.json"):
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                    datetime.fromisoformat(d["start"])
                    viewers(d)
                    if ID.fullmatch(p.stem) and d["id"] == p.stem:
                        self.index[p.stem] = d
                except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
                    print(f"[service log] {p.name} can't be read", file=sys.stderr)
        return self.index

    def _load(self, ident):
        with self.lock:
            return self._all().get(ident)

    def local(self):
        """Every service on this Mac, newest first."""
        with self.lock:
            return sorted(self._all().values(), key=lambda s: s["start"], reverse=True)

    def captions(self, ident):
        records = []
        try:
            with open(self._path(ident, True), encoding="utf-8") as f:
                for line in f:
                    try:
                        records.append(json.loads(line))
                    except ValueError:
                        pass  # cut off by a crash
        except FileNotFoundError:
            pass
        return read_captions(records)

    # ---- which service this is --------------------------------------------------------
    def _scheduled(self):
        """The service the schedule is running, or None."""
        app, now = self.app, datetime.fromtimestamp(self.clock())
        if not app.scheduler.expected():
            return None
        event = app.planning.current_event()
        if event:
            before, after = app.planning._padding()
            a, b = planning.local(event["start"]), planning.local(event["end"])
            if a - before <= now < b + after:
                return {"id": f"{a:%Y%m%d-%H%M}", "title": event.get("title") or event["name"],
                        "series": event.get("series") or "", "start": zoned(a), "end": zoned(b)}
        window = app.scheduler.info()["window"]
        if not window:
            return None
        a = datetime.fromisoformat(window[0])
        # no end: for a weekly time everything captioned counts
        return {"id": f"{a:%Y%m%d-%H%M}", "title": f"{a:%A} service", "series": "", "start": zoned(a), "end": ""}

    def _open(self):
        """Makes `cur` the service going on now, ending the one before it."""
        found = self._scheduled()
        if found is None:
            by_hand_now = bool(self.app.scheduler.by_hand)
            if self.cur and not (self.cur["scheduled"] and by_hand_now):
                return
            now = datetime.fromtimestamp(self.clock())
            found = {"id": f"{now:%Y%m%d-%H%M%S}", "title": "Live Captions", "series": "", "start": zoned(now),
                     "end": "", "scheduled": False}
        if self.cur and self.cur["id"] == found["id"]:
            return
        self._finish()
        d = self.app.s.d
        old = self._load(found["id"])  # the app was closed in the middle of it
        self.folder.mkdir(parents=True, exist_ok=True)
        self.file = open(self._path(found["id"], True), "a", encoding="utf-8")
        self.cur = {"began": stamp(self.clock()), "minutes": [], "lines": 0, "rev": 0, "scheduled": True,
                    **(old or {}), **found, "campus": d.get("campus_name") or "", "ended": "", "seen": False}
        self._note_vocabulary()
        self._note_settings()
        self._save(self.cur)

    def _note_vocabulary(self):
        """
        What the speech model was given to spell right: the people picked from Planning Center, the words
        for the date and the general vocabulary. A name or word taken off during the service stays listed.
        """
        app, had = self.app, self.cur.get("vocab") or {}
        event = app.planning.current_event()
        people = app.planning._chosen(event, planning.time_key(event)) if event else []
        self.cur["vocab"] = {
            "names": words.unique([*had.get("names", []), *(p["name"] for p in people)]),
            "words": words.unique([*had.get("words", []), *app.words.words(words.day_key(app.words.today()))]),
            "general": str(app.s.d.get("prompt") or "")}

    def _note_settings(self):
        """The settings the service began with, and each change after that with its time. True for a change."""
        now = self.app.settings_for_log()
        kept = self.cur.setdefault("settings", {"start": now, "changes": []})
        was = dict(kept["start"])
        for c in kept["changes"]:
            was.update(c["set"])
        new = {k: v for k, v in now.items() if k not in was or was[k] != v}
        if new:
            kept["changes"].append({"t": self.clock(), "set": json.loads(json.dumps(new))})
        return bool(new)

    def _finish(self):
        """The service is over (or another has begun)."""
        if self.cur is None:
            return
        self._close_minute()
        done, self.cur, self.off_since = self.cur, None, None
        self.file.close()
        self.file = None
        if not done["scheduled"] and not done["lines"]:  # started and stopped with nothing said
            self._all().pop(done["id"], None)
            self._path(done["id"]).unlink(missing_ok=True)
            self._path(done["id"], True).unlink(missing_ok=True)
            return
        done["ended"] = stamp(self.clock())
        self._save(done)
        self.wake.set()  # send it

    # ---- captions and viewers ------------------------------------------------------------
    def record(self, rec):
        """One caption, translation or filtered-out text. A full disk must not stop captions."""
        with self.lock:
            try:
                if self.cur is None:
                    if self.app.engine.state != "running":
                        return  # a translation that came after the service was finished
                    self._open()
                self.file.write(json.dumps(rec, ensure_ascii=False) + "\n")
                self.file.flush()
                if rec.get("type") == "final":
                    self.cur["lines"] += 1
            except Exception as e:  # noqa: BLE001
                self._complain(e)

    def _complain(self, e):
        if not self.complained:
            self.complained = True
            print(f"[service log] {type(e).__name__}: {e}", file=sys.stderr)

    def _close_minute(self):
        if self.samples:
            all_, es = [n for n, _ in self.samples], [s for _, s in self.samples if s is not None]
            row = [self.minute, round(sum(all_) / len(all_), 2), max(all_),
                   round(sum(es) / len(es), 2) if es else None]
            self.cur["minutes"].append(row)
        self.samples = []

    def tick(self):
        with self.lock:
            app, now = self.app, self.clock()
            state = app.engine.state
            if state == "running":
                self.off_since = None
                self._open()
                changed = self._note_settings()
                minute = int(now // 60)
                if minute == self.minute:
                    if changed:
                        self._save(self.cur)
                else:
                    self._close_minute()
                    self.minute = minute
                    self._note_vocabulary()
                    self._save(self.cur)
                # while the public link is down its phones can't be counted, so nothing is
                if app.s.d["publish"] and (app.relay is None or app.relay.status == "connected"):
                    self.samples.append((app.pub_hub.count(), app.pub_hub.count_es()))
            elif self.cur is not None and state != "loading":
                if self.off_since is None:
                    self.off_since = now
                # the schedule may be about to start captions again
                if now - self.off_since >= GRACE and not app.scheduler.expected():
                    self._finish()

    def tidy(self):
        """At the start: finishes services a crash cut short, and splits up the old single log, once."""
        with self.lock:
            for s in self.local():
                if not s.get("ended") and not (self.cur and self.cur["id"] == s["id"]):
                    path = self._path(s["id"], True)
                    s["ended"] = stamp(path.stat().st_mtime) if path.exists() else s["start"]
                    if path.exists():
                        with open(path, encoding="utf-8") as f:
                            s["lines"] = sum('"type": "final"' in x for x in f)
                    self._save(s)
        old, done = self.data / "transcript.jsonl", self.folder / "earlier-done"
        if not done.exists():
            if old.is_file():
                self.split_old(old)
            self.folder.mkdir(parents=True, exist_ok=True)
            done.touch()

    def split_old(self, path):
        """The log kept before there was one for each service. The file itself is left alone."""
        group, last = [], None

        def keep():
            finals = [r for r in group if r.get("type") == "final"]
            if len(finals) < 3:
                return
            a, b = finals[0]["t"], finals[-1]["t"]
            ident = f"{datetime.fromtimestamp(a):%Y%m%d-%H%M%S}"
            with self.lock:
                if self._load(ident):
                    return
                self.folder.mkdir(parents=True, exist_ok=True)
                self._path(ident, True).write_text(
                    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in group), encoding="utf-8")
                self._save({"id": ident, "title": "Earlier captions", "series": "", "start": stamp(a), "end": "",
                            "began": stamp(a), "ended": stamp(b), "scheduled": False, "earlier": True, "seen": True,
                            "campus": self.app.s.d.get("campus_name") or "", "minutes": [], "lines": len(finals)})

        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    r = json.loads(line)
                    t = float(r["t"])
                except (ValueError, KeyError, TypeError):
                    continue
                if last is not None and t - last > OLD_GAP:
                    keep()
                    group = []
                group.append(r)
                last = t
        keep()

    # ---- offering a finished service ---------------------------------------------------------
    def notice(self):
        """Services that ended lately and were neither downloaded nor put away."""
        with self.lock:
            newest = datetime.fromtimestamp(self.clock()).astimezone() - NOTICE_FOR
            return [{"id": s["id"], "title": s["title"], "start": s["start"], **viewers(s)} for s in self.local()
                    if s.get("ended") and not s.get("seen") and s.get("lines")
                    and datetime.fromisoformat(s["ended"]) > newest][:4]

    def put_away(self, idents):
        with self.lock:
            for i in idents:
                s = self._load(i)
                if s and s.get("ended") and not s.get("seen"):
                    s["seen"] = True
                    self._save(s, news=False)

    # ---- to this campus's relay --------------------------------------------------------------
    def _relay(self):
        try:
            cfg = json.loads((self.data / "relay.json").read_text(encoding="utf-8"))
            return str(cfg["url"]).rstrip("/"), str(cfg["token"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def send(self):
        """Sends finished services the relay does not have. The old log stays on this Mac."""
        cfg = self._relay()
        if cfg is None:
            self.problem = ""
            return False
        url, token = cfg

        def ask(body=None):
            req = urllib.request.Request(url + "/services", data=body, headers={
                "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
            with self.opener(req, timeout=60) as resp:
                return json.loads(resp.read(1 << 22).decode("utf-8"))

        try:
            if self.asked != url:
                self.sent = dict(ask()["services"])
                self.asked = url
            for s in self.local():
                if not s.get("ended") or s.get("earlier") or self.sent.get(s["id"]) == s.get("rev"):
                    continue
                lines = self.captions(s["id"])
                body = json.dumps({"summary": s, "captions": lines}, ensure_ascii=False).encode("utf-8")
                if len(body) > MAX_SEND:  # captions left on for days: the numbers still go
                    body = json.dumps({"summary": {**s, "too_long": True}, "captions": []}).encode("utf-8")
                ask(body)
                self.sent[s["id"]] = s["rev"]
        except urllib.error.HTTPError as e:
            self.asked = ""
            self.problem = ("The server doesn't keep service logs yet: it needs Set up this campus once."
                            if e.code == 404 else f"The server didn't take the service log ({e.code}).")
            return False
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.asked = ""
            self.problem = "Couldn't reach the server. Service logs are kept here and sent later."
            return False
        self.problem = ""
        return True

    def one(self, ident):
        """(summary, caption lines, campus name) of one service."""
        s = self._load(ident) if ID.fullmatch(ident) else None
        if s is None:
            raise ValueError("There is no such service.")
        return s, self.captions(ident), str(s.get("campus") or "")

    def view(self, days=28):
        """The past services on this Mac, newest first."""
        on = self.app.engine.state in ("running", "loading")  # once stopped it is past, though it may go on
        since = datetime.fromtimestamp(self.clock()).astimezone() - timedelta(days=days or 36500)
        return {"services": [
            {"id": s["id"], "title": str(s.get("title") or ""), "start": s["start"], "live": on and not s.get("ended"),
             "scheduled": bool(s.get("scheduled")), "earlier": bool(s.get("earlier")), **viewers(s)}
            for s in self.local() if datetime.fromisoformat(s["start"]) > since]}

    # ---- in the background -------------------------------------------------------------------------
    def _loop(self, work, every, wake):
        while not self._quit.is_set():
            try:
                work()
            except Exception as e:  # noqa: BLE001  (the thread must survive)
                print(f"[service log] {type(e).__name__}: {e}", file=sys.stderr)
            wake.wait(every)
            if wake is self.wake:
                wake.clear()

    def start_thread(self):
        def sending():
            self.tidy()
            self._loop(self.send, SEND_EVERY, self.wake)

        threading.Thread(target=self._loop, args=(self.tick, SAMPLE_EVERY, self._quit), daemon=True).start()
        threading.Thread(target=sending, daemon=True).start()

    def close(self):
        """For quitting: the service is finished now, and sent the next time the app opens."""
        self._quit.set()
        with self.lock:
            self._finish()
        self.wake.set()


def files_kept(folder):
    """The caption files, oldest first (for bench_translate.py)."""
    files = sorted((Path(folder) / FOLDER).glob("*.captions.jsonl"))
    old = Path(folder) / "transcript.jsonl"
    return files or ([old] if old.exists() else [])
