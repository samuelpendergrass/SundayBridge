#!/usr/bin/env python3
"""SundayBridge: the window's sign-in, plan details, menu bar contents and start at login."""
import json
import plistlib
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import app_page
import guide
import app_settings
import deploy_relay
import pco
import planning
import relay_setup
import server
import ssh_key
import sundaybridge as sb
import updates

tmp = Path(tempfile.mkdtemp())
app = server.build(tmp / "settings.json", lambda *a: (lambda audio: ""), None, tmp / "log.jsonl")
pub, op = server.serve(app, ("127.0.0.1", 0), ("127.0.0.1", 0))
base = f"http://127.0.0.1:{op.server_address[1]}"


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def get(path, cookie="", root=base):
    req = urllib.request.Request(root + path, headers={"Cookie": cookie} if cookie else {})
    try:
        with urllib.request.build_opener(Stay).open(req, timeout=10) as r:
            return r.status, r.headers, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode()


# without the Mac app there is no key, so no cookie or address gets in
assert get("/app")[0] == 401 and get("/app?key=")[0] == 401
assert get("/app", "captions_app=")[0] == 401
app.local_key = "secret-key"
assert get("/app?key=wrong")[0] == 401 and get("/app", "captions_app=wrong")[0] == 401
code, headers, _ = get("/app?key=secret-key")
assert code == 302 and headers["Location"] == "/app"
assert "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
code, _, page = get("/app", "captions_app=secret-key")
assert code == 200 and "<title>SundayBridge</title>" in page
assert get("/api/state", "captions_app=secret-key")[0] == 200
assert get("/app", 'bad"cookie; captions_app=x')[0] == 401

# the name never reaches phones
viewer = get("/", root=f"http://127.0.0.1:{pub.server_address[1]}")[2]
assert "sundaybridge" not in viewer.lower() and "<title>Live Captions</title>" in viewer

# phones show no "Music" notice, even with the old default saved on this Mac
(tmp / "old.json").write_text('{"pause_label": "\u266a Music"}', encoding="utf-8")
assert server.Settings(tmp / "old.json").d["pause_label"] == ""
app.s.update({"paused": True})
app.engine.push_status()
assert app.pub_hub.status["paused"] and app.pub_hub.status["pause_label"] == " "
app.s.update({"paused": False})

# plan title, series and artwork
plan = {"attributes": {"title": "The Light", "series_title": "Advent"},
        "relationships": {"series": {"data": {"type": "Series", "id": "9"}}}}
series = [{"type": "Series", "id": "9", "attributes": {"artwork_for_dashboard": "https://x/a.jpg"}}]
assert planning.plan_info(plan, series) == {"title": "The Light", "series": "Advent", "art": "https://x/a.jpg"}
series[0]["attributes"]["artwork_for_dashboard"] = "javascript:alert(1)"
assert planning.plan_info(plan, series)["art"] == ""
assert planning.plan_info({}) == {"title": "", "series": "", "art": ""}


