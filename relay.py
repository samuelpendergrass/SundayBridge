#!/usr/bin/env python3
"""
Public caption relay, for a server on the internet (a DigitalOcean droplet).

The Mac sends one caption feed here (push.py); phones connect here. Nothing connects in to the Mac.

  CAPTIONS_TOKEN=... python3 relay.py        listens on 127.0.0.1:8080, behind an HTTPS proxy

  /            phone page          /healthz      the relay itself is up
  /events      live captions       /mac-health   200 when the Mac is connected and, during a
  /ingest      the Mac's feed                    scheduled time, captioning; otherwise 503
  /services    the campus's finished services (captions and viewers), with the campus key: GET lists
               what is kept, POST adds one. Kept in the relay's own folder, which only root can read.
  /monitor/...  for the monitoring website (monitor.py) on this same computer, with its own read-only
               key (MONITOR_TOKEN). Anything that came through the public web server is refused.
"""
import argparse
import base64
import hmac
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import server
import service_log
import versions

STALE = 20.0       # seconds without the Mac before phones are told captions are not live
OFFLINE = 60.0     # ... before /mac-health reports it
NOT_RUNNING = 180.0  # scheduled but not captioning for this long (model loading fits well inside)
MAX_BODY = 5 * 1024 * 1024
SERVICE = re.compile(r"\d{8}-\d{4}(?:\d\d)?")  # a service's id, also its file name


class RelayHub(server.Hub):
    """Same as the Mac's hub, but keeps the line numbers the Mac assigned."""

    def publish(self, ev):
        with self.lock:
            kind = ev.get("type")
            if kind == "final" and ev.get("rejoin") and self._replace(ev):
                pass
            elif kind == "final" and ev.get("text"):
                kept = [e for e in self.backlog if e.get("seq") != ev.get("seq")]
                self.backlog.clear()
                self.backlog.extend(kept + [ev])
            elif kind == "translation":
                newer = set(ev.get("keys") or [ev.get("seq")])
                kept = [e for e in self.tbacklog if e.get("seq") not in newer]
                self.tbacklog.clear()
                self.tbacklog.extend(kept + [ev])
            elif kind == "status":
                self.status = ev
            elif kind == "clear":
                self.backlog.clear()
                self.tbacklog.clear()
            targets = list(self.clients)
        for q in targets:
            try:
                q.put_nowait(ev)
            except server.queue.Full:
                pass

    def forget_lines(self):
        with self.lock:
            self.backlog.clear()
            self.tbacklog.clear()


