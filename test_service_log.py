"""Services: the caption log, viewer averages, and their way to the server. No model needed.
Run: python test_service_log.py"""
import json
import re
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import deploy_relay
import relay
import relay_host
import server
import service_log

tmp = Path(tempfile.mkdtemp())
TOKEN = "t" * 32


class Mac:
    """An app with a clock of its own and Planning Center services put in by hand."""

    def __init__(self, name, start):
        self.folder = tmp / name
        self.folder.mkdir(exist_ok=True)
        self.t = start.timestamp()
        self.app = server.build(self.folder / "settings.json")
        self.app.s.update({"campus_name": name.title(), "schedule_on": True, "pco_before": 5, "pco_after": 5})
        self.app.planning.now = lambda: datetime.fromtimestamp(self.t, timezone.utc)
        self.app.scheduler.now = lambda: datetime.fromtimestamp(self.t)
        self.log = self.app.log
        self.log.clock = lambda: self.t
        self.phones = (0, 0)
        self.app.pub_hub.count = lambda: self.phones[0]
        self.app.pub_hub.count_es = lambda: self.phones[1]
        self.app.op_hub.publish = self.number
        self.seq = 0

    def number(self, ev):
        if ev["type"] == "final" and ev.get("text"):
            self.seq += 1
            ev["seq"] = self.seq

    def plan(self, *services):
        self.app.planning.events = [
            {"id": str(i), "plan": "9", "type": "1", "name": "Weekend", "title": title, "series": "Advent", "art": "",
             "start": a.astimezone(timezone.utc).isoformat(), "end": b.astimezone(timezone.utc).isoformat()}
            for i, (title, a, b) in enumerate(services)]

    def on(self, scheduled=True):
        self.app.engine.state = "running"
        self.app.scheduler.inside, self.app.scheduler.by_hand = scheduled, not scheduled

    def off(self):
        self.app.engine.state = "stopped"
        self.app.scheduler.inside = False

    def minutes(self, n, phones=None):
        if phones:
            self.phones = phones
        for _ in range(int(n * 4)):
            self.log.tick()
            self.t += 15

    def say(self, text):
        self.app.engine._emit({"type": "final", "id": 1, "text": text, "t": self.t, "lag": 0.1, "delay": 0.5})


# a line put right after a cut is one line in the log, as it ended up, with its last Spanish
assert service_log.read_captions([
    {"type": "final", "t": 1, "text": "He eats with them?", "seq": 1}, {"type": "translation", "keys": [1], "es": "uno"},
    {"type": "final", "t": 2, "text": "He eats with them and us.", "seq": 1, "rejoin": True},
    {"type": "translation", "keys": [1], "es": "dos"}]) == [{"t": 1, "en": "He eats with them and us.", "es": "dos"}]

nine = datetime(2026, 12, 20, 9, 0)  # a Sunday
hour = timedelta(hours=1)
m = Mac("north", nine - timedelta(minutes=5))
m.plan(("The Light", nine, nine + hour), ("The Light", nine + timedelta(minutes=65), nine + timedelta(minutes=125)))

# five minutes before the service, with nobody there, do not pull its average down
people = {"09:00": ["Ada Pew"], "10:05": ["Ben Font"]}  # each service time has its own people
m.app.planning._chosen = lambda event, when: [{"name": n} for n in people[when[-5:]]]
m.app.words.words = lambda key: ["Bonhoeffer"]
m.app.s.update({"prompt": "Terms: oikos."})
m.on()
m.minutes(5, (0, 0))
m.say("Good morning.")
m.app.engine._on_translation([(1, 1)], "Good morning.", "Buenos días.", 0.2)
m.minutes(30, (10, 2))
people["09:00"] = ["Cy Nave"]  # changed during the service: both were used
changed_at = m.t
m.app.s.update({"paused": True, "row_words": 4})
m.minutes(1, (20, 4))
m.app.s.update({"paused": False})
m.minutes(29, (20, 4))
m.say("Two lines")
m.say("make a sentence.")
m.app.engine._on_translation([(2, 2), (3, 3)], "Two lines make a sentence.", "Dos líneas hacen una frase.", 0.2)
m.app.engine._report_drop("Thanks for watching!", "made up")
# captions never stop between these two services, yet each has its own log
m.minutes(6, (30, 5))
m.say("Second service.")
m.minutes(61, (30, 5))
rows = lambda: server.services_action(m.app, {"action": "list"}, True)["services"]
assert [r["live"] for r in rows()] == [True, False]
m.off()
assert [r["live"] for r in rows()] == [False, False]  # past as soon as captions stop
m.minutes(1.5)
second, first = m.log.local()
assert (first["id"], second["id"]) == ("20261220-0900", "20261220-1005")
assert first["title"] == "The Light" and first["scheduled"] and first["campus"] == "North"
assert service_log.viewers(first) == {"avg": 15.0, "peak": 20, "en": 12.0, "es": 3.0}
assert service_log.viewers(second)["avg"] == 30.0
assert first["vocab"] == {"names": ["Ada Pew", "Cy Nave"], "words": ["Bonhoeffer"], "general": "Terms: oikos."}
kept = first["settings"]
assert kept["start"]["server"] == server.__version__ and kept["start"]["paused"] is False
assert kept["changes"] == [{"t": changed_at, "set": {"paused": True, "row_words": 4}},
                           {"t": changed_at + 60, "set": {"paused": False}}]
