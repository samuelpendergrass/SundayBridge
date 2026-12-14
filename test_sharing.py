"""Settings sent to every campus: through the server, applied once, only with captions off.
Run: python test_sharing.py"""
import json
import tempfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import relay
import server
import sharing
import transfer

tmp = Path(tempfile.mkdtemp())
sent = []


def mac(name):
    folder = tmp / name
    folder.mkdir(exist_ok=True)
    app = server.build(folder / "settings.json")
    app.sharing.run = lambda cmd, **kw: (sent.append((cmd, kw["input"])), SimpleNamespace(returncode=0))[1]
    return app


main = mac("main")
main.s.update({"prompt": "Terms: oikos.", "church_name": "", "campus_name": "Main"})
assert "General vocabulary" in transfer.contents(main) and "Church name" not in transfer.contents(main)
assert "Planning Center timing" in transfer.contents(main) and "Logo" not in transfer.contents(main)

# only a Mac app set up for the server may send
for key, host in ((None, "root@example.org"), ("k", "")):
    main.local_key = key
    main.s.set_internal(droplet=host)
    try:
        server.sharing_action(main, {"action": "send"})
        raise AssertionError("sent")
    except ValueError:
        pass
main.local_key = "k"
main.s.set_internal(droplet="root@example.org")
got = server.sharing_action(main, {"action": "send"})
assert got["can_send"] and "General vocabulary" in got["sends"]
cmd, text = sent[-1]
assert cmd[:2] == ["ssh", "root@example.org"] and sharing.SERVER_FILE in cmd[2]
assert "relay" not in json.loads(text)["settings"] and "droplet" not in text

TOKEN = "t" * 32
hub = relay.Relay(TOKEN)
hub.settings_file = tmp / "server-settings.json"
web = relay.serve(hub, ("127.0.0.1", 0))
url = f"http://127.0.0.1:{web.server_address[1]}"
campus = mac("campus")
campus.s.update({"campus_name": "North"})
(tmp / "campus" / "relay.json").write_text(json.dumps({"url": url, "token": TOKEN}))
assert campus.sharing.fetch() and not campus.sharing.apply()  # nothing sent yet
hub.settings_file.write_text(text)
try:
    urllib.request.urlopen(url + "/shared-settings", timeout=10)
    raise AssertionError("open to anyone")
except urllib.error.HTTPError as e:
    assert e.code == 403

before = campus.s.d["prompt"]
assert campus.sharing.fetch()
campus.engine.state = "running"
assert not campus.sharing.apply() and campus.s.d["prompt"] == before and "captions are off" in campus.sharing.message()
campus.engine.state = "stopped"
assert campus.sharing.apply()
assert campus.s.d["prompt"] == "Terms: oikos." and campus.s.d["campus_name"] == "North"
assert "General vocabulary" in campus.sharing.message() and "from Main" in campus.sharing.message()

# once only: an undo is not overwritten, also after a restart
campus.local_key = "k"
server.transfer_action(campus, {"action": "undo"})
server.transfer_action(campus, {"action": "apply"})
assert campus.s.d["prompt"] == before
again = mac("campus")
assert again.sharing.fetch() and not again.sharing.apply() and again.s.d["prompt"] == before

# a newer send is applied; a broken one changes nothing
main.s.update({"prompt": "Terms: Hosea."})
main.sharing.send("root@example.org", now=lambda: datetime(2030, 1, 1))
hub.settings_file.write_text(sent[-1][1])
assert again.sharing.fetch() and again.sharing.apply() and again.s.d["prompt"] == "Terms: Hosea."
hub.settings_file.write_text(json.dumps({"made": "2031-01-01", "kind": "other"}))
assert not again.sharing.fetch() and not again.sharing.apply() and "can't be used" in again.sharing.message()
web.shutdown()
web.server_close()
assert not again.sharing.fetch() and again.sharing.message()
print("sharing ok")