class Relay:
    def __init__(self, token, clock=time.monotonic, monitor=""):
        if len(token) < 20:
            raise ValueError("CAPTIONS_TOKEN must be at least 20 characters")
        self.token, self.clock = token, clock
        self.hub = RelayHub(40)
        self.lock = threading.Lock()
        self.session = None
        self.seen = None
        self.expected_since = None
        self.words_file = Path(__file__).resolve().parent / "words.json"  # written over SSH by a campus Mac
        self.settings_file = self.words_file.parent / "shared-settings.json"
        self.versions_folder = self.words_file.parent / "settings-versions"
        kept = os.environ.get("STATE_DIRECTORY")  # set by relay_host.py's unit
        self.services_dir = Path(kept) if kept else None
        self.monitor = monitor if len(monitor) >= 20 else ""
        self.now, self.seen_at = None, None  # what the Mac last said of itself, and when (report.py)
        self.about = self._read_about()
        self.rows = {}  # service id -> (the file's time, its line in the website's list)
        self.images = {}  # "logo" / "submark" -> (url in the status event, bytes, mime)

    def authorized(self, header):
        return hmac.compare_digest(header.encode(), f"Bearer {self.token}".encode())

    def may_monitor(self, headers):
        """The website asks from this computer. Caddy marks what it passes on, so the public never gets in."""
        if not self.monitor or headers.get("X-Forwarded-For") or headers.get("X-Forwarded-Host"):
            return False
        return hmac.compare_digest(headers.get("Authorization", "").encode(), f"Bearer {self.monitor}".encode())

    def _read_about(self):
        """Kept in a file, so the website still knows a Mac that is off after this restarts."""
        try:
            d = json.loads((self.services_dir / "about.json").read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else None
        except (OSError, ValueError, TypeError):
            return None

    def _keep_about(self, about):
        self.about = about
        if self.services_dir:
            try:
                tmp = self.services_dir / "about.tmp"
                tmp.write_text(json.dumps(about, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.services_dir / "about.json")
            except OSError as e:
                print(f"about.json: {e}", file=sys.stderr)

    def snapshot(self):
        """Everything the website's dashboard, schedule and settings show for this campus."""
        with self.lock:
            st = self.hub.status or {}
            return {"connected": self.seen is not None and self.clock() - self.seen <= OFFLINE, "seen": self.seen_at,
                    "problem": self.problem(), "viewers": self.hub.count(), "viewers_es": self.hub.count_es(),
                    "live": bool(st.get("live")), "logo": "logo" in self.images, "now": self.now, "about": self.about,
                    "keeps_services": bool(self.services_dir)}

    def service_rows(self):
        """Each service as the website lists it: no captions, and its viewers as averages."""
        out = []
        for f in self.services_dir.glob("*.json") if self.services_dir else ():
            if not SERVICE.fullmatch(f.stem):
                continue
            try:
                made = f.stat().st_mtime_ns
                if self.rows.get(f.stem, (None,))[0] != made:
                    s = json.loads(f.read_text(encoding="utf-8"))
                    self.rows[f.stem] = (made, {
                        **{k: s.get(k) for k in ("title", "series", "start", "ended", "scheduled")}, "id": f.stem,
                        **service_log.viewers(s)})
                out.append(self.rows[f.stem][1])
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as e:
                print(f"{f.name} can't be read: {e}", file=sys.stderr)
        return out

    def service(self, ident):
        """(summary, captions) of one service, or None."""
        if not self.services_dir or not SERVICE.fullmatch(ident):
            return None
        try:
            return [json.loads((self.services_dir / f"{ident}{end}.json").read_text(encoding="utf-8"))
                    for end in ("", ".captions")]
        except (OSError, ValueError):
            return None

    def ingest(self, body):
        with self.lock:
            if body.get("session") != self.session:
                if not body.get("reset"):
                    return {"resync": True}  # we restarted: ask for everything again
                self.session = body.get("session")
            if body.get("reset"):
                self.hub.forget_lines()
            self.seen, self.seen_at = self.clock(), time.time()
            now = body.get("now")
            self.now = now if isinstance(now, dict) else None
            if isinstance(body.get("about"), dict):
                self._keep_about(body["about"])
            for kind in ("logo", "submark"):
                image = body.get(kind)
                if image:
                    self.images[kind] = (str(image["url"]), base64.b64decode(image["data"]), str(image["mime"]))
            for ev in body.get("events") or []:
                self.hub.publish(ev)
            health = body.get("health") or {}
            if health.get("expected") and not health.get("running"):
                if self.expected_since is None:
                    self.expected_since = self.clock()
            else:
                self.expected_since = None
            reply = {"rejoin": True,  # this phone page can replace a finished line
                     "viewers": self.hub.count(), "viewers_es": self.hub.count_es()}
            for kind in ("logo", "submark"):
                wanted = (self.hub.status or {}).get(kind)
                have = self.images.get(kind)
                reply["need_" + kind] = bool(wanted) and (not have or have[0] != wanted)
            return reply

    def services(self):
        """id -> version of every service kept."""
        out = {}
        for f in self.services_dir.glob("*.json"):
            if SERVICE.fullmatch(f.stem):
                try:
                    out[f.stem] = json.loads(f.read_text(encoding="utf-8")).get("rev")
                except (OSError, ValueError, AttributeError):
                    pass  # it is sent again
        return out

    def keep_service(self, body):
        summary, captions = body["summary"], body["captions"]
        if not SERVICE.fullmatch(str(summary["id"])) or not isinstance(captions, list):
            raise ValueError("not a service")
        # the summary goes last: once it is there, the service counts as kept
        for name, what in ((f"{summary['id']}.captions.json", captions), (f"{summary['id']}.json", summary)):
            tmp = self.services_dir / (name + ".tmp")
            tmp.write_text(json.dumps(what, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.services_dir / name)
        return {"kept": summary["id"]}

    def watch(self):
        """Tell phones captions stopped being live when the Mac goes quiet."""
        with self.lock:
            st = self.hub.status
            if st and st.get("live") and self.clock() - self.seen > STALE:
                self.session = None  # the Mac must resend everything when it returns
                self.hub.publish({**st, "live": False, "paused": False})

    def problem(self):
        """Why the Mac needs attention, or ""."""
        now = self.clock()
        if self.seen is None or now - self.seen > OFFLINE:
            return "the Mac is not connected"
        if self.expected_since is not None and now - self.expected_since > NOT_RUNNING:
            return "captions are scheduled but not running"
        return ""


def make_handler(relay):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"  # lets the Mac reuse one connection
        timeout = 60

        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            try:
                if path in ("/", "/index.html"):
                    server.send(self, 200, server.VIEWER_HTML)
                elif path == "/events":
                    self.close_connection = True
                    server.sse_loop(self, relay.hub)
                    self.close_connection = True
                elif path[1:] in relay.images:
                    _, data, mime = relay.images[path[1:]]
                    server.send(self, 200, data, mime,
                                {"Cache-Control": "public, max-age=86400",
                                 "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "sandbox"})
                elif path == "/words":  # the words for coming dates, for campus Macs only
                    if not relay.authorized(self.headers.get("Authorization", "")):
                        return server.send(self, 403, "Forbidden", "text/plain")
                    try:
                        text = relay.words_file.read_text(encoding="utf-8")
                    except FileNotFoundError:
                        text = "{}"
                    server.send(self, 200, text, "application/json", {"Cache-Control": "no-store"})
                elif path == "/shared-settings":  # settings sent to every campus, for campus Macs only
                    if not relay.authorized(self.headers.get("Authorization", "")):
                        return server.send(self, 403, "Forbidden", "text/plain")
                    try:
                        text = relay.settings_file.read_text(encoding="utf-8")
                    except FileNotFoundError:
                        text = "{}"
                    server.send(self, 200, text, "application/json", {"Cache-Control": "no-store"})
                elif path == "/settings-versions":  # for campus Macs only (versions.py)
                    if not relay.authorized(self.headers.get("Authorization", "")):
                        return server.send(self, 403, "Forbidden", "text/plain")
                    server.send_json(self, 200, {"versions": versions.read_folder(relay.versions_folder)})
                elif path == "/services" and relay.services_dir:
                    if not relay.authorized(self.headers.get("Authorization", "")):
                        return server.send(self, 403, "Forbidden", "text/plain")
                    server.send_json(self, 200, {"services": relay.services()})
                elif path.startswith("/monitor/"):
                    self._monitor(path[9:])
                elif path == "/healthz":
                    server.send(self, 200, "ok", "text/plain")
                elif path == "/mac-health":
                    why = relay.problem()
                    server.send(self, 503 if why else 200, why or "ok", "text/plain")
                else:
                    server.send(self, 404, "Not found", "text/plain")
            except OSError:
                pass

        def _monitor(self, what):
            if not relay.may_monitor(self.headers):
                return server.send(self, 404, "Not found", "text/plain")
            if what == "state":
                return server.send_json(self, 200, relay.snapshot())
            if what == "services":
                return server.send_json(self, 200, {"services": relay.service_rows()})
            if what == "events":  # the phones' feed, but not counted as a phone
                self.close_connection = True
                return server.sse_loop(self, relay.hub, internal=True)
            found = relay.service(what[8:]) if what.startswith("service/") else None
            if found:
                return server.send_json(self, 200, {"summary": found[0], "captions": found[1]})
            server.send(self, 404, "Not found", "text/plain")

        def do_POST(self):
            try:
                known = self.path == "/ingest" or (self.path == "/services" and relay.services_dir)
                ok = known and relay.authorized(self.headers.get("Authorization", ""))
                n = int(self.headers.get("Content-Length") or 0)
                if not ok or not 0 <= n <= MAX_BODY:
                    self.close_connection = True  # the body is left unread
                    return server.send(self, 403, "Forbidden", "text/plain")
                take = relay.ingest if self.path == "/ingest" else relay.keep_service
                server.send_json(self, 200, take(json.loads(self.rfile.read(n))))
            except (ValueError, KeyError, TypeError, AttributeError):
                self.close_connection = True
                server.send(self, 400, "Bad request", "text/plain")
            except OSError:
                pass

    return H


class Web(ThreadingHTTPServer):
    request_queue_size = 256  # a whole room opens the page at once


def serve(relay, addr):
    web = Web(addr, make_handler(relay))

    def watchdog():
        while True:
            time.sleep(2)
            relay.watch()

    threading.Thread(target=web.serve_forever, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()
    return web


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    try:
        relay = Relay(os.environ.get("CAPTIONS_TOKEN", ""), monitor=os.environ.get("MONITOR_TOKEN", ""))
    except ValueError as e:
        sys.exit(str(e))
    serve(relay, (args.host, args.port))
    print(f"Relay listening on {args.host}:{args.port}", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
