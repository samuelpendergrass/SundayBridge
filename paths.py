"""
Where this copy keeps its settings and other local data.

On a Mac that is ~/Library/Application Support/SundayBridge, shared by the downloaded app and a copy
run from the project folder, so neither a new download nor a `git pull` touches it. Elsewhere (tests,
the relay server) it stays beside the code.
"""
import os
import plistlib
import shutil
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parent
PACKAGED = bool(getattr(sys, "frozen", False))  # running as the downloaded app
LOGIN_ITEM = Path.home() / "Library" / "LaunchAgents" / "church.sundaybridge.plist"

# settings.json is last: once it is there the move counts as done, so a failed copy is tried again
LOCAL_FILES = ("pco_times.json", "logo.dat", "submark.dat", "relay.json", "relay-*.json",
               "transcript.jsonl", "settings.json")


def data_dir(platform=sys.platform, env=os.environ, home=None):
    if env.get("SUNDAYBRIDGE_DATA"):
        return Path(env["SUNDAYBRIDGE_DATA"])
    if platform == "darwin":
        return (home or Path.home()) / "Library" / "Application Support" / "SundayBridge"
    return CODE


def old_folder(login_item=LOGIN_ITEM):
    """The project folder an earlier install kept its data in, or None."""
    if not PACKAGED:
        return CODE
    # the app can't know where the project was, unless that copy was set to start at login
    try:
        return Path(plistlib.loads(login_item.read_bytes())["WorkingDirectory"])
    except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
        return None


def migrate(source, dest):
    """
    Copies an earlier install's files into the data folder, once. The originals are left alone and
    nothing already in the data folder is replaced. Returns the names copied.
    """
    dest = Path(dest)
    if source is None:
        return []
    source = Path(source)
    if (dest / "settings.json").exists() or not (source / "settings.json").is_file():
        return []
    copied = []
    for pattern in LOCAL_FILES:
        for f in sorted(source.glob(pattern)):
            to = dest / f.name
            if to.exists():
                continue
            part = dest / (f.name + ".part")
            shutil.copy2(f, part)  # keeps the owner-only permission on the relay key files
            part.replace(to)
            copied.append(f.name)
    return copied


def prepare():
    """The data folder, made and filled from an earlier install if need be. Call before reading it."""
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    if folder != CODE:
        copied = migrate(old_folder(), folder)
        if copied:
            print(f"Copied {', '.join(copied)} to {folder}")
    return folder
