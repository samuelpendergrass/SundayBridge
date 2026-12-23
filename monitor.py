#!/usr/bin/env python3
"""
The website for every campus: the app's dashboard, schedule and past services, read only, from anywhere.

It runs on the relay server beside the campuses' relays (relay_host.py sets it up), at its own address. If it
stops, captions carry on. It reads each relay on this computer with a read-only key and can change nothing on
a Mac. The page itself is in monitor_page.py.

Sign-in is by Planning Center, which says who someone is and which church they belong to. Only people who were
added can get in, matched by their Planning Center id. The first owner signs in with the one-time link that the
setup prints. Kept in its own folder: who may sign in (people.json) and the sign-ins going on (sessions.json,
hashes only). Planning Center's keys are used once and never written down; the owner's permission to search for
people is held in memory, for as long as Planning Center allows it (two hours).

  MONITOR_URL=https://... PCO_CLIENT_ID=... PCO_CLIENT_SECRET=... MONITOR_TOKEN=... python3 monitor.py
"""
import argparse
import base64
import hashlib
import hmac
import html
import http.client
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import monitor_page
import pco
import planning
import server
import service_log

STAY = 30 * 86400     # signed in for this long after the last visit
LOGIN_FOR = 900       # seconds to finish signing in
FRESH = 2.0           # answers from the relays are shared between everyone looking
ROWS_FRESH = 30.0
MAX_BODY = 10_000
PEOPLE = f"https://{pco.HOST}/people/v2/people"
PERSON = re.compile(r"[A-Za-z0-9-]{1,64}")
SERVICE = re.compile(r"\d{8}-\d{4}(?:\d\d)?")

# ---- each Mac's settings, named as in the app -------------------------------------------------
_models = {"mlx-community/whisper-large-v3-turbo": "Large v3 Turbo", "mlx-community/whisper-small-mlx": "Small",
           "mlx-community/whisper-base-mlx": "Base", "mlx-community/Qwen2.5-7B-Instruct-4bit": "Qwen 7B",
           "mlx-community/Qwen2.5-3B-Instruct-4bit": "Qwen 3B", "mlx-community/Qwen3-4B-4bit": "Qwen3 4B",
           "mlx-community/gemma-3-4b-it-4bit": "Gemma 3 4B", "mlx-community/Qwen3-1.7B-4bit": "Qwen3 1.7B"}
_choice = lambda **names: lambda v: names.get(v, str(v))
_model = lambda v: _models.get(v, str(v).split("/")[-1]) if v else "Usual"
_unit = lambda unit: lambda v: f"{v:g} {unit}"
_switch = lambda v: "On" if v else "Off"
SETTINGS = (
    ("publish", "Publish to viewers", _switch), ("schedule_on", "Start and stop automatically", _switch),
    ("pco_before", "Start early", _unit("min")), ("pco_after", "Stop late", _unit("min")),
    ("lyrics_on", "Live lyrics", _switch),
    ("model", "Model", _model), ("language", "Spoken language", _choice(en="English", es="Español")),
    ("translate", "Translator", _choice(off="Off", marian="Marian", llm="LLM")),
    ("translate_model", "Translation model", _model),
    ("translate_style", "Español style", _choice(standard="Standard", conversational="Conversational")),
    ("translate_context", "Lines of context for Español", _unit("")),
    ("translate_group", "Retranslate the whole sentence", _switch), ("english_first", "English first", _switch),
    ("spanish_breaks", "Español line breaks",
     _choice(natural="Natural", chunks="Match English chunks", rows="Match English rows")),
    ("max_utt", "Longest sentence before a forced cut", _unit("s")),
    ("band_max_utt", "Longest line over music", _unit("s")), ("hangover", "Pause that ends a sentence", _unit("s")),
    ("partial_every", "Live preview refresh", _unit("s")), ("threshold_db", "Speech threshold", _unit("dBFS")),
    ("context_lines", "Lines of context", _unit("")),
    ("vad_mode", "Speech detector", _choice(energy="Loudness only", neural="Loudness + voice")),
    ("band_filter", "Over music, keep only sure text", _switch), ("mute_censored", "Mute censored words", _switch),
    ("row_words", "English row length", _unit("words")), ("early_rows", "Show English rows sooner", _switch),
    ("show_guess", "Show guessed words", _switch))


