"""
Words for one weekend (or one other day): quoted authors, names and places a particular message needs.

They are added to the speech model's hint on that date only. One Mac sends its list to the server over
SSH, and every campus fetches it from its own relay with its campus key. What a campus adds or removes
is kept apart, on that Mac, so it stays when the shared list is sent again.

A Saturday and the Sunday after it are one weekend, kept under the Sunday's date.
"""
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import live
import paths

FILE = "words.json"  # in the Mac's data folder
SERVER_FILE = "/opt/captions/words.json"
MAX_WORDS, MAX_LENGTH, MAX_DAYS = 40, 60, 60
KEEP = timedelta(days=14)  # past dates are dropped after this
PROMPT_LIMIT = 223  # tokens of hint the speech model reads; anything before that is cut off
FETCH_EVERY, APPLY_EVERY = 300.0, 30.0


def day_key(day):
    """"2026-12-19" (a Saturday) -> "2026-12-20"; other days are themselves."""
    d = date.fromisoformat(day) if isinstance(day, str) else day
    return (d + timedelta(days=1) if d.weekday() == 5 else d).isoformat()


def label(key):
    d = date.fromisoformat(key)
    if d.weekday() != 6:
        return f"{d:%A, %B} {d.day}"
    s = d - timedelta(days=1)
    return f"Weekend of {s:%B} {s.day}–{d.day}" if s.month == d.month else f"Weekend of {s:%B} {s.day} – {d:%B} {d.day}"


def split(text):
    """What was typed or pasted, as separate words: commas and new lines divide them."""
    out = []
    for part in str(text).replace("\n", ",").replace(";", ",").split(","):
        word = " ".join("".join(c for c in part if c.isprintable() or c.isspace()).split())[:MAX_LENGTH]
        if word:
            out.append(word)
    return out


def unique(words):
    seen, out = set(), []
    for w in words:
        if w.casefold() not in seen:
            seen.add(w.casefold())
            out.append(w)
    return out[:MAX_WORDS]


def without(words, others):
    drop = {w.casefold() for w in others}
    return [w for w in words if w.casefold() not in drop]


def clean_days(value, today):
    """{date: [words]} from a file or the server, with anything wrong or long past left out."""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            try:
                old = date.fromisoformat(k) < today - KEEP
            except (TypeError, ValueError):
                continue
            if not old and isinstance(v, list):
                words = unique(w for item in v if isinstance(item, str) for w in split(item))
                if words:
                    out[k] = words
    return dict(sorted(out.items())[:MAX_DAYS])


def count_tokens(text):
    """How much of the speech model's hint the text takes up."""
    if not text:
        return 0
    try:
        from mlx_whisper.tokenizer import get_tokenizer

        return len(get_tokenizer(multilingual=True).encoding.encode(" " + text))
    except Exception:  # noqa: BLE001  (not on a Mac: a careful estimate)
        return int(len(text) / 3.5) + 1


def sentence(words):
    return f"This week: {', '.join(words)}." if words else ""


