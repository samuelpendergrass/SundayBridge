"""
Turns Planning Center plans into scheduled caption times.

What is linked (settings "pco_links"): service types ("st:<id>") and folders ("folder:<id>",
taking in every service type inside, now and later). One-off plans are listed in "pco_plans".
The times found are saved to pco_times.json, so the schedule keeps working when Planning Center
or the internet is down.

Names: up to five people per service time are added to the transcription prompt (settings
"prompt_names", never saved), so their names are more often spelled right. People are picked on the
operator page from those scheduled on the plan, for all of its service times or only some. Their
positions are remembered per service type and time ("pco_slots", keyed "type@Sun 09:00") and filled
on later plans. "pco_added" and "pco_removed" hold the changes made to one service, keyed by Planning
Center's own id for that service time, so they stay with it when its day or time changes. (Until 1.70
they were keyed "plan@Sun 09:00"; adopt_names carries those over.)
"""
import html
import json
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pco

HORIZON = timedelta(days=60)
SYNC_EVERY = 3 * 3600
RETRY = 300
DEFAULT_LENGTH = timedelta(minutes=90)
ID = re.compile(r"\d{1,20}")
MAX_NAMES = 5
ROSTERS = 3  # plans whose team lists are kept, so names move on without the internet
NAMES_EVERY = 30


def parse_time(text):
    return datetime.fromisoformat(str(text).replace("Z", "+00:00")).astimezone(timezone.utc)


def local(text):
    """A stored time as this computer's local time, without a zone (what the scheduler uses)."""
    return parse_time(text).astimezone().replace(tzinfo=None)


def position_key(row):
    return (row.get("team") or "", (row.get("position") or "").strip().lower())


def pick_people(rows, slots, added, removed, elsewhere=()):
    """
    Who goes in the prompt for one service: people added to it by hand, then someone scheduled in
    each remembered position, in the order the positions were picked. The person picked last time
    comes first; people usually picked for another service time (elsewhere) come last. A person
    removed from the service leaves their place empty.
    """
    rows = [r for r in rows if r.get("status") != "D"]  # declined
    first, held = {}, {}
    for r in rows:
        first.setdefault(r["id"], r)
        held.setdefault(r["id"], set()).add(position_key(r))
    chosen = [first[i] for i in added if i in first]
    taken = {r["id"] for r in chosen}
    unused = [r["id"] for r in chosen] + [i for i in removed if i in held and i not in taken]
    for slot in slots:
        key = position_key(slot)
        holder = next((i for i in unused if key in held[i]), None)
        if holder:
            unused.remove(holder)
            continue
        free = [r for r in rows if position_key(r) == key and r["id"] not in taken
                and r["id"] not in removed]
        if free:
            row = min(free, key=lambda r: (r["id"] != slot.get("person"), r["id"] in elsewhere))
            chosen.append(row)
            taken.add(row["id"])
    return chosen[:MAX_NAMES]


def time_key(event):
    """A service time as it recurs from week to week: "Sun 09:00"."""
    return local(event["start"]).strftime("%a %H:%M")


def clock(t):
    """A time of day as people read it: "9:00 AM"."""
    return f"{t.hour % 12 or 12}:{t:%M %p}"


def plan_info(plan, included=()):
    """Title, series name and artwork address of a plan fetched with include=series."""
    a = plan.get("attributes") or {}
    ref = (((plan.get("relationships") or {}).get("series") or {}).get("data") or {}).get("id")
    series = next((r.get("attributes") or {} for r in included or ()
                   if r.get("type") == "Series" and r.get("id") == ref), {})
    art = str(series.get("artwork_for_dashboard") or series.get("artwork_original") or "")
    return {"title": a.get("title") or "", "series": a.get("series_title") or series.get("title") or "",
            "art": art if art.startswith("https://") else ""}


def types_in(links, types, folders):
    """Ids of the service types the links stand for."""
    parent = {f["id"]: f["parent"] for f in folders}
    wanted_folders = {x["id"][7:] for x in links if x["id"].startswith("folder:")}
    out = {x["id"][3:] for x in links if x["id"].startswith("st:")}
    for t in types:
        cur, seen = t["parent"], set()
        while cur and cur not in seen:
            if cur in wanted_folders:
                out.add(t["id"])
            seen.add(cur)
            cur = parent.get(cur, "")
    return out


