"""Settings versions: saved on the server with a number, date and comment, compared one by one, taken when asked.
Run: python test_versions.py"""
import json
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import relay
import server
import transfer
import versions

tmp = Path(tempfile.mkdtemp())
droplet = tmp / "droplet"
(droplet / "opt").mkdir(parents=True)
folder = droplet / "settings-versions"

# every setting an operator can change is either compared or meant to stay
assert set(versions.ROWS) | versions.STAYS == set(server.SPEC), set(server.SPEC) ^ (set(versions.ROWS) | versions.STAYS)
assert not set(versions.ROWS) & versions.STAYS
assert set(transfer.SHARED) - {"pco_client_id", "church_name"} <= set(versions.ROWS)


def ssh(cmd, **kw):
    """The real commands, run here in place of the server."""
    assert cmd[:2] == ["ssh", "root@example.org"]
    text = cmd[2].replace(versions.SERVER_FOLDER, str(folder)).replace("/opt/captions", str(droplet))
    done = subprocess.run(["bash", "-c", text], input=kw.get("input"), stdout=subprocess.PIPE, text=True)
    assert done.returncode == 0, text
    return done


def mac(name, key=True):
    (tmp / name).mkdir(exist_ok=True)
    app = server.build(tmp / name / "settings.json")
    app.versions.run = ssh
    app.s.update({"campus_name": name})
    if key:
        app.local_key = "k"
        app.s.set_internal(droplet="root@example.org")
    return app


def ask(app, action, n=0, **more):
    return server.versions_action(app, {"action": action, "n": n, **more})


def refused(say, app, *a, **kw):
    try:
        ask(app, *a, **kw)
    except ValueError as e:
        assert say in str(e), e
        return
    raise AssertionError("not refused: " + say)


rows = lambda view: {r["key"]: r for g in view["groups"] for r in g["rows"]}
differ = lambda view: {k for k, r in rows(view).items() if r["differs"]}

# the first version holds everything
test = mac("Test Mac")
test.s.update({"prompt": "Terms: Romans, oikos."})
view = ask(test, "refresh")
assert view["versions"] == [] and view["n"] == 0 and view["can_save"] and not differ(view)
view = ask(test, "save", 0, keys=list(versions.ROWS), note="  Start \n here ")
assert view["n"] == 1 and not differ(view) and view["versions"][0]["note"] == "Start here"
assert view["versions"][0]["from"] == "Test Mac" and view["versions"][0]["made"].endswith("+00:00")
saved = json.loads((folder / "1.json").read_text())
assert set(saved["settings"]) == set(versions.ROWS) and "droplet" not in json.dumps(saved)
assert [f.name for f in folder.iterdir()] == ["1.json"] and [*folder.glob(".new*")] == []

# only what was ticked goes into the next one
test.s.update({"max_utt": 6, "early_rows": True, "prompt": "Terms: Romans, oikos, Habakkuk."})
view = ask(test, "get", 1)
assert differ(view) == {"max_utt", "early_rows", "prompt"}
assert rows(view)["max_utt"]["mine"] == "6 s" and rows(view)["max_utt"]["theirs"] == "7 s"
assert rows(view)["prompt"]["mine_note"] == "Only here: Habakkuk" and rows(view)["prompt"]["theirs_note"] == ""
view = ask(test, "save", 1, keys=["max_utt", "prompt"], note="Shorter lines")
assert view["n"] == 2 and differ(view) == {"early_rows"} and [v["n"] for v in view["versions"]] == [2, 1]
refused("Tick at least one", test, "save", 2, keys=[])
refused("Tick at least one", test, "save", 2, keys=["droplet"])

