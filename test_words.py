"""Words for one weekend: saved by date, shared through the relay, kept apart from a campus's changes.
Run: python test_words.py"""
import json
import tempfile
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import relay
import server
import words

tmp = Path(tempfile.mkdtemp())
FRIDAY, SATURDAY, SUNDAY = date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 20)
WEEKEND = "2026-12-20"

assert words.day_key(SATURDAY) == words.day_key(SUNDAY) == WEEKEND and words.day_key("2026-12-24") == "2026-12-24"
assert words.label(WEEKEND) == "Weekend of December 19–20" and words.label("2026-12-24") == "Thursday, December 24"
assert words.label("2026-11-01") == "Weekend of October 31 – November 1"
assert words.split("R. T. France, Leon Morris\n  oikos ;\x00, ") == ["R. T. France", "Leon Morris", "oikos"]
assert words.clean_days({"2026-12-20": ["a", "A", 3, "b,c"], "2020-01-01": ["old"], "junk": ["x"], "2026-12-27": "no"},
                        SUNDAY) == {WEEKEND: ["a", "b", "c"]}


class Server:
    """Stands in for the droplet, as ssh sees it."""
    text = ""

    def run(self, cmd, **kw):
        assert cmd[0] == "ssh" and cmd[1] == "root@example.org"
        if "input" in kw:
            self.text = kw["input"]
        return SimpleNamespace(returncode=0, stdout=self.text)


droplet = Server()


def mac(name, today=SATURDAY):
    folder = tmp / name
    folder.mkdir(exist_ok=True)
    s = server.Settings(folder / "settings.json")
    return words.Words(s, folder, today=lambda: today, run=droplet.run, count=lambda t: len(t.split()))


main = mac("main")
main.add(WEEKEND, "R. T. France, Leon Morris, oikos")
assert main.s.d["week_words"] == "This week: R. T. France, Leon Morris, oikos."
assert main.view(WEEKEND)["unsent"]
assert mac("main", FRIDAY).s.d["week_words"] == "" and mac("main", SUNDAY).s.d["week_words"]  # only on its dates
main.s.update({"banner": "x"})
assert "week_words" not in (tmp / "main" / "settings.json").read_text()

droplet.text = json.dumps({"made": "2026-12-01", "days": {"2026-12-24": ["Bethlehem"]}})
main.send("root@example.org", WEEKEND)
sent = json.loads(droplet.text)
assert sent["days"] == {WEEKEND: ["R. T. France", "Leon Morris", "oikos"], "2026-12-24": ["Bethlehem"]}, sent
assert not main.view(WEEKEND)["unsent"] and not main.added

# ---- a campus, through a real relay --------------------------------------------------
TOKEN = "t" * 32
hub = relay.Relay(TOKEN)
hub.words_file = tmp / "server-words.json"
web = relay.serve(hub, ("127.0.0.1", 0))
url = f"http://127.0.0.1:{web.server_address[1]}"
campus = mac("campus")
(tmp / "campus" / "relay.json").write_text(json.dumps({"url": url, "token": TOKEN}))
assert campus.fetch() and campus.words(WEEKEND) == []  # nothing sent yet
hub.words_file.write_text(droplet.text)
assert campus.fetch() and campus.words(WEEKEND) == ["R. T. France", "Leon Morris", "oikos"]
for header in ({}, {"Authorization": "Bearer wrong"}):
    try:
        urllib.request.urlopen(urllib.request.Request(url + "/words", headers=header), timeout=10)
        raise AssertionError("open to anyone")
    except urllib.error.HTTPError as e:
        assert e.code == 403

# the campus's own changes stay when the main list is sent again
campus.add(WEEKEND, "Pastor Jackson")
campus.remove(WEEKEND, "leon morris")
assert campus.words(WEEKEND) == ["R. T. France", "oikos", "Pastor Jackson"]
assert campus.view(WEEKEND)["removed"] == ["leon morris"]
main.add(WEEKEND, "Michael Green")
main.send("root@example.org", WEEKEND, now=lambda: __import__("datetime").datetime(2030, 1, 1))
hub.words_file.write_text(droplet.text)
assert campus.fetch()
assert campus.words(WEEKEND) == ["R. T. France", "oikos", "Michael Green", "Pastor Jackson"]
again = mac("campus")
assert again.words(WEEKEND) == campus.words(WEEKEND)  # kept across a restart, and used when offline
campus.add(WEEKEND, "Leon Morris")  # put back
assert "Leon Morris" in campus.words(WEEKEND) and not campus.view(WEEKEND)["removed"]

# an older list never replaces a newer one; a failed fetch keeps what there is
hub.words_file.write_text(json.dumps({"made": "2000-01-01", "days": {}}))
assert campus.fetch() and "Michael Green" in campus.words(WEEKEND)
web.shutdown()
web.server_close()
assert not campus.fetch() and "Michael Green" in campus.words(WEEKEND) and campus.message

# limits
try:
    main.add(WEEKEND, ",".join(f"w{i}" for i in range(50)))
    raise AssertionError("too many")
except ValueError:
    pass
assert campus.view(WEEKEND)["room"] < words.PROMPT_LIMIT

# ---- the hint Whisper is given ---------------------------------------------------------
import live

assert 'cfg.get("week_words", "")' in Path(live.__file__).read_text()

# ---- the page's actions ------------------------------------------------------------------
s = server.Settings(tmp / "app.json")
h = server.Hub()
app = server.App(s, server.Engine(s, server.Hub(), h), server.Hub(), h, logo_path=tmp / "logo.dat")
view = server.words_action(app, {"action": "add", "date": "2030-06-01", "text": "Tyndale"})
assert view["date"] == "2030-06-02" and view["words"] == [{"text": "Tyndale", "here": True}] and not view["can_send"]
assert server.words_action(app, {"action": "get"})["date"]  # opens on a date of its own choosing
for bad in ({"action": "send", "date": "2030-06-02"}, {"action": "get", "date": "soon"}, {"action": "nope"}):
    try:
        server.words_action(app, bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("words ok")
