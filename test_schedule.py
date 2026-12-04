"""Weekly schedule: start, stop, retry after failure, and the operator's buttons. No model needed.
Run: python test_schedule.py"""
import plistlib
import tempfile
import time
from datetime import datetime
from pathlib import Path

import numpy as np

import autostart_mac
import schedule
import server

SUN = {"days": [6], "start": "09:45", "stop": "11:30"}


def at(day, hhmm):  # December 2026: the 6th is a Sunday
    return datetime.fromisoformat(f"2026-12-{day:02d}T{hhmm}")


def wait(cond):
    for _ in range(500):
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


# windows
assert schedule.windows([SUN], at(6, "10:00"))[0] == (at(6, "09:45"), at(6, "11:30"))
night = {"days": [5], "start": "23:00", "stop": "01:00"}
assert (at(5, "23:00"), at(6, "01:00")) in schedule.windows([night], at(6, "00:30"))
assert schedule.windows([SUN, {**SUN, "start": "11:30", "stop": "13:00"}], at(6, "10:00"))[0] == (
    at(6, "09:45"), at(6, "13:00"))
for bad in ([{**SUN, "days": []}], [{**SUN, "start": "9:45"}], [{**SUN, "stop": "09:45"}], "x"):
    try:
        schedule.clean_entries(bad)
        raise AssertionError(bad)
    except ValueError:
        pass

# scheduler against the real engine with a fake model and audio
fail = {"on": False}


def source(stop):
    while not stop.is_set():
        if fail["on"]:
            raise RuntimeError("input gone")
        time.sleep(0.01)
        yield np.zeros(1600, dtype=np.float32)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    app = server.build(tmp / "settings.json", lambda *a: (lambda audio: ""), source,
                       tmp / "t.jsonl", tmp / "logo")
    s, eng = app.s, app.engine
    now, clock = [at(6, "09:00")], [0.0]
    sch = schedule.Scheduler(s, eng, now=lambda: now[0], clock=lambda: clock[0])
    s.update({"schedule": [SUN], "paused": True})
    running = lambda: eng.state == "running"
    down = lambda: not sch._alive()

    sch.tick()
    assert down() and sch.status() == "Schedule is off."
    s.update({"schedule_on": True})
    sch.tick()
    assert down() and sch.status() == "Next: Sun 9:45 AM to Sun 11:30 AM."

    now[0] = at(6, "09:45")
    sch.tick()
    wait(running)
    assert s.d["paused"] is False  # a pause left on from last week is cleared

    # a failure is retried after the delay, not at once
    fail["on"] = True
    wait(down)
    sch.tick()
    clock[0] += 5
    sch.tick()
    assert down() and "input gone" in sch.status()
    fail["on"] = False
    clock[0] += 30
    sch.tick()
    wait(running)

    # Stop by hand stays stopped; Start by hand takes it back
    assert not sch.by_hand                     # the schedule started these: the app offers no Stop
    sch.operator("start")                      # "retry now" in a scheduled time is still the schedule's
    assert not sch.by_hand
    sch.operator("stop")
    eng.stop()
    for _ in range(3):
        clock[0] += 60
        sch.tick()
    assert down() and sch.status().startswith("Stopped by hand")
    s.update({"paused": True})                 # Live captions was left switched off
    sch.operator("start")
    assert sch.by_hand and sch.info()["by_hand"]
    assert s.d["paused"] is False              # and starts switched on
    eng.start(True)
    wait(running)

    now[0] = at(6, "11:30")
    sch.tick()
    assert down()

    # started by hand outside the schedule: left alone
    eng.start(True)
    wait(running)
    sch.tick()
    assert running()
    eng.stop()

    # monitoring is replaced by captions at the scheduled time; switching the schedule off stops nothing
    eng.start(False)
    wait(lambda: eng.state == "monitoring")
    now[0] = at(13, "10:00")
    sch.tick()
    wait(running)
    s.update({"schedule_on": False})
    sch.tick()
    assert running()
    eng.stop()

    # saved and read back
    assert server.Settings(tmp / "settings.json").d["schedule"] == [SUN]

p = plistlib.loads(plistlib.dumps(autostart_mac.plist("/v/python", Path("/c"))))
assert p["ProgramArguments"][-2:] == ["/v/python", "/c/server.py"] and p["KeepAlive"]
print("schedule ok")
