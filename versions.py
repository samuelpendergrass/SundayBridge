"""
Settings versions: numbered, dated saves of the settings on the server, each with a comment (Settings, Compare settings).

A Mac compares its own settings with a version one by one, then either saves some of them as the next version or
takes some of the version's. Nothing changes on a Mac until someone asks for it there. What belongs to a room or a
campus is not compared (STAYS).

On the server each version is one file, N.json, written over SSH and never changed again. A campus Mac reads them from
its own relay with its campus key; a relay from before this has no such page, so a Mac with the server's SSH key then
reads them over SSH.
"""
import json
import re
import subprocess
import threading
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SERVER_FOLDER = "/opt/captions/settings-versions"
UNDO = "settings-before-version.json"
KIND = "sundaybridge-settings-version"
KEEP = 50  # how many of the newest are offered; older ones stay on the server
MAX_NOTE = 200
MAX_READ = 16 * 1024 * 1024
MUSIC = ("band_auto", "band_gap_db", "band_min_level_db")  # changing one can change the others, so they go together

_models = {"whisper-large-v3-turbo": "Large v3 Turbo", "whisper-small-mlx": "Small", "whisper-base-mlx": "Base",
           "Qwen2.5-7B-Instruct-4bit": "Qwen 7B", "Qwen2.5-3B-Instruct-4bit": "Qwen 3B", "Qwen3-4B-4bit": "Qwen3 4B",
           "gemma-3-4b-it-4bit": "Gemma 3 4B", "Qwen3-1.7B-4bit": "Qwen3 1.7B", "gemma-3-1b-it-4bit": "Gemma 3 1B"}


def _model(v):
    name = str(v).split("/")[-1]
    return _models.get(name, name) or "Usual"


def _choice(**names):
    return lambda v: names.get(v, str(v))


def _unit(unit):
    return lambda v: f"{v:g} {unit}"


_number = "{:g}".format
_text = lambda v: str(v) or "Blank"
_switch = lambda v: "On" if v else "Off"
WORDS, LINES = "words", "lines"  # lists: shown as how many, and what is only on one side

