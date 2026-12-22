"""Settings from one campus Mac to another: what travels, what stays, undo, and bad files.
Run: python test_transfer.py"""
import base64
import json
import subprocess
import tempfile
from pathlib import Path

import app_page
import relay_setup
import server
import transfer

PNG = b"\x89PNG\r\n\x1a\n" + b"logo"
tmp = Path(tempfile.mkdtemp())


def mac(name):
    (tmp / name).mkdir()
    s = server.Settings(tmp / name / "settings.json")
    hub = server.Hub()
    eng = server.Engine(s, server.Hub(), hub)
    app = server.App(s, eng, server.Hub(), hub, logo_path=tmp / name / "logo.dat")
    app.local_key = "k"
    return app


a, b = mac("a"), mac("b")
a.s.update({"campus_name": "North", "prompt": "Terms: Lakeville, Rosemount.", "corrections": "worshipped => worshiped", "screen_rules": "jesus's => jesus'",
            "threshold_db": -33, "banner": "North only", "max_utt": 9, "church_name": "Our Church"})
a.s.set_internal(droplet="root@203.0.113.5")
a.set_logo(PNG, "logo")
a.s.profile_action("save", "Slow")
b.s.update({"campus_name": "South", "threshold_db": -50, "banner": "South only", "pco_client_id": "south-id"})
b.s.profile_action("save", "Mine")
pin = b.pin

# the file holds only what campuses share
out = transfer.export(a)
text = json.dumps(out)
assert set(out["settings"]) == set(transfer.SHARED) <= set(server.SPEC)
for private in ("operator_pin", "droplet", "203.0.113.5", "banner", "North only", "threshold_db", "channels", "schedule"):
    assert private not in text, private
path = tmp / "file.json"


def act(app, action, chosen=path):
    relay_setup.choose_file = lambda prompt: None if chosen is None else str(chosen)
    relay_setup.choose_new_file = lambda prompt, name: None if chosen is None else str(chosen)
    return server.transfer_action(app, {"action": action})


def refused(app, action, words, **kw):
    try:
        act(app, action, **kw)
        raise AssertionError(action)
    except ValueError as e:
        assert words in str(e), e


assert act(a, "export", None) == {} and not path.exists()
assert act(a, "export") == {"saved": str(path)}
refused(b, "undo", "Nothing has been imported")
refused(b, "apply", "again")

# picking only looks; applying changes what is shared and nothing else
before = dict(b.s.d)
seen = act(b, "pick")
assert seen["from"] == "North" and b.s.d == before
assert {"General vocabulary", "Always correct", "Sentence and filter settings", "Church name", "Saved profiles",
        "Logo"} <= set(seen["changes"]), seen
assert "Planning Center Client ID and timing" not in seen["changes"]  # a blank ID in the file empties nothing
assert act(b, "apply") == {"done": True}
d = b.s.d
assert d["prompt"] == a.s.d["prompt"] and d["corrections"] == a.s.d["corrections"] and d["screen_rules"] == a.s.d["screen_rules"] and d["max_utt"] == 9
assert (d["campus_name"], d["threshold_db"], d["banner"], d["pco_client_id"]) == ("South", -50, "South only", "south-id")
assert b.pin == pin and b.logo("logo")[0] == PNG
assert set(d["profiles"]) == {"Mine", "Slow"} and d["profiles"]["Slow"]["threshold_db"] == -50  # this room's
assert server.Settings(tmp / "b" / "settings.json").d["prompt"] == a.s.d["prompt"]  # saved
assert act(b, "pick")["changes"] == []

# undo puts it all back, the added logo and profile included
assert "Logo" in act(b, "undo")["changes"]
act(b, "apply")
for key in transfer.SHARED + ("profiles",):
    assert b.s.d[key] == before[key], key
assert b.logo("logo") is None

# a file that is wrong anywhere changes nothing
good = json.loads(path.read_text())
for broken in ("not json", json.dumps({"kind": "other"}), json.dumps({**good, "format": 2}),
               json.dumps({**good, "settings": {**good["settings"], "max_utt": 999}}),
               json.dumps({**good, "images": {"logo": base64.b64encode(b"<script>").decode()}})):
    bad = tmp / "bad.json"
    bad.write_text(broken)
    refused(b, "pick", "", chosen=bad)
    assert b.pending_import is None and b.s.d["max_utt"] == before["max_utt"]
# keys the file has no business setting are ignored
bad.write_text(json.dumps({**good, "settings": {**good["settings"], "threshold_db": -10, "operator_pin": "1"}}))
act(b, "pick", chosen=bad)
act(b, "apply")
assert b.s.d["threshold_db"] == -50 and b.pin == pin and b.s.d["operator_pin"] == pin


# no importing while captions are live; no file windows outside the app
class Live:
    def is_alive(self):
        return True


b.engine.thread, b.engine.transcribing = Live(), True
refused(b, "pick", "live")
refused(b, "apply", "live")
b.engine.thread = None
b.local_key = ""
refused(b, "export", "app")

# the "save as" window: Cancel is just "nothing chosen"
import importlib
importlib.reload(relay_setup)
done = lambda code, o="", e="": (lambda cmd, **kw: subprocess.CompletedProcess(cmd, code, o, e))
assert relay_setup.choose_new_file("x", "n", done(0, "/Users/a/n.json\n")) == "/Users/a/n.json"
assert relay_setup.choose_new_file("x", "n", done(1, e="User canceled. (-128)")) is None
for words in ("Export settings", "Import settings", "Undo last import"):
    assert words in app_page.APP_HTML
print("transfer ok")