# the window's Quit and Start at login work only when the Mac app provides them
def post(path, body="{}", cookie="captions_app=secret-key"):
    req = urllib.request.Request(base + path, data=body.encode(), headers={
        "Cookie": cookie, "X-Requested-With": "operator", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


app.local_key = "secret-key"
# the captions card shows the phone page itself; only for the signed-in operator
assert get("/phone")[0] == 401 and get("/phone-events")[0] == 401
code, _, body = get("/phone?embed=es", "captions_app=secret-key")
assert code == 200 and "<title>Live Captions</title>" in body and "phone-events" in body
assert "phone?embed=en" in app_page.APP_HTML and "phone?embed=es" in app_page.APP_HTML
code, got = post("/api/login", '{"on": true}')
assert code == 400 and post("/api/quit")[0] == 400
state_now = app.state()
assert state_now["can_quit"] is False and state_now["login"] is None
done, login = [], [False]
app.on_quit = lambda: done.append("quit")
app.login = (lambda: login[0], lambda on: login.__setitem__(0, on))
assert post("/api/quit", cookie="x=y")[0] == 401 and not done
assert post("/api/quit")[0] == 200 and done == ["quit"]
assert post("/api/login", '{"on": true}')[1]["login"] is True
app.local_key = ""

# every setting on the operator page can be changed in the app too
in_app = set(re.findall(r'data-k="(\w+)"', app_page.APP_HTML))
other = {"schedule_on", "phone_header", "accent_style", "background"}  # the Schedule tick box; button pairs
for key in ("phone_header", "accent_style", "background"):
    values = set(re.findall(f'data-set="{key}" data-val="(\\w+)"', app_page.APP_HTML))
    assert values == set(server.SPEC[key][1]), (key, values)

# a color picked before there was a choice is kept; the default becomes the gradient
for saved, style in (('{"accent": "#00aa55"}', "custom"), ('{"accent": "#ff9a1f"}', "gradient"),
                     ('{"accent": "#00aa55", "accent_style": "gradient"}', "gradient")):
    p = tmp / "accent.json"
    p.write_text(saved)
    assert server.Settings(p).d["accent_style"] == style, saved
assert set(re.findall(r'data-k="(\w+)"', server.OPERATOR_HTML)) - in_app <= other
assert "__SETTINGS" not in app_page.APP_HTML and "__GEAR__" not in app_page.APP_HTML
assert all(f'data-area="{k}"' in app_page.APP_HTML for k, _ in app_settings.AREAS)

# the relay gets every file the server imports
assert {"app_page.py", "app_settings.py", "updates.py"} <= set(deploy_relay.FILES)


# nothing that WebKit waits on an answer for: not answering ends the app (it crashed on Cancel)
mac = Path(sb.__file__).read_text()
# (asking macOS for the microphone hands it a callback; that is not WebKit waiting on the app)
assert "completionHandler" not in mac.replace("requestAccessForMediaType_completionHandler_", "")
# quitting while live is asked by the page whenever the window is showing it
assert sb.page_can_ask("/app", False) and not sb.page_can_ask("/app", True) and not sb.page_can_ask("/oauth", False)
# the window opens only once the app has launched; any earlier and clicks can go nowhere
launched = mac.split("def applicationDidFinishLaunching_")[1].split("def ")[0]
assert "in_the_dock()" in launched and "self.show()" in launched and "controller.show()" not in mac
assert "ask_quit" in mac and "ask_quit" in app_page.APP_HTML
for page in (app_page.APP_HTML,):
    assert not re.search(r"(?<![\w.])(confirm|alert|prompt)\(", page.split("<script>")[1])

# the server setup guide names the buttons the app really has, and ships with the relay code
assert "guide.py" in deploy_relay.FILES
for words in ("SSH key", "Create a key", "Copy key only", "Copy command", "Test the connection",
              "It matches: trust this server", "Set up this campus", "Check the server", "Use a campus file on this Mac",
              "Campuses", "Make a file for another Mac",
              "Publish to viewers", "Uptime check link"):
    assert words in guide.HTML, words
    assert words in app_page.APP_HTML, words

# this Mac's SSH key: made once, never replaced, only the public half shown
keys = tmp / "ssh"


def keygen(cmd, **kw):  # stands in for the Mac's ssh tools
    if cmd[0] == "ssh-keyscan":
        return subprocess.CompletedProcess(cmd, 0, "203.0.113.5 ssh-ed25519 AAAAserver\n", "")
    if cmd[:2] == ["ssh-keygen", "-lf"]:
        return subprocess.CompletedProcess(cmd, 0, "256 SHA256:abc/DEF+1 203.0.113.5 (ED25519)\n", "")
    if cmd[:2] == ["ssh-keygen", "-F"]:
        return subprocess.CompletedProcess(cmd, 0 if cmd[2] in Path(cmd[-1]).read_text() else 1, "", "")
    assert cmd[cmd.index("-N") + 1] == "" and cmd[cmd.index("-t") + 1] == "ed25519"
    target = Path(cmd[-1])
    target.write_text("PRIVATE KEY")
    target.with_name(target.name + ".pub").write_text(f"ssh-ed25519 AAAAmine {cmd[cmd.index('-C') + 1]}\n")
    return subprocess.CompletedProcess(cmd, 0, "", "")


assert ssh_key.status(keys) == {"key": "", "command": ""}
made = ssh_key.create(keys, keygen)
assert made["key"].startswith("ssh-ed25519 ") and made["key"] in made["command"] and "PRIVATE" not in str(made)
private = (keys / "id_ed25519").read_bytes()
assert ssh_key.create(keys, keygen) == made and (keys / "id_ed25519").read_bytes() == private
(keys / "id_ed25519.pub").write_text("ssh-ed25519 AAAA evil';reboot;'\n")
assert "'" not in ssh_key.public_key(keys)
(keys / "id_ed25519.pub").unlink()
try:
    ssh_key.create(keys, keygen)
    raise AssertionError("replaced a key")
except ValueError:
    assert (keys / "id_ed25519").read_bytes() == private

# a new server is trusted only with the fingerprint the person saw
host_key = "203.0.113.5 ssh-ed25519 AAAAserver"


seen = ssh_key.fingerprint("root@203.0.113.5", keygen)
assert seen.startswith("SHA256:")
try:
    ssh_key.trust("root@203.0.113.5", "SHA256:other", keys, keygen)
    raise AssertionError("trusted the wrong fingerprint")
except ValueError:
    assert not (keys / "known_hosts").exists()
ssh_key.trust("root@203.0.113.5", seen, keys, keygen)
assert (keys / "known_hosts").read_text() == host_key + "\n"
for bad in ("root@203.0.113.5", "-oX", "a b"):  # known already, or not an address
    try:
        ssh_key.trust(bad, seen, keys, keygen)
        raise AssertionError(bad)
    except ValueError:
        pass

# the Mac's file window runs apart from the app: Cancel is just "nothing chosen"
def window(code, out="", err=""):
    return lambda cmd, **kw: subprocess.CompletedProcess(cmd, code, out, err)


assert relay_setup.choose_file("x", window(0, "/Users/a/relay-north.json\n")) == "/Users/a/relay-north.json"
assert relay_setup.choose_file("x", window(1, err="execution error: User canceled. (-128)")) is None
try:
    relay_setup.choose_file("x", window(1, err="no display"))
    raise AssertionError("a failure looked like Cancel")
except ValueError:
    pass

# checking for updates only reads
def git(behind, fail=""):
    asked = []

    def run(cmd, **kw):
        asked.append(cmd[3])
        assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0"
        out = {"fetch": "", "rev-list": f"{behind}\n", "show": '__version__ = "9.0.0"\n'}[cmd[3]]
        return subprocess.CompletedProcess(cmd, 1 if fail else 0, out, fail)
    return run, asked


run, asked = git(2)
assert updates.check(tmp, run) == {"latest": "9.0.0", "behind": 2, "error": ""}
assert asked == ["fetch", "rev-list", "show"]
assert updates.check(tmp, git(0)[0])["behind"] == 0
assert updates.check(tmp, git(0, "fatal: no access")[0])["error"] == "fatal: no access"


assert "sign-in" in updates.check(tmp, git(0, "fatal: could not read Username")[0])["error"]


# who is signed in to Planning Center, for the Settings screen
class Who:
    def get(self, client, path):
        if path == "/me":
            return {"data": {"attributes": {"first_name": "Ada", "last_name": "Pew", "photo_thumbnail_url": "http://x/a.jpg"}}}
        return {"data": {"attributes": {"name": "Grace Church"}}}


assert pco.me(Who(), "c") == {"name": "Ada Pew", "photo": "", "organization": "Grace Church"}

# menu bar
def state(engine="stopped", error="", window=None, paused=False, held=False, by_hand=False):
    return {"engine": {"state": engine, "error": error, "viewers": 1}, "public_url": "https://x/c/",
            "settings": {"paused": paused},
            "schedule": {"on": True, "window": window, "held": held, "by_hand": by_hand}}


acts = lambda m: [i[1] for i in m[2] if i]
live = sb.menu_model(state("running", window=["a", "b"]), "The Light")
assert live[0] == "circle.fill" and live[1] == "Live · The Light · 1 phone"
assert acts(live) == ["open", "pause", "copy", "login", "quit"]
# started by hand, or not started yet, the next plan's title is not borrowed
assert sb.menu_model(state("running", by_hand=True), "The Light")[1] == "Live · Live Captions · 1 phone"
assert sb.menu_model(state("running", window=["a", "b"], by_hand=True), "The Light")[1].startswith("Live · Live Captions")
assert sb.menu_model(state(), "The Light")[1] == "Ready · Live Captions"
assert sb.menu_model(state("running", paused=True), "")[1].startswith("Off · Live Captions")
ready = sb.menu_model(state(), "")
assert ready[0] == "circle" and acts(ready) == ["open", "start", "copy", "login", "quit"]
assert sb.kind(state(error="no input")) == "problem" and sb.kind(state(window=["a", "b"])) == "problem"
assert sb.kind(state(window=["a", "b"], held=True)) == "ready"
assert sb.kind(app.state_for_menu()) == "ready"

# start at login replaces the older server-only starter
agents, ran = tmp / "agents", []
agents.mkdir()
(agents / f"{sb.OLD_LABEL}.plist").write_bytes(b"old")
sb.set_start_at_login(True, agents, lambda *a, **k: ran.append(a[0]))
made = plistlib.loads((agents / f"{sb.LABEL}.plist").read_bytes())
assert made["ProgramArguments"][1].endswith("sundaybridge.py") and made["KeepAlive"] == {"SuccessfulExit": False}
assert not (agents / f"{sb.OLD_LABEL}.plist").exists() and ran[0][:2] == ["launchctl", "bootout"]
sb.set_start_at_login(False, agents)
assert not sb.starts_at_login(agents)
# the page's script is put together from two files: a name used twice would quietly replace the first
names_used = re.findall(r"^  function (\w+)\(", app_page.APP_HTML.split("<script>")[1], re.M)
assert len(names_used) == len(set(names_used)), sorted(n for n in names_used if names_used.count(n) > 1)
print("app ok")