# (heading, ((setting, its name on the Settings pages, how to show it), ...))
GROUPS = (
    ("Words", (
        ("prompt", "General vocabulary", WORDS), ("corrections", "Always correct", LINES),
        ("screen_rules", "Text cleanup", LINES), ("blocklist", "Ignore these phrases", LINES),
        ("translate_glossary", "Español glossary", LINES))),
    ("Speech model", (
        ("model", "Model", _model), ("language", "Spoken language", _choice(en="English", es="Español")),
        ("context_lines", "Lines of context", _number))),
    ("Sentence length", (
        ("max_utt", "Longest sentence before a forced cut", _unit("s")),
        ("band_max_utt", "Longest line while music plays under the speaker", _unit("s")),
        ("hangover", "Pause that ends a sentence", _unit("s")), ("preroll", "Lead-in kept before speech", _unit("s")),
        ("min_speech", "Minimum speech to trigger", _unit("s")), ("partial_every", "Live preview refresh", _unit("s")),
        ("cut_search", "Forced cut looks back for a pause", _unit("s")),
        ("cut_grace", "Wait past the limit for a real pause", _unit("s")))),
    ("Español translation", (
        ("translate", "Translator", _choice(off="Off", marian="Marian", llm="LLM")),
        ("translate_model", "Translation model", _model),
        ("translate_style", "Español style", _choice(standard="Standard", conversational="Conversational")),
        ("translate_context", "Lines of context for Español", _number),
        ("translate_group", "Retranslate the whole sentence when a line continues", _switch),
        ("english_first", "English first", _switch))),
    ("Phone page", (
        ("title", "Title", _text), ("pause_label", "Message while captions are off", _text),
        ("row_words", "English row length", _unit("words")), ("early_rows", "Show English rows sooner", _switch),
        ("show_guess", "Show guessed words on English phones", _switch),
        ("show_guess_es", "Show “…” on Español phones", _switch),
        ("spanish_breaks", "Español line breaks",
         _choice(natural="Natural", chunks="Match English chunks", rows="Match English rows")),
        ("phone_header", "Phone view logo/title", _choice(logo="Full logo", submark="Submark")),
        ("logo_size", "Logo height", _unit("px")), ("logo_plate", "White background behind the logo", _switch),
        ("accent_style", "Accent", _choice(gradient="Gradient", custom="Custom color")),
        ("accent", "Accent color", _text), ("background", "Background", _choice(gradient="Gradient", plain="Plain")))),
    ("Music and voice", (
        ("band_auto", "Music: auto detection", _switch), ("band_gap_db", "Music sensitivity", lambda v: f"{30 - v:g}"),
        ("band_min_level_db", "Music needs the line to be louder than", _unit("dB")),
        ("vad_mode", "Speech detector", _choice(energy="Loudness only", neural="Loudness + voice")),
        ("vad_threshold", "Voice threshold", _number))),
    ("Filters", (
        ("silent_text", "Drop short text that has no sound under it", _switch),
        ("added_words", "Remove words added over silence", _switch),
        ("band_filter", "Over music, keep only text the model is sure of", _switch),
        ("band_min_logprob", "Over music, drop text with confidence below", _number),
        ("mute_censored", "Mute censored words", _switch),
        ("drop_annotations", "Hide sound descriptions like [Music] and ♪", _switch),
        ("max_no_speech", "Not speech: drop above", _number), ("min_logprob", "Low confidence: drop below", _number),
        ("max_compression", "Repetitive text: drop above", _number),
        ("min_words", "Ignore results shorter than", _unit("words")))),
    ("Planning Center times", (("pco_before", "Start early", _unit("min")), ("pco_after", "Stop late", _unit("min")))),
)
ROWS = {key: (name, show) for _, rows in GROUPS for key, name, show in rows}
# Every other setting an operator can change. A new one must go in GROUPS or here (test_versions.py checks).
STAYS = frozenset((
    "source", "device", "channels", "file", "file_start", "file_speed", "threshold_db", "paused", "schedule_on", "schedule",
    "pco_client_id", "lyrics_on", "lyrics_host", "lyrics_track", "lyrics_track_es", "church_name", "campus_name", "publish",
    "banner"))


# ---- on the server (relay.py) -------------------------------------------------------------------
def read_folder(folder):
    """The newest versions, oldest first. One that can't be read is left out."""
    out = []
    files = [f for f in Path(folder).glob("*.json") if f.stem.isdecimal()]
    for f in sorted(files, key=lambda f: int(f.stem))[-KEEP:]:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def usable(found):
    """[version] from what the server sent, oldest first."""
    out = {}
    for v in found if isinstance(found, list) else ():
        if isinstance(v, dict) and v.get("kind") == KIND and isinstance(v.get("settings"), dict):
            n = v.get("n")
            if type(n) is int and n > 0:
                out[n] = v
    return [out[n] for n in sorted(out)]


# ---- lists --------------------------------------------------------------------------------------
def items(text, show):
    parts = re.split(r"[,;:\n]|\.\s|\.$" if show == WORDS else r"\n", str(text))
    return [p.strip() for p in parts if p.strip()]


def count(text, show):
    n = len(items(text, show))
    what = "entry" if show == WORDS else "line"
    return "Blank" if not n else f"1 {what}" if n == 1 else f"{n} {'entries' if show == WORDS else 'lines'}"


def only(text, other, show, most=8):
    """What this list has and the other has not, in words."""
    there = {x.casefold() for x in items(other, show)}
    here = [x for x in items(text, show) if x.casefold() not in there]
    if not here:
        return ""
    more = f" and {len(here) - most} more" if len(here) > most else ""
    return "Only here: " + ", ".join(here[:most]) + more


