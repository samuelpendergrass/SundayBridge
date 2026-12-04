#!/usr/bin/env python3
"""The data folder, and carrying an earlier install's files into it."""
import os
import plistlib
import tempfile
from pathlib import Path

import paths
import sundaybridge as sb

tmp = Path(tempfile.mkdtemp())
home = tmp / "home"
assert paths.data_dir("darwin", {}, home) == home / "Library" / "Application Support" / "SundayBridge"
assert paths.data_dir("linux", {}) == paths.CODE  # the relay server is unchanged
assert paths.data_dir("darwin", {"SUNDAYBRIDGE_DATA": str(tmp)}) == tmp

old, new = tmp / "project", tmp / "data"
old.mkdir()
new.mkdir()
assert paths.migrate(old, new) == [] and paths.migrate(None, new) == []  # a fresh install
for name in ("settings.json", "relay.json", "relay-north.json", "logo.dat", "transcript.jsonl", "server.py"):
    (old / name).write_text(name)
os.chmod(old / "relay.json", 0o600)
(new / "logo.dat").write_text("newer")
copied = paths.migrate(old, new)
assert copied == ["relay.json", "relay-north.json", "transcript.jsonl", "settings.json"], copied
assert (new / "logo.dat").read_text() == "newer"  # nothing is replaced
assert (new / "relay.json").stat().st_mode & 0o777 == 0o600
assert (old / "settings.json").exists() and not (new / "server.py").exists()
(old / "pco_times.json").write_text("late")
assert paths.migrate(old, new) == []  # once only

# the app finds the project folder through the old start-at-login entry
item = tmp / "login.plist"
paths.PACKAGED = True
assert paths.old_folder(item) is None
item.write_bytes(plistlib.dumps(sb.login_plist("/venv/python", old, packaged=False)))
assert paths.old_folder(item) == old
item.write_bytes(b"not a plist")
assert paths.old_folder(item) is None
paths.PACKAGED = False
assert paths.old_folder(item) == paths.CODE

# start at login: the app starts itself, and does not claim another copy's entry
made = sb.login_plist("/Applications/SundayBridge.app/Contents/MacOS/SundayBridge", packaged=True)
assert made["ProgramArguments"] == ["/Applications/SundayBridge.app/Contents/MacOS/SundayBridge"]
agents = tmp / "agents"
agents.mkdir()
(agents / f"{sb.LABEL}.plist").write_bytes(plistlib.dumps(made))
assert not sb.starts_at_login(agents)
print("paths ok")
