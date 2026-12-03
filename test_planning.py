"""Planning Center against a stand-in: sign-in, picking, times, failures. Run: python test_planning.py"""
import base64
import hashlib
import io
import json
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import deploy_relay
import pco
import planning
import server

NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


def iso(days, hour):
    return (NOW.replace(hour=hour) + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    tok = None

    def load(self):
        return self.tok

    def save(self, tok):
        self.tok = dict(tok)

    def clear(self):
        self.tok = None


def folder(i, name, parent=None):
    rel = {"parent": {"data": {"type": "Folder", "id": parent} if parent else None}}
    return {"id": i, "attributes": {"name": name}, "relationships": rel}


def plan(i, days):
    return {"id": i, "attributes": {"dates": f"in {days} days", "sort_date": iso(days, 17), "title": ""}}


def when(i, kind, days, a, b):
    return {"id": i, "attributes": {"time_type": kind, "starts_at": iso(days, a), "ends_at": iso(days, b)}}


class Fake:
    """Stands in for api.planningcenteronline.com."""

    def __init__(self):
        self.posts, self.down, self.challenge, self.n = [], False, "", 0
        self.data = {
            "/folders": [folder("1", "Apple Valley")],
            "/folders/1/folders": [folder("2", "Students", "1")],
            "/folders/2/folders": [],
            "/service_types": [folder("10", "Sunday", "1"), folder("11", "Youth", "2"),
                               folder("12", "Elsewhere")],
            "/service_types/10/plans": [plan("100", 3), plan("101", 90)],
            "/service_types/11/plans": [plan("110", 6)],
            "/service_types/12/plans": [plan("120", 1)],
            "/service_types/10/plans/100/plan_times": [when("t1", "rehearsal", 3, 15, 16),
                                                       when("t2", "service", 3, 17, 18)],
            "/service_types/11/plans/110/plan_times": [when("t3", "service", 6, 2, 3)],
            "/service_types/12/plans/120/plan_times": [when("t4", "other", 1, 20, 21)],
        }

    def __call__(self, req):
        url = urllib.parse.urlsplit(req.full_url)
        assert url.hostname == pco.HOST
        if self.down:
            raise urllib.error.URLError("offline")
        if req.get_method() == "POST":
            f = dict(urllib.parse.parse_qsl(req.data.decode()))
            assert url.path == "/oauth/token" and "client_secret" not in f
            if f["grant_type"] == "authorization_code":
                digest = hashlib.sha256(f["code_verifier"].encode()).digest()
                assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == self.challenge
            self.posts.append(f)
            self.n += 1
            body = {"access_token": f"a{self.n}", "refresh_token": f"r{self.n}", "expires_in": 7200}
        else:
            assert req.get_method() == "GET" and req.headers["Authorization"].startswith("Bearer a")
            body = {"data": self.data[url.path[len("/services/v2"):]], "links": {}}
        return io.BytesIO(json.dumps(body).encode())


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    app = server.build(tmp / "settings.json", logpath=tmp / "t.jsonl", logo_path=tmp / "logo")
    fake, store, s = Fake(), Store(), app.s
    p = app.planning
    p.session, p.now = pco.Session(store, fake), lambda: NOW
    pub, op = server.serve(app, ("127.0.0.1", 0), ("127.0.0.1", 0))
    base = f"http://localhost:{op.server_address[1]}"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    pin = {"Authorization": "Basic " + base64.b64encode(f"operator:{app.pin}".encode()).decode()}

    def call(path, headers):
        try:
            with opener.open(urllib.request.Request(base + path, headers=headers), timeout=5) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    # sign-in: starting needs the PIN; the way back needs the one-time state
    s.update({"pco_client_id": "client123"})
    assert call("/pco/login", {})[0] == 401
    code, headers, _ = call("/pco/login", pin)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(headers["Location"]).query))
    assert code == 302 and q["code_challenge_method"] == "S256" and "client_secret" not in q
    assert q["redirect_uri"] == base + "/pco/callback" and q["scope"] == "services"
    fake.challenge = q["code_challenge"]
    assert "wasn&#" not in call("/pco/callback?code=x&state=wrong", {})[2] and not store.tok
    assert "Connected" in call(f"/pco/callback?code=x&state={q['state']}", {})[2]
    assert store.tok["refresh_token"] == "r1"
    assert "didn't finish" in call(f"/pco/callback?code=x&state={q['state']}", {})[2]  # used once
    assert "r1" not in (tmp / "settings.json").read_text()

    # a folder takes in service types in its subfolders, and nothing outside it
    p.action({"action": "link", "id": "folder:1", "name": "Apple Valley"})
    assert [e["id"] for e in p.events] == ["t2", "t3"], (p.events, p.error)  # no rehearsal, no far plan
    start, stop = p.windows()[0]
    assert start == planning.local(iso(3, 17)) - timedelta(minutes=15)
    assert stop == planning.local(iso(3, 18)) + timedelta(minutes=15)

    # one-off plan with only an "other" time
    p.action({"action": "add_plan", "id": "120", "type": "12", "name": "Conference"})
    assert [e["id"] for e in p.events] == ["t4", "t2", "t3"]
    p.action({"action": "skip", "id": "t4"})
    assert len(p.windows()) == 2 and p.status()["events"][0]["skipped"]

    # the schedule uses them
    s.update({"schedule_on": True})
    app.scheduler.now = lambda: planning.local(iso(3, 17))
    assert app.scheduler.status().startswith("Scheduled now")

    # an expired token is renewed, and the new refresh token kept
    p.session._tok["expires_at"] = 0
    assert p.sync() and fake.posts[-1]["grant_type"] == "refresh_token" and store.tok["refresh_token"] == "r2"

    # offline: the saved times stay, also after a restart
    fake.down = True
    assert not p.sync() and len(p.events) == 3 and "offline" in p.error
    assert len(planning.Planning(s, tmp / "pco_times.json", p.session).events) == 3
    fake.down = False

    # a plan removed mid-service doesn't cut captions off; at other times it goes
    fake.data["/service_types/10/plans"] = []
    p.now = lambda: planning.parse_time(iso(3, 17))
    assert p.sync() and "t2" in [e["id"] for e in p.events]
    p.now = lambda: NOW
    assert p.sync() and "t2" not in [e["id"] for e in p.events]

    for bad in ({"action": "link", "id": "../x"}, {"action": "add_plan", "id": "1", "type": "a"}):
        try:
            p.action(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    p.action({"action": "disconnect"})
    assert store.tok is None and p.windows() == []
    pub.shutdown()
    op.shutdown()

# every module of ours that the droplet imports is copied to it
here = Path(__file__).parent
need, todo = set(), ["relay.py", "relay_host.py"]
while todo:
    f = todo.pop()
    need.add(f)
    for name in re.findall(r"^\s*(?:import|from) (\w+)", (here / f).read_text(), re.M):
        if (here / f"{name}.py").exists() and f"{name}.py" not in need:
            todo.append(f"{name}.py")
assert need <= set(deploy_relay.FILES), need - set(deploy_relay.FILES)
print("planning ok")
