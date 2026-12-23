"""Mac to relay to phone, all on this computer. No model needed.   Run: python test_relay.py"""
import json
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import deploy_relay
import push
import relay
import relay_host
import server

TOKEN = "t" * 32


def get(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def lines(hub):
    return [(e["seq"], e["text"]) for e in hub.backlog]


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    app = server.build(tmp / "s.json", logpath=tmp / "t.jsonl", logo_path=tmp / "logo")
    clock = [100.0]
    r = relay.Relay(TOKEN, clock=lambda: clock[0])
    web = relay.serve(r, ("127.0.0.1", 0))
    base = f"http://127.0.0.1:{web.server_address[1]}"
    p = push.Pusher(app, base, TOKEN, heartbeat=0.05)

    assert get(base, "/mac-health") == (503, b"the Mac is not connected")
    app.engine.state = "running"
    app.engine.push_status()
    app.pub_hub.publish({"type": "final", "text": "Before connecting.", "id": 1})
    p.step()
    assert lines(r.hub) == [(1, "Before connecting.")] and r.hub.status["live"]
    assert get(base, "/mac-health") == (200, b"ok")
    assert app.pub_hub.count() == 0  # the feed itself is not a viewer

    phone = r.hub.subscribe()
    app.pub_hub.publish({"type": "partial", "text": "old", "id": 2})
    app.pub_hub.publish({"type": "partial", "text": "new", "id": 2})
    app.pub_hub.publish({"type": "final", "text": "Second line.", "id": 2})
    p.step()
    got = []
    while not phone.empty():
        got.append(phone.get())
    assert [e["text"] for e in got if e["type"] == "partial"] == ["new"]
    assert lines(r.hub)[-1] == (2, "Second line.") and app.pub_hub.count() == 1
    assert app.pub_hub.count_es() == 0
    spanish = r.hub.subscribe(spanish=True)  # a phone on the public link showing Spanish
    local = app.pub_hub.subscribe(spanish=True)  # and one on the church network
    p.step()
    assert (app.pub_hub.count(), app.pub_hub.count_es()) == (3, 2)
    app.pub_hub.remote_es = None  # an older relay does not say: the split is not known
    assert app.pub_hub.count_es() is None
    r.hub.unsubscribe(spanish)
    app.pub_hub.unsubscribe(local)
    p.step()
    assert (app.pub_hub.count(), app.pub_hub.count_es()) == (1, 0)

    # a finished line that is put right keeps its place, also when everything is sent again
    assert p.replaces
    app.pub_hub.publish({"type": "final", "text": "Second line and more.", "id": 3, "seq": 2, "rejoin": True})
    p.step()
    assert lines(r.hub) == [(1, "Before connecting."), (2, "Second line and more.")], lines(r.hub)
    r.hub.forget_lines()
    for ev in list(app.pub_hub.backlog):
        r.hub.publish(ev)
    assert lines(r.hub) == [(1, "Before connecting."), (2, "Second line and more.")], lines(r.hub)
    # an older relay's phone page can't do that: it gets the last words as a small line of its own
    line = {"seq": 2, "text": "I know of who you are."}
    ends = [push.loose_end({"seq": 2, "id": 9, "text": t}, line) for t in
            ("I know of who you were.", "I know of who you are, my friend.", "I know of who you are,")]
    assert [e and (e["seq"], e["text"]) for e in ends] == [(2.5, "were."), (2.5, "my friend."), None], ends
    p.replaces = False
    assert p._suit({"type": "final", "text": "Second line and more of it.", "id": 4, "seq": 2, "rejoin": True}) == {
        "type": "final", "text": "of it.", "id": 4, "seq": 2.5}
    p.step()
    assert p.replaces

    app.set_logo(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    p.step()  # one send: the logo arrives together with the status that names it
    assert get(base, "/" + r.hub.status["logo"])[1].startswith(b"\x89PNG")
    assert r.hub.status["submark"] == "" and r.hub.status["header"] == "logo"
    app.set_logo(b"GIF89a" + b"1" * 20, "submark")  # the second picture travels the same way
    app.s.update({"phone_header": "submark"})
    app.engine.push_status()
    p.step()
    assert r.hub.status["header"] == "submark"
    assert get(base, "/" + r.hub.status["submark"])[1].startswith(b"GIF89a")
    assert get(base, "/" + r.hub.status["logo"])[1].startswith(b"\x89PNG")

    # the Mac goes quiet: phones are told, then the alert address fails
    clock[0] += relay.STALE + 1
    r.watch()
    assert r.hub.status["live"] is False
    clock[0] += relay.OFFLINE
    assert get(base, "/mac-health")[0] == 503
    p.step()  # the relay asks for everything again
    p.step()
    assert r.hub.status["live"] and lines(r.hub)[-1] == (2, "Second line and more.")

    # scheduled but not captioning
    app.engine.state = "stopped"
    app.scheduler.expected = lambda: True
    p.step()
    clock[0] += relay.NOT_RUNNING + 1
    p.step()
    assert get(base, "/mac-health") == (503, b"captions are scheduled but not running")

    app.pub_hub.publish({"type": "clear"})
    p.step()
    assert lines(r.hub) == []

    bad = push.Pusher(app, base, "x" * 32)
    try:
        bad.step()
        raise AssertionError("a wrong token was accepted")
    except ConnectionError as e:
        assert "token" in str(e)

    cfg = tmp / "relay.json"
    assert push.load_config(cfg) is None
    cfg.write_text(json.dumps({"url": "http://example.org", "token": TOKEN}))
    try:
        push.load_config(cfg)
        raise AssertionError("plain http was accepted")
    except ValueError:
        pass
    web.shutdown()
# campuses: each keeps its own port and token; adding one leaves the others alone
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    ran = []

    def host(*argv):
        relay_host.main(list(argv), tmp / "conf", tmp / "Caddyfile", tmp,
                        lambda *cmd, check=True: ran.append(cmd), lambda u: True)
        return relay_host.campuses(tmp / "conf")

    (tmp / "captions-relay.service").write_text("old")
    one = host("add", "north", "c.example.org")
    assert not (tmp / "captions-relay.service").exists()
    two = host("add", "south", "c.example.org")
    assert two["north"] == one["north"] and two["south"]["port"] != two["north"]["port"]
    assert two["south"]["token"] != two["north"]["token"]
    assert host("add", "north", "c.example.org") == two
    assert ("systemctl", "restart", "captions-relay@south") in ran
    text = (tmp / "Caddyfile").read_text()
    assert "handle_path /north/*" in text and "handle_path /south/*" in text
    left = host("remove", "north", "c.example.org")
    assert list(left) == ["south"] and "/north" not in (tmp / "Caddyfile").read_text()
    assert list(host("add", "east", "c.example.org")) == ["east", "south"]
    for bad in ("No Spaces", "../etc", "-x", "a;b"):
        try:
            host("add", bad, "c.example.org")
            raise AssertionError(bad)
        except SystemExit:
            pass
assert deploy_relay.parse(["root@1.2.3.4", "C.Example.org", "North"])[1:3] == ("c.example.org", "north")
print("relay ok")

# ---- Add campus, from the app -----------------------------------------------------------------
import shutil
import subprocess
import sys as _sys

import relay_setup

# the droplet gets everything the code it runs imports
alone = Path(tempfile.mkdtemp())
for name in deploy_relay.FILES:
    shutil.copy(Path(__file__).resolve().parent / name, alone / name)
got = subprocess.run([_sys.executable, "-c", "import relay"], cwd=alone, capture_output=True, text=True)
assert got.returncode == 0, got.stderr

folder = Path(tempfile.mkdtemp())
ran, fail = [], {"text": ""}


def droplet(cmd, **kw):
    ran.append(cmd)
    assert "BatchMode=yes" in cmd  # never waits for a password
    out = ""
    if cmd[-1] == deploy_relay.LOOK:
        out = "south\n---\ncaptions.example.org {\n}\n"
    elif cmd[-1] == "bash -s":
        out = '{"campuses": ["north", "south"], "token": "tok-123"}\n'
    return subprocess.CompletedProcess(cmd, 1 if fail["text"] else 0, out, fail["text"])


setup = relay_setup.Setup(folder, droplet)
ask = {"host": "203.0.113.5", "domain": "https://captions.example.org/south/", "name": "North", "other_mac": True}
found = setup.check(ask)
assert found["host"] == "root@203.0.113.5" and found["domain"] == "captions.example.org"
assert found["campuses"] == ["south"] and found["warnings"] == [] and len(ran) == 1

for bad in ({"host": "-oProxyCommand@x"}, {"host": "root@-x"}, {"host": "root@1.2.3.4; reboot"},
            {"name": "no spaces"}, {"domain": "nonsense"}):
    try:
        setup.check({**ask, **bad})
        raise AssertionError(bad)
    except ValueError:
        pass
assert len(ran) == 1  # nothing was run for any of them

# an existing campus needs its name typed, and nothing changes without it
ran.clear()
try:
    setup.deploy({**ask, "name": "south"})
    raise AssertionError("no confirmation asked")
except ValueError as e:
    assert "Type the campus name (south)" in str(e)
assert [c[0] for c in ran] == ["ssh"]

joined = []
setup.deploy(ask, lambda: joined.append(1))
setup.thread.join(10)
job = setup.status()
assert job["error"] == "" and job["done"]["file"] == "relay-north.json" and not joined, job
assert job["done"]["health"] == "https://captions.example.org/north/mac-health"
assert "tok-123" not in json.dumps(job)  # the key never goes to the screen
made = folder / "relay-north.json"
assert made.stat().st_mode & 0o777 == 0o600 and not (folder / "relay.json").exists()

# the other Mac takes that file
other = relay_setup.Setup(Path(tempfile.mkdtemp()), droplet)
assert other.use(made.read_text(), lambda: joined.append(2)) == "https://captions.example.org/north/"
assert joined == [2] and (other.folder / "relay.json").stat().st_mode & 0o777 == 0o600
for bad in ("nonsense", '{"url": "http://evil.example/x", "token": "t"}', '{"url": "https://a.org/x"}', "[1]"):
    try:
        other.use(bad)
        raise AssertionError(bad)
    except ValueError:
        pass

# this Mac: warned that its link changes, then switched
this = {**ask, "other_mac": False}
(folder / "relay.json").write_text('{"url": "https://captions.example.org/south", "token": "t"}')
assert any("This Mac publishes to" in w for w in setup.check(this)["warnings"])
setup.deploy({**this, "typed": "north"}, lambda: joined.append(3))
setup.thread.join(10)
assert joined[-1] == 3 and json.loads((folder / "relay.json").read_text())["url"].endswith("/north")

fail["text"] = "root@x: Permission denied (publickey)."
try:
    setup.check(ask)
    raise AssertionError("failure not reported")
except ValueError as e:
    assert "SSH key" in str(e)

# the list says which campus is this Mac's, and removing one needs its name typed
fail["text"] = ""
(folder / "relay.json").write_text('{"url": "https://captions.example.org/south", "token": "t"}')
listed = setup.campuses({"host": "203.0.113.5"})
assert listed["campuses"] == [{"name": "south", "mine": True}] and listed["domain"] == "captions.example.org"
for bad, why in (({"name": "south"}, "Type the campus name"), ({"name": "east", "typed": "east"}, "no campus")):
    ran.clear()
    try:
        setup.remove({"host": "203.0.113.5", **bad})
        raise AssertionError(bad)
    except ValueError as e:
        assert why in str(e)
    assert len(ran) == 1  # it only looked
ran.clear()
gone = []
(folder / "relay.json").write_text('{"url": "https://captions.example.org/north", "token": "t"}')
setup.remove({"host": "203.0.113.5", "name": "south", "typed": "south"}, lambda: gone.append(1))
setup.thread.join(10)
assert setup.status() == {"running": False, "error": "", "done": {"removed": "south", "mine": False}}, setup.status()
assert not gone and (folder / "relay.json").exists()  # another campus: this Mac is left alone
assert any(c[-1] == "bash -s" for c in ran)
(folder / "relay.json").write_text('{"url": "https://captions.example.org/south", "token": "t"}')
setup.remove({"host": "203.0.113.5", "name": "south", "typed": "south"}, lambda: gone.append(1))
setup.thread.join(10)
assert setup.status()["done"]["mine"] and gone == [1] and not (folder / "relay.json").exists()

# only the Mac app may, and not while captions are live
site = server.build(Path(tempfile.mkdtemp()) / "settings.json", lambda *a: (lambda audio: ""), None)
for key, state, why in (("", "stopped", "SundayBridge app"), ("k", "running", "live")):
    site.local_key, site.engine.state = key, state
    try:
        server.campus_action(site, {"action": "deploy", **ask})
        raise AssertionError(why)
    except ValueError as e:
        assert why in str(e)
print("add campus ok")
# a campus that won't stay up stops the setup, naming it
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    relay_host.why = lambda u: "OSError: boom"
    try:
        relay_host.main(["add", "north", "c.example.org"], tmp / "conf", tmp / "Caddyfile", tmp,
                        lambda *cmd, check=True: None, lambda u: u == "caddy")
        raise AssertionError("a stopped relay was accepted")
    except SystemExit as e:
        assert "captions-relay@north is not running" in str(e) and "boom" in str(e), e
    print("stopped relay ok")
