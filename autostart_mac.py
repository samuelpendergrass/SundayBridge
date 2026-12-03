#!/usr/bin/env python3
"""
Keep the caption server running on the Mac: it starts at login and again if it quits.

  python autostart_mac.py install     (run inside the .venv you use for server.py)
  python autostart_mac.py uninstall

The server only waits; captions start from the schedule on the operator page.
Output goes to server.log next to this file (it includes the operator PIN).
"""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL = "church.captions.server"
HERE = Path(__file__).resolve().parent
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def plist(python=sys.executable, folder=HERE):
    log = str(folder / "server.log")
    return {
        "Label": LABEL,
        # caffeinate keeps the Mac from idle sleeping while the server runs
        "ProgramArguments": ["/usr/bin/caffeinate", "-i", str(python), str(folder / "server.py")],
        "WorkingDirectory": str(folder),
        "RunAtLoad": True,
        "KeepAlive": True,
        # login agents get a bare PATH; Homebrew's folders are needed to find ffmpeg
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                                 "PYTHONUNBUFFERED": "1"},
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    if action not in ("install", "uninstall"):
        sys.exit(__doc__)
    if sys.platform != "darwin":
        sys.exit("This only works on macOS.")
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
    if action == "uninstall":
        PLIST.unlink(missing_ok=True)
        print("Removed. The server no longer starts by itself.")
        return
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps(plist()))
    subprocess.run(["launchctl", "bootstrap", domain, str(PLIST)], check=True)
    print(f"Installed. The server is starting now; see {HERE / 'server.log'}")
    print("Stop any copy you started in Terminal, or the ports will clash.")


if __name__ == "__main__":
    main()