class Versions:
    def __init__(self, app, folder, clean, opener=urllib.request.urlopen, run=subprocess.run):
        self.app, self.folder, self.clean = app, Path(folder), clean
        self.opener, self.run = opener, run
        self.lock = threading.RLock()
        self.found = []

    # ---- the server ------------------------------------------------------------
    def _ssh(self, host, command, **kw):
        try:
            return self.run(["ssh", host, command], stdout=subprocess.PIPE, **kw).stdout or ""
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValueError(f"Couldn't reach the server: {e}") from None
        except RuntimeError as e:
            raise ValueError(str(e)) from None

    def _from_relay(self):
        cfg = json.loads((self.folder / "relay.json").read_text(encoding="utf-8"))
        req = urllib.request.Request(str(cfg["url"]).rstrip("/") + "/settings-versions",
                                     headers={"Authorization": f"Bearer {cfg['token']}"})
        with self.opener(req, timeout=30) as resp:
            return json.loads(resp.read(MAX_READ).decode("utf-8"))["versions"]

    def _from_ssh(self, host):
        text = self._ssh(host, f"cd {SERVER_FOLDER} 2>/dev/null || exit 0; "
                         f"for f in $(ls | grep -E '^[0-9]+[.]json$' | sort -n | tail -n {KEEP}); do cat \"$f\"; echo; done")
        out = []
        for line in text.splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def fetch(self, host):
        """Reads the versions again. host: the server, "" on a Mac that has no SSH key for it."""
        try:
            found = self._from_relay()
        except (OSError, ValueError, KeyError, TypeError) as e:  # HTTPError is an OSError
            if host:
                found = self._from_ssh(host)
            elif isinstance(e, FileNotFoundError):
                raise ValueError("This Mac isn't connected to the server yet. Use Set up this campus on the Campuses page.") from None
            elif getattr(e, "code", None) == 404:
                raise ValueError("The server doesn't keep settings versions yet. On the Campuses page, use Set up this "
                                 "campus once, outside service times.") from None
            else:
                raise ValueError("Couldn't reach the server for the settings versions.") from None
        with self.lock:
            self.found = usable(found)

    # ---- comparing -------------------------------------------------------------
    def _pick(self, n):
        for v in self.found:
            if v["n"] == n:
                return v
        raise ValueError(f"Version {n} isn't on the server. Refresh the list.")

    def _value(self, version, key):
        """(there is one this app can use, the value)"""
        if key not in version["settings"]:
            return False, None
        try:
            return True, self.clean(key, version["settings"][key])
        except (ValueError, TypeError):  # a choice from a newer app
            return False, None

    def _row(self, key, version):
        name, show = ROWS[key]
        mine, row = self.app.s.d[key], {"key": key, "name": ROWS[key][0]}
        listed = show in (WORDS, LINES)
        say = (lambda v: count(v, show)) if listed else show
        row.update(mine=say(mine), theirs="", mine_note="", theirs_note="", differs=False, usable=False)
        if version is None:
            return row
        ok, theirs = self._value(version, key)
        if not ok:
            newer = key in version["settings"]
            row.update(theirs="Update needed" if newer else "Not in this version", differs=True)
            return row
        same = items(mine, show) == items(theirs, show) if listed else self.clean(key, mine) == theirs
        row.update(theirs=say(theirs), usable=True, differs=not same)
        if listed and not same:
            row.update(mine_note=only(mine, theirs, show), theirs_note=only(theirs, mine, show))
            if not row["mine_note"] and not row["theirs_note"]:
                row["mine_note"] = "Same entries, in another order or capitals"
        return row

    def view(self, n=None):
        """This Mac beside version n, or beside the newest."""
        with self.lock:
            version = self._pick(n) if n else self.found[-1] if self.found else None
            heads = [{"n": v["n"], "made": str(v.get("made") or ""), "from": str(v.get("from") or "")[:80],
                      "note": str(v.get("note") or "")[:MAX_NOTE]} for v in reversed(self.found)]
        unknown = sorted(set(version["settings"]) - set(ROWS)) if version else []
        return {"versions": heads, "n": version["n"] if version else 0, "unknown": len(unknown),
                "groups": [{"name": g, "rows": [self._row(key, version) for key, _, _ in rows]} for g, rows in GROUPS],
                "undo": self.undo_info()}

    # ---- saving a version --------------------------------------------------------
    @staticmethod
    def _keys(keys):
        if not isinstance(keys, list) or not keys or any(k not in ROWS for k in keys):
            raise ValueError("Tick at least one setting first.")
        return sorted({*keys, *(MUSIC if set(keys) & set(MUSIC) else ())})

    def save(self, host, base, keys, note, app_version, now=datetime.now):
        """The newest version with these settings from this Mac, as the next version. base: the one that was compared."""
        note = " ".join(str(note or "").split())[:MAX_NOTE]
        self.fetch(host)
        with self.lock:
            newest = self.found[-1] if self.found else None
        if (newest["n"] if newest else 0) != base:
            raise ValueError(f"Version {newest['n'] if newest else 0} is newer than the one you compared with. "
                             "Look over the differences again, then save.")
        d = self.app.s.d
        # the first version holds everything; settings only a newer app knows are carried along as they are
        settings = {**newest["settings"], **{k: d[k] for k in self._keys(keys)}} if newest else {k: d[k] for k in ROWS}
        n = base + 1
        data = {"kind": KIND, "n": n, "made": now().astimezone(timezone.utc).isoformat(timespec="seconds"),
                "from": str(d.get("campus_name") or ""), "note": note, "app": app_version, "settings": settings}
        # ln refuses when the number was taken in the meantime, so two Macs can't write over each other
        said = self._ssh(host, f"umask 022; cd /opt/captions && mkdir -p {SERVER_FOLDER} && cd {SERVER_FOLDER} && "
                         f"t=$(mktemp ./.new.XXXXXX) && cat > \"$t\" && chmod 644 \"$t\" && "
                         f"if ln \"$t\" {n}.json 2>/dev/null; then echo saved; else echo taken; fi; rm -f \"$t\"",
                         input=json.dumps(data, ensure_ascii=False))
        if said.strip() != "saved":
            raise ValueError(f"Version {n} wasn't saved. Another Mac may have just saved one. Refresh and look again.")
        with self.lock:
            self.found = [*self.found, data]
        return n

    # ---- using a version on this Mac -----------------------------------------------
    def _free(self):
        e = self.app.engine
        if e.thread is not None and e.thread.is_alive() and e.transcribing:
            raise ValueError("Captions are live on this Mac. Do this outside a service.")

    def _change(self, values):
        self.app.engine.after_settings(self.app.s.update(values))

    def use(self, n, keys):
        self._free()
        with self.lock:
            version = self._pick(n)
        keys, values = self._keys(keys), {}
        for key in keys:
            ok, value = self._value(version, key)
            if ok:
                values[key] = value
            elif key not in MUSIC:
                raise ValueError(f"{ROWS[key][0]} can't be taken from version {n} on this app.")
        before = {k: self.app.s.d[k] for k in values}
        changed = sum(before[k] != v for k, v in values.items())
        tmp = self.folder / (UNDO + ".tmp")  # first, so that it can be undone whatever happens next
        tmp.write_text(json.dumps({"n": n, "changed": changed, "before": before}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.folder / UNDO)
        self._change(values)
        return changed

    def _undo(self):
        try:
            d = json.loads((self.folder / UNDO).read_text(encoding="utf-8"))
            return d if isinstance(d["before"], dict) else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def undo_info(self):
        d = self._undo()
        return {"n": d.get("n"), "changed": d.get("changed")} if d else None

    def undo(self):
        self._free()
        d = self._undo()
        if d is None:
            raise ValueError("There is nothing to undo.")
        self._change({k: v for k, v in d["before"].items() if k in ROWS})
        (self.folder / UNDO).unlink(missing_ok=True)
