"""
Sends the Mac's caption feed to the public relay (relay.py).

Settings are in relay.json next to server.py:
{"url": "https://captions.example.org/north", "token": "..."}
(deploy_relay.py writes it). Without that file nothing is sent. If the connection drops, captions
carry on locally and everything the phones need is sent again when it returns.
"""
import base64
import http.client
import json
import queue
import secrets
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

HEARTBEAT = 3.0
RETRY = 5.0
ABOUT_EVERY = 30.0  # how often to look whether what the website shows about this Mac has changed


def load_config(path):
    """(url, token) from relay.json, or None when there is none."""
    path = Path(path)
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    url, token = str(d["url"]), str(d["token"])
    u = urlsplit(url)
    if u.scheme != "https" and not (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost")):
        raise ValueError("the relay url must start with https://")
    return url, token


def newest_partial_only(events):
    """Older previews are worthless once a newer one is waiting."""
    last = max((i for i, e in enumerate(events) if e.get("type") == "partial"), default=None)
    return [e for i, e in enumerate(events) if e.get("type") != "partial" or i == last]


def loose_end(ev, line):
    """
    For a relay whose phone page can't change a finished line: the last words of `ev`, which replaces `line`,
    as a small line below it. Its number lies between two others, so that page takes it as a new line.
    """
    new, old = ev["text"].split(), str(line.get("text") or "").split()
    bare = lambda word: "".join(c for c in word.lower() if c.isalnum())
    same = 0
    while same < min(len(new), len(old)) and bare(new[same]) == bare(old[same]):
        same += 1
    if len(old) - same > 3:  # changed further back: only what is past its length
        same = len(old)
    words = " ".join(new[same:])
    return {"type": "final", "id": ev.get("id"), "text": words, "seq": ev["seq"] + 0.5} if words else None


class Pusher:
    def __init__(self, app, url, token, heartbeat=HEARTBEAT, retry=RETRY):
        self.app, self.token = app, token
        self.url = urlsplit(url)
        self.heartbeat, self.retry = heartbeat, retry
        self.status = "connecting"
        self.conn = None
        self.q = None
        self.session = ""
        self.need = set()   # pictures ("logo", "submark") the relay says it is missing
        self.complained = False
        self.sent = {}      # picture -> address (from the status) the relay already has
        self.about, self.looked = None, 0.0  # what the relay was last told about this Mac, and when it was checked
        self.replaces = False  # the relay's phone page can put a finished line right
        self.line = {}         # the last finished line sent
        self._quit = threading.Event()

    def _post(self, body):
        if self.conn is None:
            cls = (http.client.HTTPSConnection if self.url.scheme == "https"
                   else http.client.HTTPConnection)
            self.conn = cls(self.url.netloc, timeout=10)
        self.conn.request("POST", self.url.path.rstrip("/") + "/ingest", json.dumps(body).encode("utf-8"),
                          {"Authorization": f"Bearer {self.token}",
                           "Content-Type": "application/json"})
        r = self.conn.getresponse()
        data = r.read()
        if r.status == 403:
            raise ConnectionError("the relay refused the token")
        if r.status != 200:
            raise ConnectionError(f"the relay answered {r.status}")
        return json.loads(data)

    def _report(self, reset):
        """For the monitoring website (report.py). A problem here must never hold up captions."""
        try:
            out = {"now": self.app.report_now()}
            if reset or time.monotonic() - self.looked >= ABOUT_EVERY:
                self.looked = time.monotonic()
                about = self.app.report_about()
                if reset or about != self.about:
                    out["about"] = self.about = about
            return out
        except Exception as e:  # noqa: BLE001
            if not self.complained:
                self.complained = True
                print(f"[relay] report: {type(e).__name__}: {e}", file=sys.stderr)
            return {}

    def _suit(self, ev):
        """The event as this relay can use it, or None for nothing to send."""
        if ev.get("type") == "final" and ev.get("text"):
            if ev.get("rejoin") and not self.replaces:
                return loose_end(ev, self.line)
            self.line = ev
        return ev

    def step(self):
        """Send whatever is waiting (or just a heartbeat)."""
        hub = self.app.pub_hub
        reset = self.q is None
        if reset:  # a new subscription begins with the status and recent lines
            self.q = hub.subscribe(internal=True)
            self.session = secrets.token_hex(8)
            self.sent = {}
        events = []
        try:
            events.append(self.q.get(timeout=0.01 if reset else self.heartbeat))
            while True:
                events.append(self.q.get_nowait())
        except queue.Empty:
            pass
        if reset:  # lines it does not have yet, as they read now
            self.line = next((e for e in reversed(events) if e.get("type") == "final" and e.get("text")), {})
        else:
            events = [e for e in map(self._suit, events) if e]
        engine = self.app.engine
        body = {"session": self.session, "reset": reset, "events": newest_partial_only(events),
                "health": {"running": engine.state == "running",
                           "expected": self.app.scheduler.expected()}}
        body.update(self._report(reset))
        # a picture goes with (never after) the status that names it, or phones ask too early
        for kind in ("logo", "submark"):
            wanted = (hub.status or {}).get(kind)
            if wanted and (kind in self.need or wanted != self.sent.get(kind)):
                image = self.app.logo(kind)
                if image:
                    body[kind] = {"url": wanted, "mime": image[1],
                                  "data": base64.b64encode(image[0]).decode("ascii")}
        reply = self._post(body)
        if reply.get("resync"):
            self._drop()
            return
        self.need = {kind for kind in ("logo", "submark") if reply.get("need_" + kind)}
        for kind in ("logo", "submark"):
            if kind in body:
                self.sent[kind] = body[kind]["url"]
        self.replaces = bool(reply.get("rejoin"))
        es = reply.get("viewers_es")  # an older relay does not say
        hub.remote_es = None if es is None else int(es)
        hub.remote = int(reply.get("viewers", 0))
        self.status = "connected"

    def _drop(self):
        if self.q is not None:
            self.app.pub_hub.unsubscribe(self.q)
            self.q = None
        self.app.pub_hub.remote = 0
        self.app.pub_hub.remote_es = 0

    def run_forever(self):
        while not self._quit.is_set():
            try:
                self.step()
            except Exception as e:  # noqa: BLE001  (keep trying whatever happens)
                if self.status == "connected" or self.status == "connecting":
                    print(f"[relay] {type(e).__name__}: {e}", file=sys.stderr)
                self.status = f"not connected ({e})"
                if self.conn:
                    self.conn.close()
                    self.conn = None
                self._drop()
                self._quit.wait(self.retry)
        self._drop()  # closed: stop collecting captions for it

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def close(self):
        self._quit.set()
