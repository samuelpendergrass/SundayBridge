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


def member(i, name, position, team="900", status="C"):
    return {"id": "pp" + i + position, "attributes": {"name": name, "team_position_name": position, "status": status,
                                                    "photo_thumbnail": "https://example.test/p.jpg"},
            "relationships": {"person": {"data": {"type": "Person", "id": i}},
                              "team": {"data": {"type": "Team", "id": team}}}}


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
            "/service_types/10/teams": [{"id": "900", "attributes": {"name": "Platform"}}],
            "/service_types/11/teams": [],
            "/service_types/10/plans/100/team_members": [],
            "/service_types/11/plans/110/team_members": [],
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
            path = url.path[len("/services/v2"):]
            if path not in self.data:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"{}"))
            body = {"data": self.data[path], "links": {}}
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

# ---- names for the transcription prompt --------------------------------------
team = [member("1", "Alice Ames", "Vocals"), member("2", "Bob Brandt", "Vocals"),
        member("3", "Cara Cole", "Teaching"), member("4", "Dan Dorsey", "Host"),
        member("5", "Eve Eng", "Prayer"), member("6", "Finn Fox", "Keys"),
        member("7", "Gail Gray", "Drums", status="D")]
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    app = server.build(tmp / "settings.json", logpath=tmp / "t.jsonl", logo_path=tmp / "logo")
    fake, store, s = Fake(), Store(), app.s
    store.tok = {"access_token": "a1", "refresh_token": "r1", "expires_at": 9e12}
    two = lambda plan_id, days: [when(plan_id + "a", "service", days, 17, 18),
                                 when(plan_id + "b", "service", days, 19, 20)]
    fake.data.update({"/service_types/10/plans": [plan("100", 7), plan("102", 14)],
                      "/service_types/10/plans/100/plan_times": two("p1", 7),
                      "/service_types/10/plans/102/plan_times": two("p2", 14),
                      "/service_types/10/plans/100/team_members": team,
                      "/service_types/10/plans/102/team_members": team})
    p = app.planning
    p.session, p.now = pco.Session(store, fake), lambda: NOW
    s.update({"pco_client_id": "c"})
    p.action({"action": "link", "id": "st:10", "name": "Sunday"})
    first, second = planning.time_key(p.events[0]), planning.time_key(p.events[1])
    n = p.status()["names"]
    assert n["plan"] == "100" and [t["key"] for t in n["times"]] == ["p1a", "p1b"] and n["chosen"] == []
    assert "Gail Gray" not in [r["name"] for r in n["scheduled"]]  # declined
    assert n["scheduled"][0]["team_name"] == "Platform" and s.d["prompt_names"] == ""

    def put(i, position, times, plan_id="100"):
        p.action({"action": "name_set", "plan": plan_id, "id": i, "team": "900",
                  "position": position, "times": [service(t, plan_id)["id"] for t in times]})

    def service(when_key, plan_id):
        return next(e for e in p._services(plan_id).values() if planning.time_key(e) == when_key)

    def names(when_key, plan_id="100"):
        e = service(when_key, plan_id)
        return [x["name"] for x in p._chosen(e, when_key)]

    put("3", "Teaching", [first, second])
    put("1", "Vocals", [first])   # a different singer at each service
    put("2", "Vocals", [second])
    assert names(first) == ["Cara Cole", "Alice Ames"] and names(second) == ["Cara Cole", "Bob Brandt"]
    assert s.d["prompt_names"] == "Names: Cara Cole, Alice Ames."
    assert "Alice" not in (tmp / "settings.json").read_text()  # only ids are saved there

    # the next week fills itself, each singer at their own service
    assert names(first, "102") == ["Cara Cole", "Alice Ames"], names(first, "102")
    assert names(second, "102") == ["Cara Cole", "Bob Brandt"], names(second, "102")

    # unticking a service takes them off that one only, and nobody takes the place
    put("3", "Teaching", [second])
    assert names(first) == ["Alice Ames"] and names(second) == ["Cara Cole", "Bob Brandt"]
    assert names(first, "102") == ["Cara Cole", "Alice Ames"]  # this plan only
    put("3", "Teaching", [first, second])
    assert sorted(names(first)) == ["Alice Ames", "Cara Cole"]

    # a substitute takes a remembered position
    fake.data["/service_types/10/plans/102/team_members"] = [member("8", "Hal Hart", "Teaching")] + team[:2]
    assert p.sync() and names(first, "102") == ["Hal Hart", "Alice Ames"], names(first, "102")

    # five at most per service, and a refusal changes nothing
    for i, position in (("4", "Host"), ("5", "Prayer"), ("6", "Keys")):
        put(i, position, [first])
    assert len(names(first)) == 5
    before = names(second)
    try:
        put("2", "Vocals", [first, second])
        raise AssertionError("sixth name")
    except ValueError as e:
        assert "5 names" in str(e)
    assert names(second) == before and len(names(first)) == 5
    p.action({"action": "name_remove", "plan": "100", "id": "5"})
    assert len(names(first)) == 4
    p.action({"action": "name_forget", "type": "10", "team": "900", "position": "Keys"})
    assert "Finn Fox" not in names(first, "102")

    # the prompt follows the service that is on
    start = planning.parse_time(p.events[0]["start"])
    p.now = lambda: start
    p.apply_names()
    assert "Alice Ames" in s.d["prompt_names"] and "Bob" not in s.d["prompt_names"]
    p.now = lambda: start + timedelta(hours=1, minutes=30)  # first is over, second not yet begun
    p.apply_names()
    assert "Bob Brandt" in s.d["prompt_names"] and "Alice" not in s.d["prompt_names"]

    # team lists failing keeps the saved ones and the times; a restart keeps the names
    p.now = lambda: NOW
    saved = fake.data.pop("/service_types/10/plans/100/team_members")
    real = p.session.opener

    def forbidding(req):
        if "team_members" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 403, "no", {}, io.BytesIO(b"{}"))
        return real(req)

    p.session.opener = forbidding
    assert p.sync() and "403" in p.names_error and len(names(first)) == 4 and len(p.events) == 4
    s.d["prompt_names"] = ""
    again = planning.Planning(s, tmp / "pco_times.json", p.session, p.now)
    assert "Alice Ames" in s.d["prompt_names"]
    p.action({"action": "disconnect"})
    assert s.d["prompt_names"] == ""


