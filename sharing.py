"""
Sending this Mac's settings to every campus through the server (Settings, Campuses).

What travels is exactly what Export settings saves (transfer.py). The sending Mac writes it to the droplet
over SSH; each campus Mac reads it from its own relay with its campus key and applies it once, when its
captions are off. "Undo last import" puts back what it replaced.
"""
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import transfer

FILE = "settings-shared.json"        # what this Mac last sent or received
INCOMING = "settings-incoming.json"
SERVER_FILE = "/opt/captions/shared-settings.json"
FETCH_EVERY, APPLY_EVERY = 300.0, 30.0


class Sharing:
    def __init__(self, app, folder, clean, profile_keys, sniff, max_image,
                 opener=urllib.request.urlopen, run=subprocess.run):
        self.app, self.folder = app, Path(folder)
        self.checks = (clean, profile_keys, sniff, max_image)
        self.opener, self.run = opener, run
        self.lock = threading.RLock()
        self.pending = None      # received, waiting for captions to be off
        self.problem = ""
        self.wake, self._quit = threading.Event(), threading.Event()
        try:
            self.state = dict(json.loads((self.folder / FILE).read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.state = {}

    def _save(self, **changes):
        self.state.update(changes)
        tmp = self.folder / (FILE + ".tmp")
        tmp.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        tmp.replace(self.folder / FILE)

    # ---- sending --------------------------------------------------------------
    def send(self, host, now=datetime.now):
        data = transfer.export(self.app)
        data["made"] = now().astimezone(timezone.utc).isoformat(timespec="seconds")
        try:
            self.run(["ssh", host, f"mkdir -p /opt/captions && cat > {SERVER_FILE}.tmp && "
                      f"chmod 644 {SERVER_FILE}.tmp && mv {SERVER_FILE}.tmp {SERVER_FILE}"],
                     input=json.dumps(data, ensure_ascii=False))
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValueError(f"Couldn't reach the server: {e}") from None
        except RuntimeError as e:
            raise ValueError(str(e)) from None
        with self.lock:  # this Mac already has them
            self.pending = None
            self._save(seen=data["made"])

    # ---- receiving ------------------------------------------------------------
    def fetch(self):
        try:
            cfg = json.loads((self.folder / "relay.json").read_text(encoding="utf-8"))
            url, token = str(cfg["url"]).rstrip("/"), str(cfg["token"])
        except (OSError, ValueError, KeyError, TypeError):
            self.problem = ""
            return False
        req = urllib.request.Request(url + "/shared-settings", headers={"Authorization": f"Bearer {token}"})
        try:
            with self.opener(req, timeout=60) as resp:
                raw = resp.read(transfer.MAX_FILE + 1)
            made = str(json.loads(raw.decode("utf-8")).get("made") or "")
            with self.lock:
                if made and made > str(self.state.get("seen") or ""):  # never an older or a handled one
                    (self.folder / INCOMING).write_bytes(raw)
                    self.pending = (made, transfer.read(self.folder / INCOMING, *self.checks))
        except urllib.error.HTTPError as e:
            self.problem = ("The server doesn't share settings yet. Use Set up this campus once."
                            if e.code == 404 else f"The server didn't give the shared settings ({e.code}).")
            return False
        except (OSError, AttributeError, UnicodeDecodeError, json.JSONDecodeError):
            self.problem = "Couldn't reach the server for shared settings."
            return False
        except ValueError as e:  # transfer.read says what is wrong with them
            self.problem = f"The shared settings can't be used here. {e}"
            return False
        self.problem = ""
        return True

    def apply(self):
        """Applies what was received, unless captions are on."""
        with self.lock:
            if self.pending is None or self.app.engine.state in ("running", "loading"):
                return False
            (made, incoming), self.pending = self.pending, None
            changed = transfer.changes(self.app, incoming)
            if changed:  # nothing to change must not replace the last undo
                transfer.apply(self.app, incoming)
                self._save(seen=made, received={"at": datetime.now().isoformat(timespec="minutes"),
                                                "from": incoming["from"], "changes": changed})
            else:
                self._save(seen=made)
            return bool(changed)

    def message(self):
        with self.lock:
            if self.pending is not None:
                return "New settings have arrived. They apply when captions are off."
            if self.problem:
                return self.problem
            got = self.state.get("received")
        if not got:
            return ""
        source = f" from {got['from']}" if got.get("from") else ""
        return f"Settings{source} applied {got['at'].replace('T', ' at ')}: {', '.join(got['changes'])}."

    # ---- in the background ------------------------------------------------------
    def run_forever(self):
        since = FETCH_EVERY
        while not self._quit.is_set():
            try:
                if since >= FETCH_EVERY:
                    since = 0.0
                    self.fetch()
                self.apply()
            except Exception as e:  # noqa: BLE001  (the thread must survive)
                print(f"[sharing] {type(e).__name__}: {e}", file=sys.stderr)
            if self.wake.wait(APPLY_EVERY):
                self.wake.clear()
                since = FETCH_EVERY
            else:
                since += APPLY_EVERY

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()
