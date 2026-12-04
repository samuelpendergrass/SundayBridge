"""
Is there a newer version? Asks the same place `git pull` would, with this Mac's own Git sign-in,
so no extra key is kept. It only looks; nothing is installed or changed.
"""
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(folder=HERE, run=subprocess.run):
    """{"latest": version, "behind": changes not installed, "error": ""}"""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0",  # never sit waiting for a password
           "GIT_SSH_COMMAND": "ssh -o BatchMode=yes"}

    def git(*args):
        done = run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=30, env=env)
        if done.returncode != 0:
            lines = (done.stderr or "").strip().splitlines()
            said = lines[-1][:200] if lines else "git failed"
            if re.search("could not read|Authentication failed|Permission denied|prompts disabled|"
                         "Repository not found", done.stderr or ""):
                said = f"this Mac's GitHub sign-in can't be used without typing it ({said})"
            raise RuntimeError(said)
        return done.stdout

    try:
        git("fetch", "--quiet", "origin", "main")
        behind = int(git("rev-list", "--count", "HEAD..FETCH_HEAD").strip())
        found = re.search(r'^__version__ = "([^"]+)"', git("show", "FETCH_HEAD:server.py"), re.M)
        return {"latest": found.group(1) if found else "", "behind": behind, "error": ""}
    except subprocess.TimeoutExpired:
        return {"latest": "", "behind": 0, "error": "it took too long. Is this Mac online?"}
    except (OSError, ValueError, RuntimeError) as e:
        return {"latest": "", "behind": 0, "error": str(e)}
