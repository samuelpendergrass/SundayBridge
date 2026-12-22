"""Updating the downloaded app, and slowing down PIN guesses.
Run: python test_updates.py"""
import base64
import hashlib
import io
import json
import os
import plistlib
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import server
import sundaybridge
import updates

tmp = Path(tempfile.mkdtemp())
ZIP = b"new app" * 1000


def release(tag, **kw):
    asset = {"name": "SundayBridge.zip", "size": len(ZIP), "digest": "sha256:" + hashlib.sha256(ZIP).hexdigest(),
             "browser_download_url": f"{updates.DOWNLOADS}{tag}/SundayBridge.zip"}
    return {"tag_name": tag, "prerelease": True, "assets": [asset], **kw}


class Body(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def github(releases, body=ZIP, code=None):
    def opener(url, timeout):
        if code:
            raise urllib.error.HTTPError(url, code, "no", {}, None)
        return Body(json.dumps(releases).encode() if url == updates.RELEASES else body)
    return opener


# ---- which version ------------------------------------------------------------
assert updates.numbers("v1.55.0") > updates.numbers("1.9.13") and updates.numbers("nightly") is None
elsewhere = release("v9.0.0")
elsewhere["assets"][0]["browser_download_url"] = "https://example.org/SundayBridge.zip"
found = updates.latest(github([release("v1.9.0"), release("v1.55.0"), release("v2.0.0", draft=True),
                               elsewhere, {"tag_name": "v3.0.0", "assets": []}]))
assert found["version"] == "1.55.0", found  # pre-releases count; drafts, other sites and empty ones don't
assert updates.latest(github([])) is None
# test builds: only a Mac on a test build sees them; they rank above their base and below the next version
assert updates.numbers("v1.61.0-test.12") == (1, 61, 0, 12) and updates.is_test("1.61.0-test.12")
assert not updates.is_test("1.61.0") and updates.numbers("1.61.0-beta") is None
assert updates.numbers("1.61.0") < updates.numbers("1.61.0-test.3") < updates.numbers("1.61.0-test.12") < updates.numbers("1.62.0")
mix = [release("v1.61.0"), release("v1.61.0-test.12"), release("v1.61.0-test.9")]
assert updates.latest(github(mix))["version"] == "1.61.0"
assert updates.latest(github(mix), tests=True)["version"] == "1.61.0-test.12"
assert updates.latest(github(mix + [release("v1.62.0")]), tests=True)["version"] == "1.62.0"
for code, words in ((404, "public"), (403, "limiting"), (500, "500")):
    try:
        updates.latest(github([], code=code))
        raise AssertionError(code)
    except updates.UpdateError as e:
        assert words in str(e), e

# ---- the download ---------------------------------------------------------------
rel = updates.latest(github([release("v1.55.0")]))
updates.download(rel, tmp / "z", github([], ZIP))
assert (tmp / "z").read_bytes() == ZIP
for body, words in ((ZIP[:10], "cut short"), (b"X" * len(ZIP), "doesn't match")):
    try:
        updates.download(rel, tmp / "z", github([], body))
        raise AssertionError(words)
    except updates.UpdateError as e:
        assert words in str(e), e


# ---- the whole update, with the Mac's tools stood in ------------------------------
def fake_run(version="1.55.0", bundle_id=updates.BUNDLE_ID, fail=None, calls=None):
    def run(cmd, **kw):
        if calls is not None:
            calls.append((cmd, kw))
        if cmd[0].endswith("ditto"):
            app = Path(cmd[-1]) / updates.APP_NAME / "Contents"
            app.mkdir(parents=True)
            (app / "Info.plist").write_bytes(plistlib.dumps(
                {"CFBundleIdentifier": bundle_id, "CFBundleShortVersionString": version}))
        bad = fail and fail in " ".join(cmd)
        return SimpleNamespace(returncode=1 if bad else 0, stdout="", stderr="broken" if bad else "")
    return run


class Schedule:
    held, window, upcoming = False, None, []

    def _current(self, now):
        return self.window, self.upcoming


NOW = datetime(2026, 12, 20, 9, 0)


def updater(run=None, releases=None, version="1.54.0", popen=None, state="stopped", sched=None):
    folder = Path(tempfile.mkdtemp())
    bundle = folder / "Applications" / "SundayBridge.app"
    exe = bundle / "Contents" / "MacOS" / "SundayBridge"
    exe.parent.mkdir(parents=True)
    exe.write_text("old")
    started, quit_ = [], []
    u = updates.Updater(version, folder, SimpleNamespace(state=state), sched or Schedule(), True,
                        opener=github(releases or [release("v1.55.0")]), run=run or fake_run(),
                        popen=popen or (lambda *a, **k: started.append((a, k))), executable=exe,
                        now=lambda: NOW)
    u.quit = lambda: quit_.append(1)
    return u, folder, started, quit_


calls = []
u, folder, started, quit_ = updater(fake_run(calls=calls))
assert u.check()["available"] == "1.55.0"
u.install()
u.thread.join(10)
assert u.status()["stage"] == "Restarting" and not u.status()["error"], u.status()
assert quit_ == [1] and len(started) == 1
(args,), kw = started[0]
assert args[0] == "/bin/bash" and args[2].endswith("Applications/SundayBridge.app") and kw["start_new_session"]
assert [Path(c[0]).name for c, _ in calls] == ["ditto", "codesign", "SundayBridge"]
assert calls[-1][0][-1] == "--self-test" and calls[-1][1]["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"

# what was meant to be installed is checked on the next start
assert "didn't install" in updates.Updater("1.54.0", folder, None, None, True).status()["error"]
assert not (folder / updates.PENDING).exists()
(folder / updates.PENDING).write_text('{"version": "1.55.0"}')
assert updates.Updater("1.55.0", folder, None, None, True).status()["error"] == ""

# nothing newer
u, *_ = updater(version="1.55.0")
assert u.check() == {"available": "", "stage": "", "percent": 0, "error": "", "checked": True}

# a new version that is wrong or broken never replaces the old one
for run, words in ((fake_run(fail="--self-test"), "own check"), (fake_run(fail="codesign"), "damaged"),
                   (fake_run(fail="ditto"), "unpack"), (fake_run(version="1.40.0"), "says it is"),
                   (fake_run(bundle_id="other.app"), "says it is")):
    u, folder, started, quit_ = updater(run)
    u.check()
    u.install()
    u.thread.join(10)
    assert words in u.status()["error"] and u.status()["stage"] == "", (words, u.status())
    assert not started and not quit_ and not (folder / updates.PENDING).exists()


def refused(u, words):
    u.check()
    try:
        u.install()
        raise AssertionError(words)
    except ValueError as e:
        assert words in str(e), e


# never during or just before captions
refused(updater(state="running")[0], "live")
refused(updater(state="loading")[0], "live")
now_on = Schedule()
now_on.window = (NOW, NOW + timedelta(hours=1))
refused(updater(sched=now_on)[0], "scheduled now")
soon = Schedule()
soon.upcoming = [(NOW + timedelta(minutes=20), NOW + timedelta(hours=1))]
refused(updater(sched=soon)[0], "about to start")
later = Schedule()
later.upcoming = [(NOW + timedelta(hours=2), NOW + timedelta(hours=3))]
assert updater(sched=later)[0].busy() == ""
from_source = updates.Updater("1.54.0", tmp, SimpleNamespace(state="stopped"), Schedule(), False)
try:
    from_source.install()
    raise AssertionError("source copy")
except ValueError as e:
    assert "git pull" in str(e)

# captions that start while it downloads stop it
engine = SimpleNamespace(state="stopped")
u, folder, started, quit_ = updater()
u.engine = engine
u.run = lambda cmd, **kw: (setattr(engine, "state", "running"), fake_run()(cmd, **kw))[1]
u.check()
u.install()
u.thread.join(10)
assert "live" in u.status()["error"] and not started and not quit_

# ---- the swap script (the Mac's ditto, xattr and open stood in) -------------------
bin_ = tmp / "bin"
bin_.mkdir()
(bin_ / "ditto").write_text('#!/bin/bash\n[ -n "$FAIL" ] && { mkdir -p "$2"; exit 1; }\ncp -R "$1" "$2"\n')
(bin_ / "open").write_text('#!/bin/bash\necho "$1" >> "$OPENED"\n')
(bin_ / "xattr").write_text("#!/bin/bash\nexit 0\n")
for f in bin_.iterdir():
    f.chmod(0o755)
(tmp / "swap.sh").write_text(updates.SWAP_SCRIPT)


def swap(name, fail=False, pid="999999999"):
    base = tmp / name
    old, work = base / "My Apps" / "SundayBridge.app", base / "work"
    new = work / "new" / "SundayBridge.app"
    for folder, word in ((old, "old"), (new, "new")):
        folder.mkdir(parents=True)
        (folder / "v").write_text(word)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "OPENED": str(base / "opened")}
    if fail:
        env["FAIL"] = "1"
    subprocess.run(["bash", str(tmp / "swap.sh"), str(old), str(new), pid, str(work)], env=env, timeout=120)
    opened = (base / "opened").read_text().strip() if (base / "opened").exists() else ""
    return (old / "v").read_text(), Path(str(old) + ".previous").exists(), work.exists(), opened == str(old)


assert swap("good") == ("new", False, False, True)
assert swap("bad", fail=True) == ("old", False, False, True)  # put back, and opened again
still = subprocess.Popen(["sleep", "200"])
try:
    assert swap("stuck", pid=str(still.pid)) == ("old", False, True, False)  # never quit: untouched
finally:
    still.kill()

# ---- PIN guesses --------------------------------------------------------------------
clock = [0.0]
g = server.PinGuard(clock=lambda: clock[0])
assert [g.check("a", False) for _ in range(5)] == [False] * 5
assert not g.check("a", True), "locked: even the right PIN waits"
assert g.check("b", True), "another device is not affected"
clock[0] = 61
assert g.check("a", True)
for i in range(30):
    g.check(f"host{i}", False)
assert not g.check("b", True), "many addresses guessing locks the PIN for everyone"
clock[0] += 61
assert g.check("b", True)

s = server.Settings(tmp / "settings.json")
hub = server.Hub()
app = server.App(s, server.Engine(s, server.Hub(), hub), server.Hub(), hub, logo_path=tmp / "logo.dat")
app.local_key = "window-key"
pub, op = server.serve(app, ("127.0.0.1", 0), ("127.0.0.1", 0))
base = f"http://127.0.0.1:{op.server_address[1]}"


def get(headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + "/api/state", headers=headers), timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


def basic(pin):
    return {"Authorization": "Basic " + base64.b64encode(f"x:{pin}".encode()).decode()}


code, state = get(basic(app.pin))
assert code == 200 and state["update"]["available"] == "" and state["mic_problem"] == ""
for _ in range(10):
    assert get({})[0] == 401  # a browser asking before it has the PIN is not a guess
assert get(basic(app.pin))[0] == 200
for _ in range(5):
    assert get(basic("wrong"))[0] == 401
assert get(basic(app.pin))[0] == 401
assert get({"Cookie": "captions_app=window-key"})[0] == 200  # the app's own window never locks
pub.shutdown()
op.shutdown()

# ---- the menu bar and the microphone ----------------------------------------------
assert sundaybridge.mic_problem(3) == ""
assert "Allow" in sundaybridge.mic_problem(0) and "System Settings" in sundaybridge.mic_problem(2)
menu_state = {"engine": {"state": "stopped"}, "schedule": {"on": False, "window": None, "held": False},
              "settings": {}, "update": "1.56.0", "mic": "no"}
icon, _, items = sundaybridge.menu_model(menu_state, "")
assert icon.startswith("exclamationmark") and ("Update to 1.56.0…", "open") in items
print("updates ok")
