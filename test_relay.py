"""Mac to relay to phone, all on this computer. No model needed.   Run: python test_relay.py"""
import json
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import push
import relay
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

    app.set_logo(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
    p.step()
    p.step()
    assert get(base, "/" + r.hub.status["logo"])[1].startswith(b"\x89PNG")

    # the Mac goes quiet: phones are told, then the alert address fails
    clock[0] += relay.STALE + 1
    r.watch()
    assert r.hub.status["live"] is False
    clock[0] += relay.OFFLINE
    assert get(base, "/mac-health")[0] == 503
    p.step()  # the relay asks for everything again
    p.step()
    assert r.hub.status["live"] and lines(r.hub)[-1] == (2, "Second line.")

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
print("relay ok")
