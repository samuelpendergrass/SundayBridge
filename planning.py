"""
Turns Planning Center plans into scheduled caption times.

What is linked (settings "pco_links"): service types ("st:<id>") and folders ("folder:<id>",
taking in every service type inside, now and later). One-off plans are listed in "pco_plans".
The times found are saved to pco_times.json, so the schedule keeps working when Planning Center
or the internet is down.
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


def parse_time(text):
    return datetime.fromisoformat(str(text).replace("Z", "+00:00")).astimezone(timezone.utc)


def local(text):
    """A stored time as this computer's local time, without a zone (what the scheduler uses)."""
    return parse_time(text).astimezone().replace(tzinfo=None)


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
        self.states = {}  # sign-in in progress: state -> (when, verifier, redirect)
        self.wake, self._quit = threading.Event(), threading.Event()
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.events, self.synced = d["events"], d["synced"]
        except (OSError, ValueError, KeyError):
            pass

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
        self.error = ""
        self.wake.set()
        return ""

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
        """link, unlink, add_plan, remove_plan, skip, unskip, sync, disconnect."""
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
            return
        elif act == "disconnect":
            self.session.sign_out()
            self._store([], "")
            return
        elif act != "sync":
            raise ValueError("unknown action")
        self.sync()

    # ---- syncing -------------------------------------------------------------
    def _store(self, events, synced):
        with self.lock:
            self.events, self.synced = events, synced
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"synced": synced, "events": events}, indent=1), encoding="utf-8")
            tmp.replace(self.path)

    def _plan_events(self, type_id, plan_id, label, one_off):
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
            out.append({"id": t["id"], "plan": plan_id, "name": name,
                        "start": start.isoformat(), "end": end.isoformat()})
        return out

    def _fetch(self):
        now, found = self.now(), {}
        links, extra = self.s.d["pco_links"], self.s.d["pco_plans"]
        if links:
            tree = self.tree()
            names = {t["id"]: t["name"] for t in tree["types"]}
            for type_id in sorted(types_in(links, tree["types"], tree["folders"]) & set(names)):
                page = self.session.get(self.client_id, f"/service_types/{type_id}/plans",
                                        filter="future", order="sort_date", per_page=12)
                for plan in page.get("data", []):
                    first = plan["attributes"].get("sort_date")
                    if first and parse_time(first) > now + HORIZON:
                        break
                    for e in self._plan_events(type_id, plan["id"], names[type_id], False):
                        found[e["id"]] = e
        for p in extra:
            for e in self._plan_events(p["type"], p["id"], p["name"], True):
                found[e["id"]] = e
        return sorted((e for e in found.values() if parse_time(e["end"]) > now - timedelta(days=1)),
                      key=lambda e: e["start"])

    def sync(self):
        """Read the times again. On any failure the saved ones are kept."""
        with self.sync_lock:
            if not self.session.token():
                self.error = "Not signed in to Planning Center."
                return False
            try:
                fresh = self._fetch()
            except (pco.NotSignedIn, ConnectionError, RuntimeError, ValueError, KeyError) as e:
                self.error = str(e) or type(e).__name__
                print(f"[planning] {self.error}", file=sys.stderr)
                return False
            now, ids = self.now(), {e["id"] for e in fresh}
            before, after = self._padding()
            # a service going on right now is never dropped by a refresh: that would cut captions off
            running = [e for e in self.events if e["id"] not in ids
                       and parse_time(e["start"]) - before <= now < parse_time(e["end"]) + after]
            self._store(sorted(fresh + running, key=lambda e: e["start"]), now.isoformat())
            self.error = ""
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

    def status(self):
        now, skip = self.now(), set(self.s.d["pco_skip"])
        with self.lock:
            upcoming = [e for e in self.events if parse_time(e["end"]) > now][:20]
        show = "%a %b %d %H:%M"
        return {"signed_in": bool(self.session.token()), "error": self.error,
                "synced": local(self.synced).strftime(show) if self.synced else "",
                "links": self.s.d["pco_links"], "plans": self.s.d["pco_plans"],
                "events": [{"id": e["id"], "name": e["name"], "skipped": e["id"] in skip,
                            "when": f"{local(e['start']).strftime(show)} to {local(e['end']):%H:%M}"}
                           for e in upcoming]}

    def run_forever(self):
        while not self._quit.is_set():
            ok = True
            try:
                if self.session.token() and (self.s.d["pco_links"] or self.s.d["pco_plans"]):
                    ok = self.sync()
            except Exception as e:  # noqa: BLE001  (the thread must survive)
                self.error, ok = f"{type(e).__name__}: {e}", False
            self.wake.wait(SYNC_EVERY if ok else RETRY)
            self.wake.clear()

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def close(self):
        self._quit.set()
        self.wake.set()