def names_app(tmp):
    """One plan with two services and five people, linked and read once."""
    app = server.build(tmp / "settings.json", logpath=tmp / "t.jsonl", logo_path=tmp / "logo")
    fake, store, p = Fake(), Store(), app.planning
    store.tok = {"access_token": "a1", "refresh_token": "r1", "expires_at": 9e12}
    fake.data.update({"/service_types/10/plans": [plan("100", 7)],
                      "/service_types/10/plans/100/plan_times": [when("t1", "service", 7, 17, 18),
                                                                 when("t2", "service", 7, 19, 20)],
                      "/service_types/10/plans/100/team_members": team})
    p.session, p.now = pco.Session(store, fake), lambda: NOW
    app.s.update({"pco_client_id": "c"})
    p.action({"action": "link", "id": "st:10", "name": "Sunday"})
    return app, fake, p


def names_of(p, ident):
    e = next(e for e in p.events if e["id"] == ident)
    return [x["name"] for x in p._chosen(e, planning.time_key(e))]


# ---- a service time that moves keeps the names added to it by hand -------------
with tempfile.TemporaryDirectory() as tmp:
    app, fake, p = names_app(Path(tmp))
    pick = lambda i, position, idents: p.action({
        "action": "name_set", "plan": "100", "id": i, "team": "900", "position": position,
        "times": [t["key"] for t, e in zip(p.names_status()["times"], p.events) if e["id"] in idents]})
    pick("1", "Vocals", ["t1"])
    pick("2", "Vocals", ["t2"])
    pick("3", "Teaching", ["t1", "t2"])
    p.action({"action": "name_remove", "plan": "100", "id": "3"})
    pick("3", "Teaching", ["t1"])  # taken off, then put back by hand on one
    # the first moves to where the second was, and the second moves later
    fake.data["/service_types/10/plans/100/plan_times"] = [when("t1", "service", 7, 19, 20),
                                                           when("t2", "service", 7, 21, 22)]
    assert p.sync()
    assert sorted(names_of(p, "t1")) == ["Alice Ames", "Cara Cole"], names_of(p, "t1")
    assert names_of(p, "t2") == ["Bob Brandt"], names_of(p, "t2")
    assert "Alice Ames" in app.s.d["prompt_names"]

# two services at the same day and time are still told apart
with tempfile.TemporaryDirectory() as tmp:
    app, fake, p = names_app(Path(tmp))
    fake.data["/service_types/10/plans/100/plan_times"] = [when("t1", "service", 7, 17, 18),
                                                           when("t2", "service", 14, 17, 18)]
    assert p.sync() and [t["current"] for t in p.names_status()["times"]] == [True, False]
    p.action({"action": "name_set", "plan": "100", "id": "4", "team": "900", "position": "Host",
              "times": [p.names_status()["times"][0]["key"]]})
    assert names_of(p, "t1") == ["Dan Dorsey"] and app.s.d["prompt_names"] == "Names: Dan Dorsey."