# another Mac: nothing changes until asked, then only what was ticked, and it can be undone
main = mac("Main")
main.s.update({"pco_after": 20, "threshold_db": -30})
before = dict(main.s.d)
view = ask(main, "refresh")
assert view["n"] == 2 and differ(view) == {"max_utt", "prompt", "pco_after"} and main.s.d == before
refused("newer than the one", main, "save", 1, keys=["pco_after"])
main.engine.thread, main.engine.transcribing = SimpleNamespace(is_alive=lambda: True), True
refused("Captions are live", main, "use", 2, keys=["max_utt"])
main.engine.thread = None
view = ask(main, "use", 2, keys=["max_utt", "prompt"])
assert main.s.d["max_utt"] == 6 and "Habakkuk" in main.s.d["prompt"] and differ(view) == {"pco_after"}
assert main.s.d["threshold_db"] == -30 and view["undo"] == {"n": 2, "changed": 2}
view = ask(main, "undo", 2)
assert main.s.d == before and view["undo"] is None
refused("nothing to undo", main, "undo")

# music detection: automatic and by hand can't be mixed up
main.s.update({"band_gap_db": 12})
assert main.s.d["band_auto"] is False
view = ask(main, "save", 2, keys=["band_gap_db"])
assert not differ(view) & set(versions.MUSIC)
ask(test, "refresh")
ask(test, "use", 3, keys=["band_auto"])
assert test.s.d["band_gap_db"] == 12 and test.s.d["band_auto"] is False
ask(test, "use", 2, keys=["band_gap_db"])
assert test.s.d["band_gap_db"] == 6 and test.s.d["band_auto"] is True

# a newer app's settings are said, not skipped, and an older app doesn't lose them by saving
newer = json.loads((folder / "3.json").read_text())
newer["n"] = 4
newer["settings"].update(brand_new=5, spanish_breaks="poems")
del newer["settings"]["row_words"]
(folder / "4.json").write_text(json.dumps(newer))
view = ask(main, "refresh")
assert view["unknown"] == 1 and rows(view)["spanish_breaks"]["theirs"] == "Update needed"
assert rows(view)["row_words"]["theirs"] == "Not in this version" and not rows(view)["row_words"]["usable"]
refused("can't be taken", main, "use", 4, keys=["spanish_breaks"])
ask(main, "save", 4, keys=["pco_after", "row_words"])
kept = json.loads((folder / "5.json").read_text())["settings"]
assert kept["brand_new"] == 5 and kept["spanish_breaks"] == "poems" and kept["row_words"] == 8 and kept["pco_after"] == 20

# two Macs at once: the number is given once, and nothing is written over
fetch, main.versions.fetch = main.versions.fetch, lambda host: None
(folder / "6.json").write_text("taken")
refused("wasn't saved", main, "save", 5, keys=["pco_after"])
assert (folder / "6.json").read_text() == "taken"
(folder / "6.json").unlink()
main.versions.fetch = fetch

# through the relay, for a Mac without the server's key
TOKEN = "t" * 32
hub = relay.Relay(TOKEN)
hub.versions_folder = folder
web = relay.serve(hub, ("127.0.0.1", 0))
url = f"http://127.0.0.1:{web.server_address[1]}"
try:
    urllib.request.urlopen(url + "/settings-versions", timeout=10)
    raise AssertionError("open to anyone")
except urllib.error.HTTPError as e:
    assert e.code == 403
north = mac("North", key=False)
refused("isn't connected", north, "refresh")
(tmp / "North" / "relay.json").write_text(json.dumps({"url": url, "token": TOKEN}))
(folder / "7.json").write_text("{broken")
view = ask(north, "refresh")
assert [v["n"] for v in view["versions"]] == [5, 4, 3, 2, 1] and not view["can_save"]
refused("set up for the server", north, "save", 5, keys=["pco_after"])
ask(north, "use", 5, keys=["pco_after"])
assert north.s.d["pco_after"] == 20
web.shutdown()
web.server_close()
refused("Couldn't reach", north, "refresh")

# a relay from before this: said on a Mac without the key, read over SSH on one with it
def old(req, timeout=0):
    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)


north.versions.opener = old
refused("Set up this campus once", north, "refresh")
(tmp / "Main" / "relay.json").write_text(json.dumps({"url": url, "token": TOKEN}))
main.versions.opener = old
assert ask(main, "refresh")["n"] == 5
print("versions ok")