def settings_table(abouts):
    """[{"name", "cells"}] with a cell for each campus; "" where a Mac has not said."""
    rows = [{"name": "Version", "cells": [str((a or {}).get("version") or "") for a in abouts]}]
    for key, name, show in SETTINGS:
        cells = []
        for a in abouts:
            v = ((a or {}).get("settings") or {}).get(key)
            try:
                cells.append("" if v is None else show(v).strip())
            except (ValueError, TypeError):
                cells.append(str(v))
        rows.append({"name": name, "cells": cells})
    return rows


# ---- how a campus is doing, in the app's words --------------------------------------------------
def left(seconds):
    m = max(0, int(-(-seconds // 60)))
    return (f"{m // 60}:{m % 60:02d}" if m >= 60 else f"{m} min") + " left"


def day(t):
    return f"{t:%a, %b} {t.day}"


def campus_view(name, snap, t):
    """
    One campus as the dashboard shows it. kind: live, ready, loading, monitoring, problem, off (not connected,
    but nothing is due) or old (its relay is from before the website).
    """
    about, now = snap.get("about") or {}, snap.get("now") or {}
    zone = timezone(timedelta(seconds=float(now.get("offset") or 0))) if now else None
    local = lambda x: datetime.fromtimestamp(x, zone)
    out = {"id": name, "name": about.get("campus") or name.replace("-", " ").title(), "kind": "ready", "word": "Ready",
           "small": "", "title": "", "note": "", "help": "", "frac": 0, "connected": bool(snap.get("connected")),
           "version": about.get("version") or "", "viewers": 0, "viewers_es": 0, "lag": now.get("lag"),
           "lag_es": now.get("lag_es"), "two": bool(now.get("translate", True)), "error": ""}
    if "error" in snap:
        old = snap["error"] == "old"
        return {**out, "kind": "old" if old else "problem", "word": "", "title": "No information yet" if old else
                "The server can't reach this campus's link", "help": "On that campus's Mac, use Set up this campus once."
                if old else "Its part of the server isn't answering. Captions on phones may be affected."}
    window, due = now.get("window"), None
    # what should be going on, from the times the Mac sent while it was on
    for a, b in about.get("coming") or []:
        if a <= t < b:
            due = [a, b]
    if not snap["connected"]:
        # only phones on the public link are counted now
        out["viewers"], out["viewers_es"] = snap["viewers"], snap["viewers_es"]
        since = snap.get("seen")
        dropped = now.get("state") == "running" and since and t - since < 7200
        when = f" since {planning.clock(local(since))}" if since else ""
        if since and local(since).date() != local(t).date():
            when = f" since {day(local(since))}, {planning.clock(local(since))}"
        out["title"] = "Not connected" + when
        if due or dropped:
            return {**out, "kind": "problem", "word": "", "note": "Captions should be live" if due else "Captions were live",
                    "help": "Check that the Mac is on, that it has internet, and that the app is open. Captions may still be "
                            "running there, but phones can't get them."}
        return {**out, "kind": "off", "word": "Off", "note": "Nothing is scheduled right now" if about else
                "Not heard from since the server last restarted" if not since else ""}
    out["viewers"] = snap["viewers"] + int(now.get("viewers") or 0)
    if snap["viewers_es"] is not None:
        out["viewers_es"] = snap["viewers_es"] + int(now.get("viewers_es") or 0)
    if not now:  # an app from before the website
        return {**out, "kind": "live" if snap["live"] else "ready", "word": "Live" if snap["live"] else "Ready",
                "title": "Live Captions", "note": "Update SundayBridge on this Mac to see more."}
    state, clock_now = now["state"], now["t"] + max(0.0, t - (snap.get("seen") or t))
    out["title"] = now.get("title") or "Live Captions"
    if state == "running":
        off = now.get("paused")
        out.update(kind="live", word="Off" if off else "Live")
        if now.get("on") and window:
            a, b = window
            out["frac"], out["small"] = round(max(0.0, min(1.0, (clock_now - a) / (b - a))), 3), left(b - clock_now)
        hearing = {"music": "Hearing music · captions still on", "speech": "Hearing speech"}.get(
            now.get("sound"), "Hearing silence · captions still on")
        out["note"] = "Captions off" if off else "Showing lyrics · captions off" if now.get("lyrics") else hearing
    elif state in ("loading", "monitoring"):
        out.update(kind=state, word="Starting" if state == "loading" else "Monitor",
                   note="Loading the models…" if state == "loading" else "Captions off")
    elif now.get("error") or (now.get("on") and window and not now.get("held")):
        out.update(kind="problem", word="", error=now.get("error") or "", note=now.get("error") or "",
                   help="Captions should be running but are not. The app tries again by itself. If this stays, check the "
                        "app on that campus's Mac.")
    else:
        nxt = now.get("next")
        out["title"] = "No service right now"
        if now.get("on") and nxt:
            n = local(nxt[0])
            out.update(small=f"{n:%a} {planning.clock(n)}", note=f"Captions start on their own {day(n)} at {planning.clock(n)}")
        elif not now.get("on"):
            out["note"] = "The schedule is off"
        else:
            out["note"] = "Stopped by hand" if now.get("held") else "No times scheduled yet"
    return out


def plan_view(view, about):
    """The next service at a campus, for the Schedule page; None when its Mac has not said."""
    if not about:
        return None
    card = about.get("card") or {}
    art = str(card.get("art") or "")
    return {"id": view["id"], "campus": view["name"], "title": card.get("title") or card.get("name") or "",
            "series": card.get("series") or "", "date": card.get("date") or "", "times": card.get("times") or [],
            "art": art if art.startswith("https://") else "", "people": about.get("people") or [],
            "words": about.get("words") or [], "word_label": about.get("word_label") or "",
            "general": about.get("general") or "", "next": view["note"] if view["kind"] == "ready" else ""}


# ---- viewers ------------------------------------------------------------------------------------
def viewers_view(rows, campuses, weeks, only, today):
    """
    rows: every campus's services, each with "campus" (its id). Averages for each campus and combined, and the
    viewers in each week for the chart, for `only` one campus or for all.
    """
    monday = today - timedelta(days=today.weekday())
    first = monday - timedelta(weeks=weeks - 1)
    rows = [r for r in rows if r["campus"] in campuses and r.get("scheduled") and r.get("ended") and r["avg"] is not None
            and first <= service_log.week_of(r) <= monday]
    table = [{"id": c, "name": campuses[c], **service_log.averages([r for r in rows if r["campus"] == c], today)}
             for c in campuses]
    chart = {first + timedelta(weeks=i): [0.0, 0.0] for i in range(weeks)}
    for r in rows:
        if only in ("", r["campus"]):
            es = r["es"] or 0.0  # unknown where a relay was too old to say
            week = chart[service_log.week_of(r)]
            week[0] += max(0.0, r["avg"] - es)
            week[1] += es
    return {"table": [r for r in table if r["services"]], "combined": service_log.averages(rows, today),
            "weeks": [{"end": (w + timedelta(days=6)).isoformat(), "en": round(v[0], 1), "es": round(v[1], 1)}
                      for w, v in chart.items()]}


# ---- people and sign-ins --------------------------------------------------------------------------
def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Store:
    """people.json and sessions.json."""

    def __init__(self, folder, clock=time.time):
        self.folder, self.clock, self.lock = Path(folder), clock, threading.RLock()
        self.church = self._read("people.json", {"org": "", "people": {}, "claimed": []})
        self.sessions = self._read("sessions.json", {})
        self.search = {}  # session -> (Planning Center access, when it ends, {id: name} last found); never written

    def _read(self, name, empty):
        try:
            return json.loads((self.folder / name).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return empty
        # anything else stops the website: starting with nobody on the list would hide that it is broken

    def _write(self, name, what):
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.folder / (name + ".tmp")
        tmp.touch(mode=0o600)
        tmp.write_text(json.dumps(what, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.folder / name)

    def save_people(self):
        self._write("people.json", self.church)

    def begin(self, person):
        """A new sign-in; returns the browser's secret."""
        token, now = secrets.token_urlsafe(32), self.clock()
        with self.lock:
            self.sessions = {k: v for k, v in self.sessions.items() if v["until"] > now}
            self.sessions[digest(token)] = {"person": person, "until": now + STAY}
            self._write("sessions.json", self.sessions)
        return token

    def end(self, token):
        with self.lock:
            self.search.pop(digest(token), None)
            if self.sessions.pop(digest(token), None):
                self._write("sessions.json", self.sessions)

    def who(self, token):
        """(session, person id, person) of someone who may be here now, or None."""
        if not token:
            return None
        key, now = digest(token), self.clock()
        with self.lock:
            s = self.sessions.get(key)
            if not s or s["until"] < now:
                return None
            person = self.church["people"].get(s["person"])
            if person is None:  # removed
                return None
            if s["until"] - now < STAY - 86400:  # at most one write a day for each browser
                s["until"] = now + STAY
                self._write("sessions.json", self.sessions)
            return key, s["person"], person

    def remove(self, ident):
        with self.lock:
            self.church["people"].pop(ident, None)
            self.save_people()
            gone = [k for k, v in self.sessions.items() if v["person"] == ident]
            for k in gone:
                del self.sessions[k]
                self.search.pop(k, None)
            self._write("sessions.json", self.sessions)


class Refused(Exception):
    """Why someone can't sign in, for them to read."""


class Site:
    def __init__(self, url, client_id, client_secret, token, folder, campuses, claim=("", 0), clock=time.time,
                 opener=pco._open, demo=False):
        self.url = url.rstrip("/")
        self.secure = self.url.startswith("https://")
        self.client_id, self.client_secret, self.token = client_id, client_secret, token
        self.campuses_file, self.claim, self.clock, self.opener = Path(campuses), claim, clock, opener
        self.store = Store(folder, clock)
        self.demo = demo  # made-up campuses on this computer, without signing in (test_monitor.py)
        self.logins, self.lock = {}, threading.Lock()  # sign-ins under way: state -> what was asked
        self.kept, self.gates = {}, {}  # answers from the relays, for FRESH seconds
        self.pool = ThreadPoolExecutor(16)

    # ---- the relays ---------------------------------------------------------------
    def ports(self):
        """campus id -> port; read each time, as campuses come and go."""
        try:
            return dict(sorted(json.loads(self.campuses_file.read_text(encoding="utf-8")).items()))
        except (OSError, ValueError, AttributeError):
            return {}

    def connect(self, port, path, timeout=5):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        conn.request("GET", "/monitor/" + path, headers={"Authorization": f"Bearer {self.token}"})
        return conn, conn.getresponse()

    def ask(self, port, path):
        """The relay's answer, or {"error": "old" or "down"}."""
        try:
            conn, r = self.connect(port, path)
            try:
                data = r.read()
            finally:
                conn.close()
            if r.status == 200:
                return json.loads(data)
            return {"error": "old" if r.status == 404 else "down"}
        except (OSError, ValueError, http.client.HTTPException):
            return {"error": "down"}

    def every(self, path, fresh):
        """The same question to every campus at once, kept a moment for the next person who asks."""
        with self.lock:
            gate = self.gates.setdefault(path, threading.Lock())
        with gate:
            when, got = self.kept.get(path, (0.0, None))
            if got is None or time.monotonic() - when > fresh:
                ports = self.ports()
                got = dict(zip(ports, self.pool.map(lambda p: self.ask(p, path), ports.values())))
                self.kept[path] = (time.monotonic(), got)
            return got

    # ---- what the page shows ----------------------------------------------------------
    def state(self, who):
        t, person = self.clock(), who[2]
        snaps = self.every("state", FRESH)
        hidden = set(person.get("hidden") or [])
        views = [campus_view(n, s, t) for n, s in snaps.items()]
        abouts = [s.get("about") for s in snaps.values()]
        order = sorted(range(len(views)), key=lambda i: views[i]["name"].casefold())
        church = next((a["church"] for a in abouts if a and a.get("church")), "") or self.store.church.get("name", "")
        zone = next((s["now"]["offset"] for s in snaps.values() if s.get("now")), 0)
        return {"church": church, "me": person["name"], "owner": bool(person.get("owner")), "t": t, "offset": zone,
                "logo": any(s.get("logo") for s in snaps.values()),
                "campuses": [{**views[i], "hidden": views[i]["id"] in hidden} for i in order],
                "plans": [p for i in order if (p := plan_view(views[i], abouts[i]))],
                "settings": settings_table([abouts[i] for i in order])}

    def rows(self, who):
        """Every service at the campuses this person shows."""
        hidden = set(who[2].get("hidden") or [])
        return [{**r, "campus": c} for c, got in self.every("services", ROWS_FRESH).items() if c not in hidden
                for r in got.get("services") or []]

    def names(self, who):
        hidden = set(who[2].get("hidden") or [])
        found = {n: campus_view(n, s, self.clock())["name"] for n, s in self.every("state", FRESH).items() if n not in hidden}
        return dict(sorted(found.items(), key=lambda x: x[1].casefold()))

    def today(self):
        zone = next((s["now"]["offset"] for s in self.every("state", FRESH).values() if s.get("now")), 0)
        return datetime.fromtimestamp(self.clock(), timezone(timedelta(seconds=zone))).date()

    def services(self, who, days):
        first = self.today() - timedelta(days=days or 36500)
        rows = [r for r in self.rows(who) if datetime.fromisoformat(r["start"]).date() > first]
        return {"services": sorted(rows, key=lambda r: (r["start"], r["campus"]), reverse=True)}

    def service(self, campus, ident):
        """(summary, caption lines) of one past service, or None."""
        port = self.ports().get(campus)
        if port is None or not SERVICE.fullmatch(ident):
            return None
        got = self.ask(port, f"service/{ident}")
        return None if "error" in got else (got["summary"], got["captions"])

    def logo(self):
        """(bytes, kind) of the logo the Macs send, or None. It is on the public caption pages too."""
        for name, snap in self.every("state", FRESH).items():
            if snap.get("logo"):
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", self.ports()[name], timeout=5)
                    try:
                        conn.request("GET", "/logo")
                        r = conn.getresponse()
                        data = r.read()
                        if r.status == 200:
                            return data, r.headers.get("Content-Type", "application/octet-stream")
                    finally:
                        conn.close()
                except (OSError, KeyError, http.client.HTTPException):
                    pass
        return None

    # ---- signing in ----------------------------------------------------------------------
    @property
    def redirect(self):
        return self.url + "/callback"

    def login(self, claim="", session=""):
        """(Planning Center's address, the state its answer must bring back). session: an owner asking to search."""
        verifier, challenge = pco.pkce_pair()
        state, nonce, now = secrets.token_urlsafe(24), secrets.token_urlsafe(24), self.clock()
        with self.lock:
            self.logins = {k: v for k, v in self.logins.items() if now - v["t"] < LOGIN_FOR}
            while len(self.logins) >= 2000:
                self.logins.pop(next(iter(self.logins)))
            self.logins[state] = {"t": now, "verifier": verifier, "nonce": nonce, "claim": claim, "session": session}
        ask = {"client_id": self.client_id, "redirect_uri": self.redirect, "response_type": "code",
               "scope": "openid people" if session else "openid", "state": state, "nonce": nonce,
               "code_challenge": challenge, "code_challenge_method": "S256"}
        if not session:
            ask["prompt"] = "select_account"
        return pco.AUTHORIZE + "?" + urllib.parse.urlencode(ask), state

    def _token(self, code, verifier):
        fields = {"grant_type": "authorization_code", "code": code, "client_id": self.client_id,
                  "client_secret": self.client_secret, "redirect_uri": self.redirect, "code_verifier": verifier}
        req = urllib.request.Request(pco.TOKEN, method="POST", data=urllib.parse.urlencode(fields).encode(), headers={
            "User-Agent": pco.USER_AGENT, "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with self.opener(req) as resp:
                return json.loads(resp.read(1 << 20).decode())
        except urllib.error.HTTPError as e:
            print(f"[sign-in] Planning Center answered {e.code}", file=sys.stderr)
            raise Refused("Planning Center didn't accept the sign-in. Try again.") from None
        except (OSError, ValueError) as e:
            print(f"[sign-in] {type(e).__name__}: {e}", file=sys.stderr)
            raise Refused("Couldn't reach Planning Center. Try again in a minute.") from None

    def _identity(self, token, nonce):
        """
        Who Planning Center says this is. The token comes straight from Planning Center over a checked
        connection, never through the browser, so its signature is not looked at; everything else is.
        """
        try:
            body = token.split(".")[1]
            d = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
            aud = d["aud"] if isinstance(d["aud"], list) else [d["aud"]]
            good = (d["iss"].rstrip("/") == f"https://{pco.HOST}" and self.client_id in aud
                    and float(d["exp"]) > self.clock() - 60 and hmac.compare_digest(str(d["nonce"]), nonce))
            person, org = str(d["sub"]), str(d["organization_id"])
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            good = False
        if not good or not PERSON.fullmatch(person) or not PERSON.fullmatch(org):
            raise Refused("Planning Center's answer couldn't be checked. Try again.")
        return person, org, " ".join(str(d.get("name") or "").split())[:80], str(d.get("organization_name") or "")[:80]

    def finish(self, query, cookie, session=""):
        """
        Planning Center sent the browser back. Returns (new browser secret or "", where to go). `cookie` is the
        state this browser was given, so nobody can be signed in by a link someone else made.
        """
        state = query.get("state", "")
        with self.lock:
            asked = self.logins.pop(state, None) if hmac.compare_digest(state.encode(), cookie.encode()) else None
        if not state or not asked or self.clock() - asked["t"] > LOGIN_FOR:
            raise Refused("That sign-in took too long or wasn't started here. Try again.")
        if not query.get("code"):
            raise Refused("Planning Center didn't finish the sign-in. Try again.")
        got = self._token(query["code"], asked["verifier"])
        person, org, name, church = self._identity(got.get("id_token"), asked["nonce"])
        store, now = self.store, self.clock()
        with store.lock:
            book = store.church
            if asked["session"]:  # the owner, allowing the search
                who = store.who(session)
                if not who or who[0] != asked["session"] or who[1] != person or not who[2].get("owner"):
                    raise Refused("Use the same Planning Center account you signed in to this website with.")
                until = now + min(7200.0, float(got.get("expires_in") or 7200)) - 60
                store.search[who[0]] = (str(got["access_token"]), until, {})
                return "", "/#sign-ins"
            claimed = asked["claim"] and self._claim_ok(asked["claim"])
            if claimed and book["org"] in ("", org):
                book["claimed"] = [*book["claimed"], self.claim[0]][-20:]
                book["org"], book["name"] = org, church
                book["people"].setdefault(person, {"added": now, "hidden": []})["owner"] = True
            elif asked["claim"]:
                raise Refused("That link has been used or is too old. Run Set up the website again for a new one."
                              if not claimed else "That Planning Center account belongs to another church.")
            if org != book["org"] or person not in book["people"]:
                raise Refused(f"{name or 'This account'} hasn't been added to this website. Ask its owner to add you.")
            book["people"][person].update(name=name or book["people"][person].get("name") or "Someone", seen=now)
            store.save_people()
        if session:
            store.end(session)
        return store.begin(person), "/"

    def _claim_ok(self, code):
        want, until = self.claim
        return bool(want) and self.clock() < until and want not in self.store.church["claimed"] and hmac.compare_digest(
            digest(code), want)

    # ---- people, for the owner --------------------------------------------------------------
    def people(self, who):
        with self.store.lock:
            found = self.store.search.get(who[0])
            return {"people": sorted(({"id": i, "name": p["name"], "owner": bool(p.get("owner")), "me": i == who[1],
                                       "seen": p.get("seen")} for i, p in self.store.church["people"].items()),
                                     key=lambda p: (not p["owner"], p["name"].casefold())),
                    "can_search": bool(found and found[1] > self.clock())}

    def find(self, who, text):
        """People in Planning Center by name: only their name and id are read out and nothing is kept."""
        text = " ".join(text.split())[:60]
        access, until, _ = self.store.search.get(who[0], ("", 0, {}))
        if until <= self.clock():
            return {"can_search": False, "found": []}
        if len(text) < 2:
            return {"can_search": True, "found": []}
        req = urllib.request.Request(PEOPLE + "?" + urllib.parse.urlencode({"where[search_name]": text, "per_page": 20}), headers={
            "Authorization": f"Bearer {access}", "User-Agent": pco.USER_AGENT, "Accept": "application/json"})
        try:
            with self.opener(req) as resp:
                data = json.loads(resp.read(1 << 22).decode())["data"]
            found = {str(r["id"]): " ".join(str(r["attributes"].get("name") or "").split())[:80] for r in data}
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.store.search.pop(who[0], None)
                return {"can_search": False, "found": []}
            raise ValueError("Your Planning Center account can't look people up. It needs access to People."
                             if e.code == 403 else "Planning Center is busy. Try again in a minute.") from None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise ValueError("Couldn't reach Planning Center. Try again in a minute.") from None
        with self.store.lock:
            if who[0] in self.store.search:
                self.store.search[who[0]][2].update(found)
            have = self.store.church["people"]
            return {"can_search": True, "found": [{"id": i, "name": n, "added": i in have} for i, n in found.items() if n]}

    def change_people(self, who, body):
        act, ident, store = body.get("action"), str(body.get("id") or ""), self.store
        with store.lock:
            people = store.church["people"]
            if act == "add":
                name = store.search.get(who[0], ("", 0, {}))[2].get(ident)  # only someone just found
                if not name:
                    raise ValueError("Search for that person again, then add them.")
                people.setdefault(ident, {"name": name, "added": self.clock(), "hidden": []})
                store.save_people()
            elif act == "remove":
                if ident == who[1]:
                    raise ValueError("You can't remove yourself.")
                store.remove(ident)
            else:
                raise ValueError("unknown action")
        return self.people(who)

    def hide(self, who, body):
        """Hides a campus from this person, or shows it again. Nobody else is affected."""
        name = str(body.get("campus") or "")
        if name not in self.ports():
            raise ValueError("There is no such campus.")
        with self.store.lock:
            rest = [x for x in who[2].get("hidden") or [] if x != name]
            who[2]["hidden"] = rest + [name] if body.get("hidden") else rest
            self.store.save_people()
        return {"hidden": who[2]["hidden"]}


# ---- the web server ------------------------------------------------------------------------------------
GUARD = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}
PAGE = {**GUARD, "Content-Security-Policy":
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' https: data:; connect-src 'self'; "
        "frame-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"}
# the phone page is one file with its script inside; it may only be shown inside this website
PHONE = {**GUARD, "Content-Security-Policy":
         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; "
         "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"}


def make_handler(site):
    signed, started = ("__Host-monitor", "__Host-login") if site.secure else ("monitor", "login")

    def cookie(name, value, age):
        return f"{name}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}" + ("; Secure" if site.secure else "")

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60

        def log_message(self, *a):
            pass

        def end_headers(self):
            if site.secure:
                self.send_header("Strict-Transport-Security", "max-age=31536000")
            for c in getattr(self, "cookies", ()):
                self.send_header("Set-Cookie", c)
            self.cookies = []
            super().end_headers()

        def _cookie(self, name):
            try:
                found = SimpleCookie(self.headers.get("Cookie", "")).get(name)
            except CookieError:
                return ""
            return found.value if found else ""

        def _who(self):
            if site.demo:
                person = site.store.church["people"].setdefault("1", {"name": "Sam", "owner": True, "hidden": []})
                site.store.search.setdefault("demo", ("demo", site.clock() + 7200, {}))
                return "demo", "1", person
            return site.store.who(self._cookie(signed))

        def _go(self, where):
            server.send(self, 302, "", extra={**GUARD, "Location": where})

        def _json(self, what, code=200):
            server.send(self, code, json.dumps(what, ensure_ascii=False), "application/json; charset=utf-8", GUARD)

        def _missing(self):
            server.send(self, 404, "Not found", "text/plain", GUARD)

        def _door(self, why="", code=200):
            """The sign-in page."""
            server.send(self, code, monitor_page.door(html.escape(why)), extra=PAGE)

        def do_GET(self):
            self.cookies = []
            parts = urllib.parse.urlsplit(self.path)
            path, query = parts.path, dict(urllib.parse.parse_qsl(parts.query))
            try:
                if path == "/healthz":
                    server.send(self, 200, "ok", "text/plain")
                elif path in ("/app.js", "/app.css"):
                    text, kind = ((monitor_page.SCRIPT, "text/javascript") if path == "/app.js"
                                  else (monitor_page.STYLE, "text/css"))
                    server.send(self, 200, text, kind + "; charset=utf-8", {**GUARD, "Cache-Control": "no-cache"})
                elif path == "/logo":
                    self._logo()
                elif path in ("/login", "/claim"):
                    claim = query.get("code", "") if path == "/claim" else ""
                    if path == "/claim" and not site._claim_ok(claim):
                        return self._door("That link has been used or is too old. Run Set up the website again for a new one.", 403)
                    self._start(*site.login(claim=claim))
                elif path == "/callback":
                    self.cookies.append(cookie(started, "", 0))
                    try:
                        token, where = site.finish(query, self._cookie(started), self._cookie(signed))
                    except Refused as e:
                        return self._door(str(e), 403)
                    if token:
                        self.cookies.append(cookie(signed, token, STAY))
                    self._go(where)
                else:
                    who = self._who()
                    if path == "/":
                        return server.send(self, 200, monitor_page.HTML, extra=PAGE) if who else self._door()
                    if not who:
                        return self._json({"error": "Sign in again."}, 401)
                    self._inside(who, path, query)
            except OSError:
                self.close_connection = True

        def _logo(self):
            found = site.logo()
            if not found:
                return self._missing()
            server.send(self, 200, *found, {**GUARD, "Cache-Control": "public, max-age=600",
                                            "Content-Security-Policy": "sandbox"})

        def _start(self, url, state):
            self.cookies.append(cookie(started, state, LOGIN_FOR))
            self._go(url)

        def _inside(self, who, path, query):
            """Only for someone signed in."""
            live = re.fullmatch(r"/live/([a-z0-9-]{1,30})/(phone|phone-events|logo)", path)
            try:
                if path == "/api/state":
                    self._json(site.state(who))
                elif path == "/api/services":
                    self._json(site.services(who, max(0, min(36500, int(query.get("days") or 0)))))
                elif path == "/api/viewers":
                    self._json(viewers_view(site.rows(who), site.names(who), 4 if query.get("weeks") == "4" else 12,
                                            query.get("campus", ""), site.today()))
                elif path in ("/api/captions", "/download"):
                    campus = query.get("campus", "")
                    found = site.service(campus, query.get("id", ""))
                    if not found:
                        return self._json({"error": "Those captions can't be read right now."}, 404)
                    summary, lines = found
                    if path == "/api/captions":
                        return self._json({"lines": lines, "vocab": summary.get("vocab"), "too_long": summary.get("too_long")})
                    lang = query.get("lang", "both")
                    if lang not in ("en", "es", "both"):
                        raise ValueError("Choose English, Español or both.")
                    name = summary.get("campus") or campus
                    text = service_log.as_text(summary, lines, name, lang)
                    file = urllib.parse.quote(service_log.file_name(summary, name, lang))
                    server.send(self, 200, text, "text/plain; charset=utf-8",
                                {**GUARD, "Content-Disposition": f"attachment; filename*=UTF-8''{file}"})
                elif live and live[2] == "logo":
                    self._logo()
                elif live and live[1] in site.ports():
                    if live[2] == "phone":
                        return server.send(self, 200, server.VIEWER_HTML, extra=PHONE)
                    self._feed(site.ports()[live[1]])
                elif path == "/allow-search" and who[2].get("owner"):
                    self._start(*site.login(session=who[0]))
                elif path == "/api/people" and who[2].get("owner"):
                    self._json(site.people(who))
                elif path == "/api/find" and who[2].get("owner"):
                    self._json(site.find(who, query.get("q", "")))
                else:
                    self._missing()
            except ValueError as e:
                self._json({"error": str(e)}, 400)

        def _feed(self, port):
            """A campus's live captions, passed on from its relay for as long as this person may be here."""
            self.close_connection = True
            try:
                conn, r = site.connect(port, "events", timeout=40)  # the relay says something every 15 seconds
            except (OSError, http.client.HTTPException):
                return server.send(self, 502, "", "text/plain", GUARD)
            try:
                if r.status != 200:
                    return server.send(self, 502, "", "text/plain", GUARD)
                self.send_response(200)
                for k, v in {**GUARD, "Content-Type": "text/event-stream; charset=utf-8", "X-Accel-Buffering": "no"}.items():
                    self.send_header(k, v)
                self.end_headers()
                while line := r.readline():
                    self.wfile.write(line)
                    if line == b"\n":  # the end of one event
                        self.wfile.flush()
                        if not self._who():
                            break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()

        def do_POST(self):
            self.cookies = []
            try:
                n = int(self.headers.get("Content-Length") or 0)
                # another website can't send this header without permission, which nobody gives
                if self.headers.get("X-Requested-With") != "monitor" or not 0 <= n <= MAX_BODY:
                    self.close_connection = True
                    return self._json({"error": "Refused."}, 403)
                body = json.loads(self.rfile.read(n) or b"{}")
                who = self._who()
                if not who:
                    return self._json({"error": "Sign in again."}, 401)
                if not isinstance(body, dict):
                    raise ValueError("expected an object")
                if self.path == "/logout":
                    site.store.end(self._cookie(signed))
                    self.cookies.append(cookie(signed, "", 0))
                    self._json({})
                elif self.path == "/api/hide":
                    self._json(site.hide(who, body))
                elif self.path == "/api/people" and who[2].get("owner"):
                    self._json(site.change_people(who, body))
                else:
                    self._missing()
            except (ValueError, TypeError) as e:
                self._json({"error": str(e)}, 400)
            except OSError:
                self.close_connection = True

    return H


class Web(ThreadingHTTPServer):
    daemon_threads = True


def serve(site, addr):
    web = Web(addr, make_handler(site))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    return web


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--campuses", default="/etc/captions-monitor/campuses.json")
    args = ap.parse_args()
    env = os.environ
    try:
        site = Site(env["MONITOR_URL"], env["PCO_CLIENT_ID"], env["PCO_CLIENT_SECRET"], env["MONITOR_TOKEN"],
                    env["STATE_DIRECTORY"], args.campuses, (env.get("CLAIM_HASH", ""), int(env.get("CLAIM_UNTIL") or 0)))
    except KeyError as e:
        sys.exit(f"{e.args[0]} is not set")
    web = serve(site, ("127.0.0.1", args.port))
    print(f"Website listening on 127.0.0.1:{web.server_address[1]} for {site.url}", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