assert second["settings"]["start"]["row_words"] == 4 and second["settings"]["changes"] == []
# this goes to the server: nothing that signs in anywhere, also if such a setting is added one day
assert not [k for k in kept["start"] if re.search("pin$|token|secret|password|key|client|host|droplet", k)]
assert m.app.pin not in json.dumps(first) and TOKEN not in json.dumps(first)
assert second["vocab"]["names"] == ["Ben Font"]
assert server.services_action(m.app, {"action": "captions", "id": first["id"]}, True)["vocab"] == first["vocab"]
assert [(x["en"], x["es"]) for x in m.log.captions(first["id"])] == [
    ("Good morning.", "Buenos días."), ("Two lines", "Dos líneas hacen una frase."), ("make a sentence.", "")]
assert "made up" in (m.folder / "services" / "20261220-0900.captions.jsonl").read_text()
assert not (m.folder / "transcript.jsonl").exists()

got = server.services_action(m.app, {"action": "save", "id": first["id"]}, window=False)
assert "Buenos días." in got["text"] and "15 on average" in got["text"] and "made up" not in got["text"]
assert got["name"] == "2026-12-20 The Light North.txt", got["name"]
for lang, has, lacks in (("en", "Good morning.", "Buenos días."), ("es", "Buenos días.", "Good morning.")):
    one_ = server.services_action(m.app, {"action": "save", "id": first["id"], "lang": lang}, window=False)
    assert has in one_["text"] and lacks not in one_["text"]
assert one_["name"].endswith(" Español.txt")
for bad, ident in (("fr", first["id"]), ("es", second["id"])):  # the second has no Spanish
    try:
        server.services_action(m.app, {"action": "save", "id": ident, "lang": bad}, window=False)
        raise AssertionError(bad)
    except ValueError as e:
        assert "Español" in str(e)
saved = tmp / "saved.txt"
server.relay_setup.choose_new_file = lambda prompt, name: str(saved)
assert server.services_action(m.app, {"action": "save", "id": second["id"]}, window=True) == {"saved": str(saved)}
assert "Second service." in saved.read_text(encoding="utf-8")

# started by hand: logged, not averaged; nothing said leaves nothing behind
m.on(scheduled=False)
m.minutes(3, (1, 0))
m.say("A test.")
m.off()
m.minutes(2)
m.on(scheduled=False)
m.minutes(1)
m.off()
m.minutes(2)
assert [s["title"] for s in m.log.local()] == ["Live Captions", "The Light", "The Light"]
v = service_log.averages(m.log.local(), nine.date())
assert v["services"] == 2 and v["avg"] == 22.5 and v["week"] == 45.0

# closed and opened again in the middle: the same service goes on
ten = datetime(2026, 12, 27, 10, 0)
one = Mac("again", ten)
one.plan(("Hosea", ten, ten + hour))
one.on()
one.minutes(3, (4, 0))  # the crash loses the minute it happens in
one.say("Before.")
two = Mac("again", ten + timedelta(minutes=5))  # a crash: the first never finished
two.plan(("Hosea", ten, ten + hour))
two.log.tidy()
assert two.log.local()[0]["ended"] and two.log.local()[0]["lines"] == 1
two.on()
two.minutes(2, (8, 0))
two.say("After.")
two.log.close()
assert len(two.log.local()) == 1 and len(two.log.captions("20261227-1000")) == 2
assert service_log.viewers(two.log.local()[0])["avg"] == 6.0
# a disk that can't be written doesn't stop captions
two.log._open()
two.log.file.close()
two.app.engine.state = "running"
two.say("Still captioned.")
two.log._finish()

# the public link is down: its phones are unknown, so nothing is counted
class Down:
    status = "not connected (x)"


late = Mac("late", ten)
late.plan(("Hosea", ten, ten + hour))
late.on()
late.minutes(2, (9, 1))
late.app.relay = Down()
late.minutes(5, (0, 0))
late.off()
late.minutes(2)
assert service_log.viewers(late.log.local()[0])["avg"] == 9.0

