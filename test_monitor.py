"""
The website for every campus, on this computer, against made-up campuses and a stand-in for Planning Center.
  python test_monitor.py          the checks
  python test_monitor.py --look   serves it with made-up campuses at http://127.0.0.1:8090, without signing in
"""
import base64
import hashlib
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

import monitor
import push
import relay
import relay_host
import server
import service_log

KEY, TOKEN = "k" * 32, "t" * 32
TALK = [("Good morning, everyone. We are so glad you are here.", "Buenos días a todos. Nos alegra mucho que estén aquí."),
        ("Open your Bible with me to Luke, chapter two.", "Abran su Biblia conmigo en Lucas, capítulo dos."),
        ("The shepherds were just doing their job that night.", "Los pastores solo estaban haciendo su trabajo esa noche."),
        ("And that is exactly where the good news found them.", "Y es justo ahí donde los encontró la buena noticia.")]


def past(ident, start, avg, es, campus="", title="Waiting Well"):
    """A finished service, as a Mac sends it."""
    minute = int(start.timestamp() // 60)
    return {"summary": {"id": ident, "title": title, "series": "Advent", "start": start.isoformat(), "end": "", "rev": 1,
                        "ended": (start + timedelta(hours=1)).isoformat(), "scheduled": True, "campus": campus,
                        "minutes": [[minute + i, avg, round(avg * 1.1), es] for i in range(3)],
                        "vocab": {"names": ["Karen Holt"], "words": ["Zechariah"], "general": "Emmanuel"}},
            "captions": [{"t": start.timestamp() + 9 * i, "en": en, "es": sp} for i, (en, sp) in enumerate(TALK)]}


class Campus:
    """A Mac (without a model) and its relay."""

    def __init__(self, folder, name, title, version=None):
        (folder / name).mkdir()
        self.app = server.build(folder / name / "settings.json", logo_path=folder / name / "logo")
        self.app.s.update({"campus_name": title, "church_name": "Grace Church", "translate": "llm", "schedule_on": True,
                           "prompt": "Emmanuel, Habakkuk"})
        self.app.set_logo(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 150 40"><text y="28" font-size="26" '
                          b'fill="#fff" font-family="sans-serif">Grace</text></svg>')
        self.relay = relay.Relay(TOKEN, monitor=KEY)
        self.relay.services_dir = folder / name / "kept"
        self.relay.services_dir.mkdir()
        self.web = relay.serve(self.relay, ("127.0.0.1", 0))
        self.port = self.web.server_address[1]
        self.push = push.Pusher(self.app, f"http://127.0.0.1:{self.port}", TOKEN, heartbeat=0.05)

    def plan(self, start, title="The Light Has Come"):
        p = self.app.planning
        p.events = [{"id": "9", "plan": "7", "type": "3", "name": "Weekend", "title": title, "series": "Advent", "art": "",
                     "start": start.astimezone().isoformat(), "end": (start + timedelta(hours=1)).astimezone().isoformat()}]
        when = monitor.planning.time_key(p.events[0])
        p.rosters = {"7": [{"id": str(i), "name": n, "team": "1", "team_name": "Band", "position": r, "status": "C", "photo":
                            "https://example.org/private.jpg"} for i, (n, r) in enumerate((("Daniel Reyes", "Preacher"), ("Karen Holt", "Host")))]}
        self.app.s.set_internal(pco_added={f"7@{when}": ["0", "1"]})
        self.app.scheduler.tick = lambda: None

    def live(self):
        self.app.engine.state = "running"
        self.app.scheduler.inside = True
        self.app.engine.push_status()

    def say(self, i):
        en, es = TALK[i % len(TALK)]
        self.app.pub_hub.publish({"type": "final", "text": en, "id": i})
        n = self.app.pub_hub.seq
        self.app.pub_hub.publish({"type": "translation", "seq": n, "keys": [n], "text": es})
        self.app.engine.delays["en"].append(2.1)
        self.app.engine.delays["es"].append(4.3)


class Center:
    """Planning Center's sign-in and people search."""

    def __init__(self):
        self.people = {"11": "Sam Owner", "12": "Karen Holt", "13": "Priya Nair"}
        self.as_, self.org, self.change, self.asked, self.fail = "11", "500", {}, [], 0

    def __call__(self, req):
        url, self.asked = req.full_url, self.asked + [req]
        if self.fail:
            raise urllib.error.HTTPError(url, self.fail, "no", {}, io.BytesIO(b"{}"))
        if url == monitor.pco.TOKEN:
            sent = dict(urllib.parse.parse_qsl(req.data.decode()))
            assert sent["client_secret"] == "shh-secret" and self.challenge == base64.urlsafe_b64encode(
                hashlib.sha256(sent["code_verifier"].encode()).digest()).decode().rstrip("=")
            who = {"iss": "https://api.planningcenteronline.com", "aud": "client", "sub": self.as_, "name": self.people[self.as_],
                   "organization_id": self.org, "organization_name": "Grace Church", "nonce": self.nonce, "exp": time.time() + 3600,
                   **self.change}
            part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
            return io.BytesIO(json.dumps({"id_token": f"{part({})}.{part(who)}.sig", "access_token": "pc-access",
                                          "expires_in": 7200}).encode())
        assert url.startswith(monitor.PEOPLE) and req.headers["Authorization"] == "Bearer pc-access"
        want = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["where[search_name]"][0].lower()
        return io.BytesIO(json.dumps({"data": [{"id": i, "attributes": {"name": n, "birthdate": "1990-01-01"}}
                                               for i, n in self.people.items() if want in n.lower()]}).encode())


class Browser:
    def __init__(self, site, web, center):
        self.port, self.center, self.jar, self.site = web.server_address[1], center, {}, site

    def go(self, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        send = {"Cookie": "; ".join(f"{k}={v}" for k, v in self.jar.items()), **({"X-Requested-With": "monitor"} if body is not None else {}),
                **(headers or {})}
        conn.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), send)
        r = conn.getresponse()
        for c in r.headers.get_all("Set-Cookie") or []:
            assert "HttpOnly" in c and "SameSite=Lax" in c
            name, _, value = c.split(";")[0].partition("=")
            if value:
                self.jar[name] = value
            else:
                self.jar.pop(name, None)
        self.headers, data = r.headers, r.read()
        conn.close()
        return r.status, data.decode()

    def api(self, path, body=None, want=200):
        status, text = self.go(path, body)
        assert status == want, (path, status, text)
        return json.loads(text)

    def sign_in(self, person, start="/login"):
        """The whole trip through Planning Center. Returns the last answer."""
        status, text = self.go(start)
        if status != 302:
            return status, text
        asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.headers["Location"]).query))
        self.scope = asked["scope"]
        assert asked["redirect_uri"] == self.site.url + "/callback"
        self.center.as_, self.center.nonce, self.center.challenge = person, asked["nonce"], asked["code_challenge"]
        return self.go("/callback?" + urllib.parse.urlencode({"code": "abc", "state": asked["state"]}))