# names saved by 1.70 and earlier (by plan, day and time) are carried over, before any refresh
with tempfile.TemporaryDirectory() as tmp:
    app, fake, p = names_app(Path(tmp))
    one, two_ = (planning.time_key(e) for e in p.events)
    app.s.set_internal(pco_slots={f"10@{one}": [{"team": "900", "position": "Teaching", "person": "3"}]},
                       pco_added={f"100@{one}": ["1"], f"100@{two_}": ["2"], "999@Sun 09:00": ["5"]},
                       pco_removed={f"100@{one}": ["3"]})
    again = planning.Planning(app.s, p.path, p.session, p.now)
    assert app.s.d["pco_added"] == {"t1": ["1"], "t2": ["2"], "999@Sun 09:00": ["5"]}, app.s.d["pco_added"]
    assert app.s.d["pco_removed"] == {"t1": ["3"]}
    assert json.loads((Path(tmp) / "settings.json").read_text())["pco_added"]["t1"] == ["1"]
    fake.data["/service_types/10/plans/100/plan_times"] = [when("t1", "service", 7, 16, 17),
                                                           when("t2", "service", 7, 19, 20)]
    assert again.sync() and names_of(again, "t1") == ["Alice Ames"] and names_of(again, "t2") == ["Bob Brandt"]
    # without the saved times there is nothing to match against until the first refresh
    app.s.set_internal(pco_added={f"100@{two_}": ["4"]}, pco_removed={})
    p.path.unlink()
    again = planning.Planning(app.s, p.path, p.session, p.now)
    assert app.s.d["pco_added"] == {f"100@{two_}": ["4"]}
    assert again.sync() and app.s.d["pco_added"] == {"t2": ["4"]}


# ---- a one-off plan deleted in Planning Center doesn't hold up the rest -----------
with tempfile.TemporaryDirectory() as tmp:
    app, fake, p = names_app(Path(tmp))
    one_off = "/service_types/12/plans/120"
    fake.data[one_off] = plan("120", 1)
    p.action({"action": "add_plan", "id": "120", "type": "12", "name": "Conference"})
    assert [e["id"] for e in p.events] == ["t4", "t1", "t2"] and p.status()["notice"] == ""
    gone = {k: fake.data.pop(k) for k in (one_off, one_off + "/plan_times")}
    fake.data["/service_types/10/plans/100/plan_times"] = [when("t1", "service", 7, 16, 17)]
    assert p.sync() and not p.error, p.error
    assert [e["id"] for e in p.events] == ["t1"] and p.events[0]["start"].endswith("T16:00:00+00:00")
    said = p.status()
    assert "Conference" in said["notice"] and said["plans"][0]["missing"] and said["error"] == ""
    # Planning Center being down is not the same as the plan being gone
    fake.down = True
    assert not p.sync() and len(p.events) == 1 and "offline" in p.error
    fake.down = False
    # one that comes back is used again
    fake.data.update(gone)
    assert p.sync() and p.status()["notice"] == "" and "t4" in [e["id"] for e in p.events]
    # deleted while its captions are on: they aren't cut off
    for k in gone:
        fake.data.pop(k)
    p.now = lambda: planning.parse_time(iso(1, 20))
    assert p.sync() and "t4" in [e["id"] for e in p.events] and p.status()["notice"]
    p.now = lambda: NOW
    p.action({"action": "remove_plan", "id": "120"})
    assert p.status()["notice"] == "" and not p.error


# ---- relay setup warns before it can harm another campus ----------------------
seen = "applevalley\nnorth\n---\ncaptions.example.org {\n\tredir /north /north/ 308\n}\n"
camps, dom = deploy_relay.read_droplet(seen)
assert camps == ["applevalley", "north"] and dom == "captions.example.org"
assert deploy_relay.read_droplet("---\n:80 {\n}\n") == ([], "")
mine = "https://captions.example.org/applevalley"
check = lambda name, domain=dom, flags=(), link=mine: deploy_relay.dangers(name, domain, set(flags), camps, dom, link)
assert not check("applevalley") and not check("south")
assert "ALREADY EXISTS" in check("north")[0] and "ALREADY EXISTS" in check("applevalley", link="")[0]
assert "ALREADY EXISTS" in check("applevalley", flags=["--other-mac"])[0]
assert "BREAKS" in check("south", "new.example.org")[0]
assert "REMOVES" in check("north", flags=["--remove"])[0]
assert deploy_relay.confirm("north", ["x"], lambda q: " north ") and not deploy_relay.confirm("north", ["x"], lambda q: "y")

print("planning ok")