# the old single log is split up once, and stays on the Mac
old = Mac("old", ten)
start = datetime(2026, 12, 6, 9, 0).timestamp()
rows = [{"type": "final", "text": f"Line {i}.", "t": start + i * 5} for i in range(5)]
rows += [{"type": "translation", "text": "Line 4.", "es": "Línea 4.", "t": start + 21}]
rows += [{"type": "final", "text": f"Next {i}.", "t": start + 7200 + i} for i in range(4)]
rows += [{"type": "final", "text": "Only one.", "t": start + 90000}]
(old.folder / "transcript.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n{cut off", encoding="utf-8")
old.log.tidy()
old.log.tidy()
assert [s["lines"] for s in old.log.local()] == [4, 5]
assert server.services_action(old.app, {"action": "captions", "id": old.log.local()[0]["id"]}, True)["vocab"] is None
assert old.log.captions(old.log.local()[1]["id"])[4]["es"] == "Línea 4."

# ---- the server -------------------------------------------------------------------------------
state = tmp / "state"
webs = {}
for name in ("north", "again", "old"):
    r = relay.Relay(TOKEN)
    assert r.services_dir is None
    (state / name).mkdir(parents=True)
    webs[name] = r, relay.serve(r, ("127.0.0.1", 0))


def use(mac, name):
    # the campus's name is the last part of its address; the test relays have one address each
    base = f"http://127.0.0.1:{webs[name][1].server_address[1]}"
    (mac.folder / "relay.json").write_text(json.dumps({"url": f"{base}/{name}", "token": TOKEN}))
    mac.log.opener = lambda req, timeout: urllib.request.urlopen(urllib.request.Request(
        req.full_url.replace(f"/{name}/", "/"), req.data, dict(req.header_items())), timeout=timeout)
    return base


base = use(m, "north")
assert not m.log.send() and "Set up this campus" in m.log.problem  # a relay from before this
webs["north"][0].services_dir = state / "north"
for token, body in (("", None), ("x" * 32, None), ("x" * 32, b"{}")):
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/services", body, {"Authorization": f"Bearer {token}"}))
        raise AssertionError("open to anyone")
    except urllib.error.HTTPError as e:
        assert e.code == 403
for bad in ("../../etc/x", "20261220-0900/../x", ""):
    try:
        urllib.request.urlopen(urllib.request.Request(
            base + "/services", json.dumps({"summary": {"id": bad}, "captions": []}).encode(),
            {"Authorization": f"Bearer {TOKEN}"}))
        raise AssertionError(bad)
    except urllib.error.HTTPError as e:
        assert e.code == 400
assert m.log.send() and m.log.problem == ""
assert len(list((state / "north").glob("*.captions.json"))) == 3
assert not any("made up" in f.read_text() for f in (state / "north").iterdir())  # filtered-out text stays here
posts = []
real = m.log.opener
m.log.opener = lambda req, timeout: (posts.append(req.data), real(req, timeout))[1]
assert m.log.send() and posts == []  # nothing new

webs["again"][0].services_dir = state / "again"
webs["old"][0].services_dir = state / "old"
use(two, "again")
use(old, "old")
assert two.log.send() and old.log.send() and not list((state / "old").iterdir())


# the app lists its own campus only, for the period asked for
m.t = datetime(2026, 12, 28, 8, 0).timestamp()
assert len(server.services_action(m.app, {"action": "list", "days": 28}, True)["services"]) == 3
assert server.services_action(m.app, {"action": "list", "days": 3}, True)["services"] == []
got = server.services_action(m.app, {"action": "captions", "id": first["id"]}, True)
assert got["lines"][0]["en"] == "Good morning."
for ident in ("20261227-1000", "x; reboot", "../settings"):
    try:
        server.services_action(m.app, {"action": "captions", "id": ident}, True)
        raise AssertionError(ident)
    except ValueError:
        pass

# a week still going on does not pull the weekly average down
week = [{"id": "x", "start": f"2026-12-{d}T09:00:00+00:00", "end": "", "ended": "x", "scheduled": True,
         "minutes": [[1, n, n, None]]} for d, n in ((13, 100), (20, 50), (20, 70), (23, 10))]
assert service_log.averages(week, datetime(2026, 12, 23).date())["week"] == 110.0
assert service_log.averages(week, datetime(2026, 12, 23).date())["en"] is None

# kept apart from the web pages, for root only
assert "StateDirectory=captions-relay/%i\nStateDirectoryMode=0700" in relay_host.UNIT
assert "service_log.py" in deploy_relay.FILES
for _, web in webs.values():
    web.shutdown()
print("service log ok")