def checks(tmp):
    now = datetime.now().replace(microsecond=0)
    north, south = Campus(tmp, "north", "Apple Valley"), Campus(tmp, "south", "Hesperia")
    north.plan(now - timedelta(minutes=20))
    north.live()
    north.push.step()
    north.say(0)
    north.push.step()
    south.push.step()

    # ---- the relay gives its information only to the website ----
    def ask(path, headers):
        conn = http.client.HTTPConnection("127.0.0.1", north.port, timeout=5)
        conn.request("GET", path, headers=headers)
        r = conn.getresponse()
        return r.status, r.read()

    good = {"Authorization": f"Bearer {KEY}"}
    assert ask("/monitor/state", good)[0] == 200
    for bad in ({}, {"Authorization": f"Bearer {TOKEN}"}, {**good, "X-Forwarded-For": "1.2.3.4"}):
        assert ask("/monitor/state", bad)[0] == 404, bad
    assert relay.Relay(TOKEN).may_monitor(good) is False  # no key set up: closed
    assert ask("/monitor/service/../about", good)[0] == 404
    snap = json.loads(ask("/monitor/state", good)[1])
    about = snap["about"]
    assert [p["name"] for p in about["people"]] == ["Daniel Reyes", "Karen Holt"] and about["card"]["title"] == "The Light Has Come"
    assert snap["now"]["lag"] == 2.1 and snap["now"]["title"] == "The Light Has Come"
    for secret in (TOKEN, KEY, north.app.pin, "private.jpg", str(tmp)):
        assert secret not in json.dumps(snap), secret
    # what phones get is what it was
    st = north.relay.hub.status
    assert not {"about", "now"} & set(st)
    # kept over a restart
    again = relay.Relay(TOKEN, monitor=KEY)
    again.services_dir = north.relay.services_dir
    assert again._read_about() == about
    # a problem making the report never stops captions
    north.app.report_now = lambda: 1 / 0
    north.say(1)
    north.push.step()
    assert north.relay.hub.backlog[-1]["text"] == TALK[1][0] and north.relay.now is None
    del north.app.report_now
    north.push.step()
    # sent again only when it changes
    calls = []
    keep = north.relay._keep_about
    north.relay._keep_about = lambda a: (calls.append(a), keep(a))
    north.push.looked = -1e9
    north.push.step()
    assert not calls
    north.app.s.update({"hangover": 0.5})
    north.push.looked = -1e9
    north.push.step()
    assert calls[-1]["settings"]["hangover"] == 0.5

    # ---- past services ----
    sunday = now - timedelta(days=now.weekday() + 1)
    sunday = sunday.replace(hour=9, minute=0, second=0).astimezone()
    for c, n, es in ((north, 50, 10), (south, 20, 4)):
        for w in range(3):
            t = sunday - timedelta(weeks=w)
            c.relay.keep_service(past(f"{t:%Y%m%d-%H%M}", t, n, es))
    south.relay.services_dir.joinpath("20200101-0900.json").write_text("{broken")

    # ---- the website ----
    code, center = "c" * 43, Center()
    ports = tmp / "campuses.json"
    ports.write_text(json.dumps({"north": north.port, "south": south.port}))
    make = lambda: monitor.Site("http://127.0.0.1:1", "client", "shh-secret", KEY, tmp / "site", ports,
                                (monitor.digest(code), time.time() + 60), opener=center)
    monitor.FRESH = monitor.ROWS_FRESH = 0
    site = make()
    web = monitor.serve(site, ("127.0.0.1", 0))
    new = lambda: Browser(site, web, center)
    ident = f"{sunday:%Y%m%d-%H%M}"

    # nothing without signing in
    out = new()
    assert "Sign in with Planning Center" in out.go("/")[1]
    for path in ("/api/state", "/api/services", "/api/viewers", f"/download?campus=north&id={ident}", "/api/people",
                 f"/api/captions?campus=north&id={ident}", "/live/north/phone-events", "/live/north/phone", "/allow-search", "/nothing"):
        assert out.go(path)[0] == 401, path
    for path in ("/api/hide", "/api/people", "/logout"):
        assert out.go(path, {})[0] == 401, path
    # nobody is let in before there is an owner, or with a wrong or used link
    assert out.sign_in("11")[0] == 403 and not out.jar
    assert out.sign_in("11", "/claim?code=wrong")[0] == 403
    sam = new()
    assert sam.sign_in("11", f"/claim?code={code}")[0] == 302 and sam.scope == "openid"
    assert out.sign_in("12", f"/claim?code={code}")[0] == 403
    state = sam.api("/api/state")
    assert state["owner"] and state["me"] == "Sam Owner" and state["church"] == "Grace Church"
    assert "Content-Security-Policy" in sam.headers or sam.go("/")[0] == 200 and "script-src 'self'" in sam.headers["Content-Security-Policy"]

    # someone from the church who was not added, then added
    karen = new()
    status, text = karen.sign_in("12")
    assert status == 403 and "Karen Holt hasn&#x27;t been added" in text and not karen.jar, text
    assert sam.api("/api/find?q=kar") == {"can_search": False, "found": []}
    assert sam.api("/api/people", {"action": "add", "id": "12"}, 400)  # not found by a search
    other = new()
    assert other.sign_in("11")[0] == 302
    assert sam.sign_in("12", "/allow-search")[0] == 403  # another account
    assert sam.sign_in("11", "/allow-search")[0] == 302 and sam.scope == "openid people"
    assert sam.headers["Location"] == "/#sign-ins"
    got = sam.api("/api/find?q=kar")
    assert got["found"] == [{"id": "12", "name": "Karen Holt", "added": False}]  # no birthday
    assert not other.api("/api/find?q=kar")["can_search"]  # only where it was allowed
    assert [p["name"] for p in sam.api("/api/people", {"action": "add", "id": "12"})["people"]] == ["Sam Owner", "Karen Holt"]
    assert "pc-access" not in "".join(f.read_text() for f in (tmp / "site").iterdir())
    assert karen.sign_in("12")[0] == 302
    assert not karen.api("/api/state")["owner"]
    for path, body in (("/api/people", None), ("/api/find?q=sam", None), ("/allow-search", None), ("/api/people", {"action": "add", "id": "13"})):
        assert karen.go(path, body)[0] == 404, path
    # another church, a forged answer, a sign-in started in another browser, a post from another website
    center.org = "999"
    assert new().sign_in("12")[0] == 403
    center.org = "500"
    for change in ({"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "x"}, {"sub": "../1"}):
        center.change = change
        assert new().sign_in("12")[0] == 403, change
    center.change = {}
    a, b = new(), new()
    a.go("/login")
    asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(a.headers["Location"]).query))
    assert b.go("/callback?code=abc&state=" + asked["state"])[0] == 403 and not b.jar
    assert b.go("/callback?code=abc&state=")[0] == 403
    assert sam.go("/api/hide", {"campus": "south", "hidden": True}, {"X-Requested-With": "x"})[0] == 403

    # ---- the dashboard ----
    phone = north.relay.hub.subscribe(spanish=True)
    north.push.step(), south.push.step()
    by = lambda who: {c["id"]: c for c in who.api("/api/state")["campuses"]}
    n, s = by(sam)["north"], by(sam)["south"]
    assert (n["kind"], n["word"], n["name"], n["viewers"], n["viewers_es"]) == ("live", "Live", "Apple Valley", 1, 1), n
    assert n["title"] == "The Light Has Come" and n["small"].endswith("left") and 0 < n["frac"] < 1 and n["lag_es"] == 4.3
    assert (s["kind"], s["note"]) == ("ready", "No times scheduled yet"), s
    plans = {p["id"]: p for p in sam.api("/api/state")["plans"]}
    assert plans["north"]["general"] == "Emmanuel, Habakkuk" and plans["south"]["title"] == ""
    table = {r["name"]: r["cells"] for r in sam.api("/api/state")["settings"]}
    assert table["Pause that ends a sentence"] == ["0.5 s", "0.7 s"] and table["Model"][0] == "Large v3 Turbo"
    assert table["Version"][0] == server.__version__

    # live captions: the phone page, not counted as a phone
    assert sam.go("/live/north/phone?embed=en") == (200, server.VIEWER_HTML)
    conn = http.client.HTTPConnection("127.0.0.1", web.server_address[1], timeout=10)
    conn.request("GET", "/live/north/phone-events", headers={"Cookie": f"monitor={karen.jar['monitor']}"})
    feed = conn.getresponse()
    seen = b""
    while TALK[1][0].encode() not in seen:
        seen += feed.readline()
    assert north.relay.hub.count() == 1
    assert sam.go("/live/../phone")[0] == 404 and sam.go("/live/west/phone-events")[0] == 404

    # ---- past services and viewers ----
    rows = sam.api("/api/services?days=28")["services"]
    assert len(rows) == 6 and rows[0]["avg"] == (20 if rows[0]["campus"] == "south" else 50) and "vocab" not in rows[0]
    one = sam.api(f"/api/captions?campus=north&id={ident}")
    assert one["lines"][0]["es"] == TALK[0][1] and one["vocab"]["names"] == ["Karen Holt"]
    status, text = sam.go(f"/download?campus=north&id={ident}&lang=es")
    assert status == 200 and TALK[0][1] in text and TALK[0][0] not in text and "[9:00:00 AM]" in text, text
    assert "Espa%C3%B1ol.txt" in sam.headers["Content-Disposition"]
    for bad in ("campus=north&id=../about", "campus=west&id=" + ident, "campus=north&id=20200101-0900"):
        assert sam.go("/download?" + bad)[0] == 404, bad
    v = sam.api("/api/viewers?weeks=4")
    assert v["combined"]["avg"] == 35 and v["combined"]["week"] == 70 and v["combined"]["peak"] == 55, v
    assert [w["en"] + w["es"] for w in v["weeks"]].count(70) == 3 and len(v["weeks"]) == 4
    assert [t["name"] for t in v["table"]] == ["Apple Valley", "Hesperia"]
    assert max(w["es"] for w in sam.api("/api/viewers?weeks=4&campus=south")["weeks"]) == 4

    # ---- hiding a campus: for that person only, and out of the totals ----
    assert sam.api("/api/hide", {"campus": "south", "hidden": True}) == {"hidden": ["south"]}
    assert by(sam)["south"]["hidden"] and not by(karen)["south"]["hidden"]
    assert sam.api("/api/viewers?weeks=4")["combined"]["avg"] == 50
    assert {r["campus"] for r in sam.api("/api/services?days=0")["services"]} == {"north"}
    assert sam.api("/api/hide", {"campus": "nope", "hidden": True}, 400)

    # ---- a restart keeps people and sign-ins; a used link stays used ----
    site2 = make()
    assert site2.store.who(sam.jar["monitor"])[2]["hidden"] == ["south"] and not site2._claim_ok(code)
    assert sam.jar["monitor"] not in (tmp / "site" / "sessions.json").read_text()
    assert (tmp / "site" / "people.json").stat().st_mode & 0o777 == 0o600

    # ---- removing someone ends their visit, live captions included ----
    assert sam.api("/api/people", {"action": "remove", "id": "11"}, 400)
    sam.api("/api/people", {"action": "remove", "id": "12"})
    assert karen.go("/api/state")[0] == 401
    north.say(2)
    north.push.step()
    while feed.readline():
        pass  # ends by itself
    conn.close()
    assert sam.go("/logout", {})[0] == 200 and "monitor" not in sam.jar and sam.go("/api/state")[0] == 401
    assert "Sign in" in other.go("/logout", {})[1] or other.go("/api/state")[0] == 401
    north.relay.hub.unsubscribe(phone)
    center.fail = 500
    assert new().sign_in("11")[0] == 403

    # ---- a campus in trouble ----
    t = time.time()
    snap = north.relay.snapshot()
    view = lambda **more: monitor.campus_view("north", {**snap, **more}, t)
    gone = view(connected=False, seen=t - 300)
    assert gone["kind"] == "problem" and gone["title"].startswith("Not connected since") and "should be live" in gone["note"]
    quiet = {**snap["about"], "coming": []}
    assert view(connected=False, seen=t - 9000, about=quiet)["kind"] == "off"
    assert view(connected=False, seen=t - 300, about=quiet)["note"] == "Captions were live"
    stuck = view(now={**snap["now"], "state": "stopped", "error": "No audio device"})
    assert stuck["kind"] == "problem" and stuck["note"] == "No audio device"
    assert view(now={**snap["now"], "paused": True})["word"] == "Off"
    assert view(now=None, about=None)["note"].startswith("Update SundayBridge")
    ports.write_text(json.dumps({"north": 1}))
    assert site.every("state", 0) == {"north": {"error": "down"}}
    assert monitor.campus_view("north-side", {"error": "old"}, t)["name"] == "North Side"
    web.shutdown()
    print("website ok")