class Words:
    def __init__(self, settings, folder, today=date.today, opener=urllib.request.urlopen,
                 run=subprocess.run, count=count_tokens):
        self.s, self.folder, self.today, self.opener, self.run = settings, Path(folder), today, opener, run
        self.count = count
        self.lock = threading.RLock()
        self.made, self.shared, self.added, self.removed = "", {}, {}, {}
        self.message = ""  # how the last fetch went
        self.wake, self._quit = threading.Event(), threading.Event()
        try:
            d = json.loads((self.folder / FILE).read_text(encoding="utf-8"))
            self.made = str(d.get("made") or "")
            self.shared, self.added, self.removed = (clean_days(d.get(k), today()) for k in ("shared", "added", "removed"))
        except (OSError, ValueError, AttributeError):
            pass
        self.apply()

    # ---- what is in force ------------------------------------------------------
    def words(self, key):
        with self.lock:
            return unique(without(self.shared.get(key, []), self.removed.get(key, [])) + self.added.get(key, []))

    def apply(self):
        """Puts today's words in the hint."""
        self.s.d["week_words"] = sentence(self.words(day_key(self.today())))

    def _save(self):
        tmp = self.folder / (FILE + ".tmp")
        tmp.write_text(json.dumps({"made": self.made, "shared": self.shared, "added": self.added,
                                   "removed": self.removed}, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.folder / FILE)
        self.apply()

    # ---- changing this Mac's list ------------------------------------------------
    @staticmethod
    def _put(where, key, words):
        if words:
            where[key] = words
        else:
            where.pop(key, None)

    def add(self, key, text):
        new = split(text)
        if not new:
            raise ValueError("Type a name or word first.")
        with self.lock:
            if len(unique(self.words(key) + new)) < len({w.casefold() for w in self.words(key) + new}):
                raise ValueError(f"A date can have up to {MAX_WORDS} words.")
            self._put(self.removed, key, without(self.removed.get(key, []), new))
            self._put(self.added, key, unique(self.added.get(key, []) + without(new, self.shared.get(key, []))))
            self._save()

    def remove(self, key, word):
        with self.lock:
            self._put(self.added, key, without(self.added.get(key, []), [word]))
            if without(self.shared.get(key, []), [word]) != self.shared.get(key, []):
                self._put(self.removed, key, unique(self.removed.get(key, []) + [word]))
            self._save()

    # ---- the server ----------------------------------------------------------------
    def _take(self, made, days):
        with self.lock:
            self.made, self.shared = made, days
            self._save()

    def fetch(self):
        """The shared list from this campus's relay. On any failure the saved one is kept."""
        try:
            cfg = json.loads((self.folder / "relay.json").read_text(encoding="utf-8"))
            url, token = str(cfg["url"]).rstrip("/"), str(cfg["token"])
        except (OSError, ValueError, KeyError, TypeError):
            self.message = ""
            return False
        req = urllib.request.Request(url + "/words", headers={"Authorization": f"Bearer {token}"})
        try:
            with self.opener(req, timeout=15) as resp:
                got = json.loads(resp.read(1 << 20).decode("utf-8"))
            made, days = str(got.get("made") or ""), got.get("days") or {}
        except urllib.error.HTTPError as e:
            self.message = ("The server doesn't share words yet. On the Campuses page, use Set up this campus once."
                            if e.code == 404 else f"The server didn't give the shared words ({e.code}).")
            return False
        except (OSError, ValueError, AttributeError):
            self.message = "Couldn't reach the server for shared words. The last ones are still used."
            return False
        self.message = ""
        if made and made >= self.made:  # never go back to an older list
            self._take(made, clean_days(days, self.today()))
        return True

    def send(self, host, key, now=datetime.now):
        """Makes this Mac's list for one date the shared one. Other dates on the server are kept."""
        def ssh(command, **kw):
            try:
                return self.run(["ssh", host, command], **kw)
            except (OSError, subprocess.TimeoutExpired) as e:
                raise ValueError(f"Couldn't reach the server: {e}") from None
            except RuntimeError as e:
                raise ValueError(str(e)) from None

        seen = ssh(f"cat {SERVER_FILE} 2>/dev/null || true", stdout=subprocess.PIPE).stdout
        try:
            days = clean_days(json.loads(seen)["days"], self.today()) if seen.strip() else {}
        except (ValueError, KeyError, TypeError):
            days = {}
        words = self.words(key)
        self._put(days, key, words)
        made = now().astimezone(timezone.utc).isoformat(timespec="seconds")
        text = json.dumps({"made": made, "days": days}, ensure_ascii=False)
        ssh(f"mkdir -p /opt/captions && cat > {SERVER_FILE}.tmp && chmod 644 {SERVER_FILE}.tmp "
            f"&& mv {SERVER_FILE}.tmp {SERVER_FILE}", input=text)
        with self.lock:  # what was sent is now the shared list; this date's own changes are part of it
            self.added.pop(key, None)
            self.removed.pop(key, None)
            self._take(made, days)

    # ---- what the page shows ----------------------------------------------------------
    def view(self, key):
        with self.lock:
            words, mine = self.words(key), {w.casefold() for w in self.added.get(key, [])}
            removed = [w for w in self.removed.get(key, [])
                       if without(self.shared.get(key, []), [w]) != self.shared.get(key, [])]
            unsent = words != self.shared.get(key, [])
        d = self.s.d
        used = (self.count(str(d.get("prompt") or "")) + self.count(str(d.get("prompt_names") or ""))
                + int(live.context_cap(d.get("context_lines")) * 1.4))  # what was just said also goes in the hint
        room = PROMPT_LIMIT - used - self.count(sentence(words))
        return {"date": key, "label": label(key), "today": key == day_key(self.today()),
                "words": [{"text": w, "here": w.casefold() in mine} for w in words], "removed": removed,
                "room": room, "unsent": unsent, "message": self.message,
                "dates": [{"date": k, "label": label(k)} for k in
                          sorted(k for k in {*self.shared, *self.added} if k >= day_key(self.today()))]}

    # ---- in the background ----------------------------------------------------------------
    def run_forever(self):
        since = FETCH_EVERY
        while not self._quit.is_set():
            try:
                if since >= FETCH_EVERY:
                    since = 0.0
                    self.fetch()
                self.apply()
            except Exception as e:  # noqa: BLE001  (the thread must survive)
                print(f"[words] {type(e).__name__}: {e}", file=sys.stderr)
            if self.wake.wait(APPLY_EVERY):
                self.wake.clear()
                since = FETCH_EVERY
            else:
                since += APPLY_EVERY

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def close(self):
        self._quit.set()
        self.wake.set()