class Planning:
    def __init__(self, settings, cache_path, session=None, now=lambda: datetime.now(timezone.utc)):
        self.s, self.path, self.now = settings, Path(cache_path), now
        self.session = session or pco.Session()
        self.lock = threading.RLock()
        self.sync_lock = threading.Lock()
        self.events, self.synced, self.error = [], "", ""
        self.rosters, self.names_error = {}, ""  # plan id -> people scheduled on it
        self.missing = set()  # one-off plans Planning Center no longer has, as of the last refresh
        self.profile = {}  # who is signed in; not saved to disk
        self.states = {}  # sign-in in progress: state -> (when, verifier, redirect)
        self.wake, self._quit = threading.Event(), threading.Event()
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.events, self.synced = d["events"], d["synced"]
            self.rosters = d.get("rosters") or {}
        except (OSError, ValueError, KeyError):
            pass
        self.adopt_names()  # before any refresh, while the saved times are the ones the names were saved for
        self.apply_names()

    @property
    def client_id(self):
        return str(self.s.d.get("pco_client_id") or "").strip()

    def _get_all(self, path, **params):
        return self.session.all(self.client_id, path, **params)

    # ---- sign-in -----------------------------------------------------------
    def login_url(self, redirect):
        if not self.client_id:
            raise ValueError("Enter the Planning Center Client ID on the operator page first.")
        verifier, challenge = pco.pkce_pair()
        state = secrets.token_urlsafe(24)
        now = time.time()
        with self.lock:
            self.states = {k: v for k, v in self.states.items() if now - v[0] < 900}
            self.states[state] = (now, verifier, redirect)
        return pco.authorize_url(self.client_id, redirect, state, challenge)

    def finish_login(self, query):
        """Returns "" on success, or what went wrong (as safe HTML)."""
        with self.lock:
            got = self.states.pop(query.get("state", ""), None)
        if not got or time.time() - got[0] > 900:
            return "This sign-in link is old or wasn't started here. Press Connect again."
        if query.get("error") or not query.get("code"):
            return html.escape(query.get("error_description") or query.get("error")
                               or "Planning Center didn't send a code.")
        try:
            self.session.sign_in(self.client_id, query["code"], got[2], got[1])
        except (pco.NotSignedIn, ConnectionError, RuntimeError) as e:
            return html.escape(str(e))
        self.error, self.profile = "", {}
        self.wake.set()
        return ""

    def read_profile(self):
        """Only for show, so a failure just leaves it blank."""
        if self.profile or not self.session.token():
            return
        try:
            self.profile = pco.me(self.session, self.client_id)
        except Exception as e:  # noqa: BLE001
            print(f"[planning] profile: {type(e).__name__}: {e}", file=sys.stderr)

    # ---- choosing ------------------------------------------------------------
    def tree(self):
        return {"types": pco.service_types(self.session, self.client_id),
                "folders": pco.folders(self.session, self.client_id)}

    def plans(self, type_id):
        if not ID.fullmatch(str(type_id)):
            raise ValueError("unknown service type")
        page = self.session.get(self.client_id, f"/service_types/{type_id}/plans",
                                filter="future", order="sort_date", per_page=25)
        return [{"id": r["id"], "dates": r["attributes"].get("dates") or "",
                 "title": r["attributes"].get("title") or ""} for r in page.get("data", [])]

    def action(self, body):
        """link, unlink, add_plan, remove_plan, skip, unskip, name_set, name_remove, name_forget,
        sync, disconnect."""
        act = body.get("action")
        d = self.s.d
        if act in ("link", "add_plan"):
            name = str(body.get("name") or "")[:120]
            if act == "link":
                key, value = "pco_links", {"id": str(body.get("id")), "name": name}
                if not re.fullmatch(r"(st|folder):\d{1,20}", value["id"]):
                    raise ValueError("unknown service type or folder")
            else:
                key = "pco_plans"
                value = {"id": str(body.get("id")), "type": str(body.get("type")), "name": name}
                if not (ID.fullmatch(value["id"]) and ID.fullmatch(value["type"])):
                    raise ValueError("unknown plan")
            self.s.set_internal(**{key: [x for x in d[key] if x["id"] != value["id"]] + [value]})
        elif act in ("unlink", "remove_plan"):
            key = "pco_links" if act == "unlink" else "pco_plans"
            self.s.set_internal(**{key: [x for x in d[key] if x["id"] != str(body.get("id"))]})
        elif act in ("skip", "unskip"):
            ident = str(body.get("id"))
            skip = [x for x in d["pco_skip"] if x != ident]
            self.s.set_internal(pco_skip=(skip + [ident])[-200:] if act == "skip" else skip)
            self.apply_names()
            return
        elif act in ("name_set", "name_remove", "name_forget"):
            self._names_action(act, body)
            self.apply_names()
            return
        elif act == "disconnect":
            self.session.sign_out()
            self.rosters, self.names_error, self.profile = {}, "", {}
            self._store([], "")
            self.apply_names()
            return
        elif act != "sync":
            raise ValueError("unknown action")
        self.sync()

    # ---- names for the transcription prompt ------------------------------------
    def current_event(self):
        """
        The service going on now, else the next one. A service stays current until its captions
        stop, or until the next service of the same plan is about to start.
        """
        now, skip = self.now(), set(self.s.d["pco_skip"])
        before, after = self._padding()
        with self.lock:
            events = [e for e in self.events if e["id"] not in skip]
        for i, e in enumerate(events):
            end = parse_time(e["end"])
            over = end + after
            nxt = events[i + 1] if i + 1 < len(events) else None
            if nxt and nxt["plan"] == e["plan"]:
                over = min(over, max(end, parse_time(nxt["start"]) - before))
            if over > now:
                return e
        return None

    def _services(self, plan):
        """The plan's service times: {id: event}, in order."""
        skip = set(self.s.d["pco_skip"])
        with self.lock:
            return {e["id"]: e for e in self.events if e["plan"] == plan and e["id"] not in skip}

    def adopt_names(self):
        """
        Names saved by 1.70 and earlier, keyed "plan@Sun 09:00", move to the id of the service at that
        time. One that matches no known service is left as it is and tried again after a refresh.
        """
        with self.lock:
            known = {}
            for e in self.events:
                known.setdefault(f'{e["plan"]}@{time_key(e)}', []).append(e["id"])
        for setting in ("pco_added", "pco_removed"):
            saved = self.s.d[setting]
            if not any(k in known for k in saved):
                continue
            out = {}
            for k, people in saved.items():
                for ident in known.get(k, [k]):
                    out[ident] = out.get(ident, []) + [x for x in people if x not in out.get(ident, [])]
            self.s.set_internal(**{setting: out})

    def _chosen(self, event, when):
        plan, kind = event["plan"], event.get("type", "")
        slots = self.s.d["pco_slots"]
        mine = f"{kind}@{when}"
        elsewhere = {x.get("person") for k, v in slots.items()
                     if k.startswith(f"{kind}@") and k != mine for x in v}
        return pick_people(self.rosters.get(plan, []), slots.get(mine, []),
                           self.s.d["pco_added"].get(event["id"], []),
                           self.s.d["pco_removed"].get(event["id"], []), elsewhere)

    def apply_names(self):
        event = self.current_event()
        names = [p["name"] for p in self._chosen(event, time_key(event))] if event else []
        self.s.d["prompt_names"] = f"Names: {', '.join(names)}." if names else ""

    def _names_action(self, act, body):
        if act == "name_forget":
            kind, key = str(body.get("type")), position_key(body)
            self.s.set_internal(pco_slots={
                k: [x for x in v if not (k.startswith(f"{kind}@") and position_key(x) == key)]
                for k, v in self.s.d["pco_slots"].items()})
            return
        event = self.current_event()
        if not event or str(body.get("plan")) != event["plan"]:
            raise ValueError("the service has changed; reload the page")
        plan, ident = event["plan"], str(body.get("id"))
        services = self._services(plan)
        wanted = [] if act == "name_remove" else [str(x) for x in body.get("times") or []]
        if any(w not in services for w in wanted):
            raise ValueError("that service time has changed; reload the page")
        row = None
        if wanted:
            key = position_key(body)
            row = next((r for r in self.rosters.get(plan, []) if r["id"] == ident
                        and position_key(r) == key and r.get("status") != "D"), None)
            if not row:
                raise ValueError("that person isn't scheduled in that position")
        chosen = {w: self._chosen(e, time_key(e)) for w, e in services.items()}
        present = {w: any(p["id"] == ident for p in chosen[w]) for w in services}
        for w in wanted:  # check every service before changing any
            if not present[w] and len(chosen[w]) >= MAX_NAMES:
                raise ValueError(f"{time_key(services[w])} already has {MAX_NAMES} names; remove one first")
        for w, e in services.items():
            if w in wanted and not present[w]:
                self._add_name(e, time_key(e), row)
            elif w not in wanted and present[w]:
                self._remove_name(w, ident)

    def _keep(self, setting, key, ids):
        rest = [(k, v) for k, v in self.s.d[setting].items() if k != key]
        self.s.set_internal(**{setting: dict(rest[-79:] + [(key, ids)])})

    def _remove_name(self, key, ident):
        self._keep("pco_added", key, [x for x in self.s.d["pco_added"].get(key, []) if x != ident])
        self._keep("pco_removed", key,
                   [x for x in self.s.d["pco_removed"].get(key, []) if x != ident] + [ident])

    def _add_name(self, event, when, row):
        key, ident = event["id"], row["id"]
        self._keep("pco_removed", key, [x for x in self.s.d["pco_removed"].get(key, []) if x != ident])
        # even if a remembered position would bring them in: that wouldn't follow the service to a new time
        self._keep("pco_added", key, [x for x in self.s.d["pco_added"].get(key, []) if x != ident] + [ident])
        # remember the position for this service time, and who was picked for it
        place = f"{event.get('type', '')}@{when}"
        slots = [dict(x) for x in self.s.d["pco_slots"].get(place, [])]
        wanted = position_key(row)
        in_use = sum(1 for p in self._chosen(event, when) if position_key(p) == wanted)
        mine = [x for x in slots if position_key(x) == wanted]
        if in_use > len(mine):
            slots.append({"team": row["team"], "position": row["position"],
                          "team_name": row["team_name"], "person": ident})
        elif not any(x.get("person") == ident for x in mine):
            mine[0]["person"] = ident
        self.s.set_internal(pco_slots={**self.s.d["pco_slots"], place: slots[-20:]})

    def _roster(self, type_id, plan_id, teams):
        if type_id not in teams:
            try:
                teams[type_id] = {r["id"]: r["attributes"].get("name") or ""
                                  for r in self._get_all(f"/service_types/{type_id}/teams")}
            except ConnectionError:
                teams[type_id] = {}  # people are still listed, without their team's name
        out = []
        for r in self._get_all(f"/service_types/{type_id}/plans/{plan_id}/team_members"):
            a, rel = r["attributes"], r.get("relationships") or {}
            name = " ".join(str(a.get("name") or "").split())[:60]
            if not name:
                continue
            person = ((rel.get("person") or {}).get("data") or {}).get("id") or r["id"]
            team = ((rel.get("team") or {}).get("data") or {}).get("id") or ""
            photo = str(a.get("photo_thumbnail") or "")
            out.append({"id": person, "name": name, "team": team,
                        "team_name": teams[type_id].get(team, ""),
                        "position": a.get("team_position_name") or "",
                        "status": a.get("status") or "",
                        "photo": photo if photo.startswith("https://") else ""})
        return out

    def _fetch_rosters(self, events):
        """Team lists for the next few plans. A failure keeps what was saved; times are unaffected."""
        now, after, plans = self.now(), self._padding()[1], {}
        for e in events:
            if e.get("type") and parse_time(e["end"]) + after > now and len(plans) < ROSTERS:
                plans.setdefault(e["plan"], e["type"])
        found, teams, error = {}, {}, ""
        for plan_id, type_id in plans.items():
            try:
                found[plan_id] = self._roster(type_id, plan_id, teams)
            except (pco.NotSignedIn, ConnectionError, RuntimeError, ValueError, KeyError) as e:
                error = f"Couldn't read who is scheduled: {e}"
                if plan_id in self.rosters:
                    found[plan_id] = self.rosters[plan_id]
        self.rosters, self.names_error = found, error

    def names_status(self):
        event = self.current_event()
        if not event:
            return None
        kind = event.get("type", "")
        times, people = [], {}
        for ident, e in self._services(event["plan"]).items():
            chosen = self._chosen(e, time_key(e))
            times.append({"key": ident, "label": f'{local(e["start"]):%a} {clock(local(e["start"]))}',
                          "current": ident == event["id"], "count": len(chosen)})
            for p in chosen:
                people.setdefault(p["id"], {**p, "times": []})["times"].append(ident)
        positions = {}
        for k, v in self.s.d["pco_slots"].items():
            if k.startswith(f"{kind}@"):
                for x in v:
                    positions.setdefault(position_key(x), x)
        title = " · ".join(x for x in (local(event["start"]).strftime("%a %b %d"),
                                        event.get("title"), event["name"]) if x)
        return {"plan": event["plan"], "type": kind, "max": MAX_NAMES, "error": self.names_error,
                "title": title, "times": times, "chosen": list(people.values()),
                "scheduled": [r for r in self.rosters.get(event["plan"], []) if r.get("status") != "D"],
                "positions": list(positions.values())}

    # ---- syncing -------------------------------------------------------------
    def _store(self, events, synced):
        with self.lock:
            self.events, self.synced = events, synced
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"synced": synced, "events": events, "rosters": self.rosters},
                                      indent=1), encoding="utf-8")
            tmp.replace(self.path)

    def _plan_events(self, type_id, plan_id, label, one_off, info=None):
        times = list(self._get_all(f"/service_types/{type_id}/plans/{plan_id}/plan_times"))
        services = [t for t in times if t["attributes"].get("time_type") == "service"]
        if one_off and not services:
            services = times  # a one-off event may only have "other" times
        out = []
        for t in services:
            a = t["attributes"]
            if not a.get("starts_at"):
                continue
            start = parse_time(a["starts_at"])
            end = parse_time(a["ends_at"]) if a.get("ends_at") else start
            if end <= start:
                end = start + DEFAULT_LENGTH
            name = " · ".join(x for x in (label, a.get("name")) if x)
            out.append({"id": t["id"], "plan": plan_id, "type": type_id, "name": name, **(info or plan_info({})),
                        "start": start.isoformat(), "end": end.isoformat()})
        return out

    def _fetch(self):
        """(service times, ids of the one-off plans Planning Center no longer has)"""
        now, found, missing = self.now(), {}, set()
        links, extra = self.s.d["pco_links"], self.s.d["pco_plans"]
        if links:
            tree = self.tree()
            names = {t["id"]: t["name"] for t in tree["types"]}
            for type_id in sorted(types_in(links, tree["types"], tree["folders"]) & set(names)):
                page = self.session.get(self.client_id, f"/service_types/{type_id}/plans",
                                        filter="future", order="sort_date", per_page=12, include="series")
                for plan in page.get("data", []):
                    first = plan["attributes"].get("sort_date")
                    if first and parse_time(first) > now + HORIZON:
                        break
                    for e in self._plan_events(type_id, plan["id"], names[type_id], False,
                                               plan_info(plan, page.get("included"))):
                        found[e["id"]] = e
        for p in extra:
            try:
                one = self.session.get(self.client_id, f"/service_types/{p['type']}/plans/{p['id']}",
                                       include="series")
                info = plan_info(one.get("data") or {}, one.get("included"))
            except (ConnectionError, KeyError):
                info = None  # the times matter more than the title
            try:
                events = self._plan_events(p["type"], p["id"], p["name"], True, info)
            except pco.NotFound:  # deleted; it must not hold up the rest
                missing.add(p["id"])
                continue
            for e in events:
                found[e["id"]] = e
        return sorted((e for e in found.values() if parse_time(e["end"]) > now - timedelta(days=1)),
                      key=lambda e: e["start"]), missing

    def sync(self):
        """Read the times again. On any failure the saved ones are kept."""
        with self.sync_lock:
            if not self.session.token():
                self.error = "Not signed in to Planning Center."
                return False
            try:
                fresh, missing = self._fetch()
            except (pco.NotSignedIn, ConnectionError, RuntimeError, ValueError, KeyError) as e:
                self.error = str(e) or type(e).__name__
                print(f"[planning] {self.error}", file=sys.stderr)
                return False
            now, ids = self.now(), {e["id"] for e in fresh}
            before, after = self._padding()
            # a service going on right now is never dropped by a refresh: that would cut captions off
            running = [e for e in self.events if e["id"] not in ids
                       and parse_time(e["start"]) - before <= now < parse_time(e["end"]) + after]
            events = sorted(fresh + running, key=lambda e: e["start"])
            self._fetch_rosters(events)
            self._store(events, now.isoformat())
            self.error, self.missing = "", missing
            self.adopt_names()
            self.apply_names()
            return True

    # ---- what the scheduler and page see -------------------------------------
    def _padding(self):
        return (timedelta(minutes=float(self.s.d["pco_before"])),
                timedelta(minutes=float(self.s.d["pco_after"])))

    def windows(self):
        """(start, stop) in local time, padding included, skipped times left out."""
        before, after = self._padding()
        skip = set(self.s.d["pco_skip"])
        with self.lock:
            return [(local(e["start"]) - before, local(e["end"]) + after)
                    for e in self.events if e["id"] not in skip]

    def card(self):
        """The service going on or coming up, for the app's screens."""
        event = self.current_event()
        if not event:
            return None
        services = self._services(event["plan"])
        return {"plan": event["plan"], "title": event.get("title") or "", "name": event["name"],
                "series": event.get("series") or "", "art": event.get("art") or "",
                "date": local(event["start"]).strftime("%A, %B %d").replace(" 0", " "),
                "times": [clock(local(e["start"])) for e in services.values()],
                "ids": [e["id"] for e in services.values()]}

    def notice(self):
        """What to tell the operator although the refresh worked, or ""."""
        gone = [p["name"] or "A one-off plan" for p in self.s.d["pco_plans"] if p["id"] in self.missing]
        if not gone:
            return ""
        return (f"No longer in Planning Center, so skipped: {'; '.join(gone)}. Everything else was refreshed. "
                f"Remove {'it' if len(gone) == 1 else 'them'} under Settings, Planning Center.")

    def status(self):
        now, skip = self.now(), set(self.s.d["pco_skip"])
        with self.lock:
            upcoming = [e for e in self.events if parse_time(e["end"]) > now][:20]
        def show(t):
            return f"{t:%a %b %d} {clock(t)}"
        return {"signed_in": bool(self.session.token()), "profile": self.profile, "error": self.error,
                "notice": self.notice(), "names": self.names_status(),
                "card": self.card(),
                "synced": show(local(self.synced)) if self.synced else "",
                "links": self.s.d["pco_links"],
                "plans": [{**p, "missing": p["id"] in self.missing} for p in self.s.d["pco_plans"]],
                "events": [{"id": e["id"], "name": e["name"], "skipped": e["id"] in skip,
                            "plan": e["plan"], "title": e.get("title") or "",
                            "start": local(e["start"]).isoformat(timespec="minutes"),
                            "end": local(e["end"]).isoformat(timespec="minutes"),
                            "when": f"{show(local(e['start']))} to {clock(local(e['end']))}"}
                           for e in upcoming]}

    def run_forever(self):
        while not self._quit.is_set():
            ok = True
            try:
                self.read_profile()
                if self.session.token() and (self.s.d["pco_links"] or self.s.d["pco_plans"]):
                    ok = self.sync()
            except Exception as e:  # noqa: BLE001  (the thread must survive)
                self.error, ok = f"{type(e).__name__}: {e}", False
            self.wake.wait(SYNC_EVERY if ok else RETRY)
            self.wake.clear()

    def names_forever(self):
        """Moves the names on to the next plan when a service is over."""
        while not self._quit.wait(NAMES_EVERY):
            try:
                self.apply_names()
            except Exception as e:  # noqa: BLE001  (the thread must survive)
                print(f"[planning] names: {type(e).__name__}: {e}", file=sys.stderr)

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()
        threading.Thread(target=self.names_forever, daemon=True).start()

    def close(self):
        self._quit.set()
        self.wake.set()