def host_checks(tmp):
    """Setting it up on the server."""
    ran = []

    def host(*argv, stdin=""):
        out, sys.stdout = sys.stdout, io.StringIO()
        try:
            relay_host.main(list(argv), tmp / "conf", tmp / "Caddyfile", tmp, lambda *c, check=True: ran.append(c),
                            lambda u: True, io.StringIO(stdin))
            return json.loads(sys.stdout.getvalue())
        finally:
            sys.stdout = out

    folder, given = tmp / "captions-monitor", json.dumps({"client_id": "client-123", "client_secret": "secret-456"})

    def refused(*argv, stdin=given):
        try:
            host(*argv, stdin=stdin)
        except SystemExit as e:
            return str(e)
        raise AssertionError(argv)

    assert "Set up a campus first" in refused("site", "monitor.c.example.org")
    host("add", "north", "c.example.org")
    assert "the first time" in refused("site", "monitor.c.example.org", stdin='{}')
    assert "captions-monitor" not in str(ran) and "monitor" not in (tmp / "Caddyfile").read_text()
    read = (folder / "read.env").read_text()
    assert refused("site", "c.example.org") and refused("site", "nonsense")
    assert "copied whole" in refused("site", "monitor.c.example.org", stdin='{"client_id": "a\\nX=1", "client_secret": "secret-456"}')
    done = host("site", "monitor.c.example.org", stdin=given)
    assert done["site"] == "https://monitor.c.example.org/" and "secret" not in json.dumps(done)
    env = dict(x.split("=", 1) for x in (folder / "site.env").read_text().splitlines())
    assert env["CLAIM_HASH"] == monitor.digest(done["claim"].split("code=")[1]) and env["PCO_CLIENT_SECRET"] == "secret-456"
    assert ("systemctl", "restart", "captions-monitor") in ran and "secret-456" not in str(ran)
    # again with both left blank: the saved ones stay, whoever is the owner stays, and only the address can change
    blank = json.dumps({"client_id": "", "client_secret": ""})
    assert host("site", "new.c.example.org", stdin=blank) == {"site": "https://new.c.example.org/", "claim": ""}
    host("site", "monitor.c.example.org", stdin=blank)
    assert dict(x.split("=", 1) for x in (folder / "site.env").read_text().splitlines()) == env
    for f in ("site.env", "read.env"):
        assert (folder / f).stat().st_mode & 0o777 == 0o600
    # another campus keeps the website, its key and its registration; the captions' address stays first
    host("add", "south", "c.example.org")
    assert (folder / "read.env").read_text() == read and dict(
        x.split("=", 1) for x in (folder / "site.env").read_text().splitlines()) == env
    text = (tmp / "Caddyfile").read_text()
    assert text.startswith("c.example.org {") and "monitor.c.example.org {\n\treverse_proxy 127.0.0.1:8090" in text
    import deploy_relay
    assert deploy_relay.read_droplet("north\n---\n" + text) == (["north"], "c.example.org")
    ports = (folder / "campuses.json").read_text()
    assert set(json.loads(ports)) == {"north", "south"} and "TOKEN" not in ports
    host("remove", "south", "c.example.org")
    assert set(json.loads((folder / "campuses.json").read_text())) == {"north"}

    # from the app: the secret goes in on stdin, never in a command
    import subprocess
    import relay_setup
    sent = []

    def droplet(cmd, **kw):
        sent.append((cmd, kw.get("input")))
        out = "north\n---\nc.example.org {\n}\n" if cmd[-1] == deploy_relay.LOOK else '{"site": "https://m.c.example.org/", "claim": "x"}'
        return subprocess.CompletedProcess(cmd, 0, out, "")

    setup = relay_setup.Setup(tmp, droplet)
    ask = {"host": "203.0.113.5", "address": "https://m.c.example.org/", "client_id": "client-123", "client_secret": "secret-456"}
    setup.site(ask)
    setup.thread.join(10)
    assert setup.status()["done"]["site"] == "https://m.c.example.org/", setup.status()
    assert "secret-456" not in str([c for c, _ in sent]) and "secret-456" in sent[-1][1]
    for bad in ({"address": "c.example.org"}, {"address": "x; reboot"}, {"client_secret": ""}):
        try:
            setup.site({**ask, **bad})
            raise AssertionError(bad)
        except ValueError:
            pass

    # only the website: nothing else restarts, and a version that does not fit the server changes nothing
    from pathlib import Path
    root, here = tmp / "site", Path(__file__).resolve().parent
    (root / "opt/captions").mkdir(parents=True)
    (root / "bin").mkdir()
    for f in deploy_relay.FILES:
        (root / "opt/captions" / f).write_bytes((here / f).read_bytes())
    (root / "bin/systemctl").write_text(f'#!/bin/sh\necho "$@" >> "{root}/ran"\n')
    (root / "bin/curl").write_text('#!/bin/sh\ncase "$*" in *healthz*) exit 0;; esac\nexec /usr/bin/curl "$@"\n')
    for f in ("systemctl", "curl"):
        (root / "bin" / f).chmod(0o755)

    def server(cmd, **kw):
        cmd = [c for c in cmd if c not in ("-o", "BatchMode=yes", "ConnectTimeout=15")]
        kw.pop("timeout", None)
        if cmd[0] == "scp":
            cmd = ["cp", *cmd[2:-1], str(root) + cmd[-1].split(":")[1]]
        else:
            cmd = ["bash", "-c", cmd[2].replace("/opt/", f"{root}/opt/")]
        return subprocess.run(cmd, env={**os.environ, "ROOT": str(root), "PATH": f"{root}/bin:" + os.environ["PATH"]}, **kw)

    (root / "opt/captions/monitor_page.py").write_text("old")
    setup = relay_setup.Setup(tmp, server)
    setup.site_update({"host": "203.0.113.5"})
    setup.thread.join(30)
    assert setup.status()["done"] == {"site_updated": True}, setup.status()
    assert (root / "opt/captions/monitor_page.py").read_bytes() == (here / "monitor_page.py").read_bytes()
    assert (root / "ran").read_text() == "restart captions-monitor\n"
    (root / "opt/captions/service_log.py").unlink()
    setup.site_update({"host": "203.0.113.5"})
    setup.thread.join(30)
    assert "Set up this campus" in setup.status()["error"] and (root / "ran").read_text().count("restart") == 1, setup.status()

    # what it does to a server, and undoing it, in a folder that stands in for the server
    def shell(script):
        for place in ("/opt/", "/etc/"):
            script = script.replace(place, f"{root}{place}")
        return subprocess.run(["bash", "-s"], input=script, text=True, check=True, capture_output=True,
                              env={**os.environ, "PATH": f"{root}/bin:" + os.environ["PATH"]}).stdout

    root = tmp / "droplet"
    was = {"opt/captions/relay.py": "old relay", "opt/captions/server.py": "old server", "etc/caddy/Caddyfile": "old caddy",
           "etc/systemd/system/captions-relay@.service": "old unit", "etc/captions-relay/north.env": "key",
           "etc/captions-relay/south.env": "key", "bin/systemctl": f'#!/bin/sh\necho "$@" >> "{root}/ran"\n'}
    for name, text in was.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    (root / "bin/systemctl").chmod(0o755)
    shell(deploy_relay.KEEP)
    assert not (root / "ran").exists() and all((root / n).read_text() == t for n, t in was.items())  # only a copy so far
    for name in ("opt/captions/relay.py", "opt/captions/monitor.py", "etc/caddy/Caddyfile", "etc/captions-monitor/site.env",
                 "etc/systemd/system/captions-relay@.service", "etc/systemd/system/captions-monitor.service"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("new")
    shell(deploy_relay.KEEP)  # run again: the first copy stays
    assert "back to how it was" in subprocess.run(["bash", str(root / "opt/captions-before/undo.sh")], text=True, check=True,
        capture_output=True, env={**os.environ, "PATH": f"{root}/bin:" + os.environ["PATH"]}).stdout
    assert all((root / n).read_text() == t for n, t in was.items())
    assert not list(root.glob("opt/captions/monitor.py")) and not (root / "etc/captions-monitor/site.env").exists()
    did = (root / "ran").read_text()
    assert all(f"restart {u}" in did for u in ("captions-relay@north", "captions-relay@south", "caddy")), did
    print("website setup ok")


def look(tmp):
    now = datetime.now().replace(microsecond=0)
    made = [Campus(tmp, n, t) for n, t in (("apple-valley", "Apple Valley"), ("hesperia", "Hesperia"), ("victorville", "Victorville"), ("test", "Test Mac"))]
    for i, (c, size) in enumerate(zip(made, (70, 25, 40, 2))):
        c.plan(now - timedelta(minutes=25) if i < 2 else now + timedelta(days=2))
        for w in range(1, 12):
            t = (now - timedelta(days=now.weekday() + 1, weeks=w - 1)).replace(hour=9, minute=0, second=0).astimezone()
            n = max(1, size - w + (w * 7) % 5)
            c.relay.keep_service(past(f"{t:%Y%m%d-%H%M}", t, n, round(n * .2), c.app.s.d["campus_name"]))
        for k in range(size if i < 2 else 0):
            c.relay.hub.subscribe(spanish=k % 5 == 0)
        if i < 2:
            c.live()
    drop = "--drop" in sys.argv
    if drop:
        made[1].push.step()
        made[1].push.step()

    def run():
        i = 0
        while True:
            i += 1
            for k, c in enumerate(made):
                if drop and k == 1:
                    made[1].relay.seen = time.monotonic() - 400
                    made[1].relay.seen_at = time.time() - 400
                    continue
                if k < 2 and i % 8 == 0:
                    c.say(i // 8 + k)
                c.app.engine.spoke_at = time.time()
                c.push.step()
            time.sleep(0.3)

    threading.Thread(target=run, daemon=True).start()
    (tmp / "campuses.json").write_text(json.dumps({c: m.port for c, m in zip(("apple-valley", "hesperia", "victorville", "test"), made)}))
    center = Center()
    site = monitor.Site("http://127.0.0.1:8090", "client", "x", KEY, tmp / "site", tmp / "campuses.json", opener=center, demo=True)
    site.store.search["demo"] = ("pc-access", time.time() + 7200, {})
    monitor.serve(site, ("127.0.0.1", 8090))
    print("Made-up campuses at http://127.0.0.1:8090   Ctrl-C to stop.", flush=True)
    while True:
        time.sleep(60)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp_:
        if "--look" in sys.argv:
            look(Path(tmp_))
        for work in (checks, host_checks):
            folder = Path(tmp_) / work.__name__
            folder.mkdir()
            work(folder)
