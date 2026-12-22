"""
Is there a newer version, and (for the downloaded app) installing it.

A copy run from the project folder asks the same place `git pull` would, with this Mac's own Git
sign-in. It only looks; nothing is installed or changed.

The downloaded app reads the repository's public Releases page, so it needs no key. Nothing installs
by itself: someone presses Update. The new app is downloaded, checked and tried before the old one is
replaced, and never while captions are running or about to. (Adapted from Bridgework's updater.)

Test builds are tagged v1.61.0-test.12 (the workflow's run number). Only a Mac already running a test build
is offered them; every other Mac skips them. A test build ranks above the plain version it was built from,
and below the next one, so a test Mac moves back to the regular releases when a newer one comes out.
"""
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = "samuelpendergrass/SundayBridge"
RELEASES = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
ASSET = "SundayBridge.zip"
APP_NAME = "SundayBridge.app"
BUNDLE_ID = "church.sundaybridge"
PENDING = "update.json"  # in the data folder: the version being installed, to say if it didn't take
CHECK_EVERY = 6 * 60 * 60
QUIET_BEFORE = timedelta(minutes=30)  # no update this close to scheduled captions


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


# ---- the downloaded app ---------------------------------------------------
class UpdateError(Exception):
    """Something the person can read and act on."""


def numbers(version):
    """"v1.55.0" -> (1, 55, 0, 0); "1.55.0-test.12" -> (1, 55, 0, 12); None for anything else."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?(?:-test\.(\d+))?", str(version or "").strip())
    return tuple(int(x or 0) for x in m.groups()) if m else None


def is_test(version):
    n = numbers(version)
    return bool(n and n[3])


def label(n):
    """(1, 55, 0, 12) -> "1.55.0-test.12"."""
    return ".".join(map(str, n[:3])) + (f"-test.{n[3]}" if n[3] else "")


def _open(url, timeout):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json" if "api." in url
                                               else "application/octet-stream", "User-Agent": "SundayBridge"})
    return urllib.request.urlopen(req, timeout=timeout)


def latest(opener=_open, tests=False):
    """The highest published version that has the app attached, or None. Pre-releases count: all are.
    Test builds count only with tests=True."""
    try:
        with opener(RELEASES, 30) as resp:
            releases = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("GitHub shows no releases. Is the repository public?") from None
        if e.code in (403, 429):
            raise UpdateError("GitHub is limiting requests from this network. Try again in an hour.") from None
        raise UpdateError(f"GitHub answered {e.code}.") from None
    except (OSError, ValueError) as e:
        raise UpdateError(f"Couldn't reach GitHub. Is this Mac online? ({getattr(e, 'reason', e)})") from None
    found = None
    for r in releases if isinstance(releases, list) else []:
        version = numbers(r.get("tag_name"))
        asset = next((a for a in r.get("assets") or [] if a.get("name") == ASSET), None)
        if r.get("draft") or not version or not asset or (version[3] and not tests):
            continue
        url = str(asset.get("browser_download_url") or "")
        if url.startswith(DOWNLOADS) and (not found or version > numbers(found["version"])):
            found = {"version": label(version), "url": url, "size": int(asset.get("size") or 0),
                     "digest": str(asset.get("digest") or "")}
    return found


def app_bundle(executable=None):
    """The .app this process runs from, or None."""
    for p in Path(executable or sys.executable).resolve().parents:
        if p.suffix == ".app":
            return p
    return None


def download(release, dest, opener=_open, progress=lambda done: None):
    done, digest = 0, hashlib.sha256()
    try:
        with opener(release["url"], 60) as resp, open(dest, "wb") as f:
            while True:
                chunk = resp.read(1 << 18)
                if not chunk:
                    break
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(done)
    except OSError as e:
        raise UpdateError(f"The download failed: {getattr(e, 'reason', e)}") from None
    if release.get("size") and done != release["size"]:
        raise UpdateError("The download was cut short. Try again.")
    want = release.get("digest") or ""
    if want.startswith("sha256:") and want[7:] != digest.hexdigest():
        raise UpdateError("The download doesn't match what was published, so it wasn't used.")


def unpack(zip_path, into, version, run=subprocess.run):
    """Unzips with ditto (keeps the signature and permissions), then checks and tries the new app."""
    def must(cmd, why, **kw):
        try:
            done = run(cmd, capture_output=True, text=True, **kw)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise UpdateError(f"{why} ({e})") from None
        if done.returncode != 0:
            raise UpdateError(f"{why} ({(done.stderr or done.stdout or '').strip()[-200:]})")

    must(["/usr/bin/ditto", "-x", "-k", str(zip_path), str(into)], "Couldn't unpack the update.", timeout=600)
    app = Path(into) / APP_NAME
    try:
        info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        raise UpdateError("The download isn't a SundayBridge app.") from None
    if (info.get("CFBundleIdentifier") != BUNDLE_ID
            or numbers(info.get("CFBundleShortVersionString")) != numbers(version)):
        raise UpdateError("The download isn't the version it says it is.")
    must(["/usr/bin/codesign", "--verify", "--deep", str(app)], "The download is damaged.", timeout=600)
    # starts it without a window or microphone, so that a build that can't run never replaces one that can
    must([str(app / "Contents" / "MacOS" / "SundayBridge"), "--self-test"],
         "The new version didn't pass its own check, so nothing was changed.", timeout=600,
         env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
    return app


# Waits for the app to quit, swaps the new one in and opens it. The old copy is put back if that fails.
SWAP_SCRIPT = """#!/bin/bash
# swap.sh OLD_APP NEW_APP PID WORK_FOLDER
OLD="$1"; NEW="$2"; PID="$3"; WORK="$4"; BAK="$OLD.previous"
for _ in $(seq 1 300); do kill -0 "$PID" 2>/dev/null || break; sleep 0.2; done
kill -0 "$PID" 2>/dev/null && exit 1   # it never quit: change nothing
rm -rf "$BAK"
if mv "$OLD" "$BAK"; then
  if ditto "$NEW" "$OLD"; then
    xattr -dr com.apple.quarantine "$OLD" 2>/dev/null
    rm -rf "$BAK"
  else
    rm -rf "$OLD"; mv "$BAK" "$OLD"
  fi
fi
rm -rf "$WORK"
open "$OLD"
"""


class Updater:
    """What the app's window shows about updates, and the one update that can be running."""

    def __init__(self, version, folder, engine, scheduler, packaged, opener=_open, run=subprocess.run,
                 popen=subprocess.Popen, executable=None, now=datetime.now):
        self.version, self.folder, self.engine, self.scheduler = version, Path(folder), engine, scheduler
        self.packaged, self.opener, self.run, self.popen, self.now = packaged, opener, run, popen, now
        self.executable = executable
        self.quit = None  # set by the Mac app
        self.lock = threading.Lock()
        self.release = None
        self.info = {"available": "", "stage": "", "percent": 0, "error": "", "checked": False}
        self._stop = threading.Event()
        self.thread = None
        self._say_if_not_installed()

    def status(self):
        with self.lock:
            return dict(self.info)

    def _set(self, **kw):
        with self.lock:
            self.info.update(kw)

    def _say_if_not_installed(self):
        marker = self.folder / PENDING
        try:
            wanted = json.loads(marker.read_text(encoding="utf-8"))["version"]
            marker.unlink()
        except (OSError, ValueError, KeyError, TypeError):
            return
        if numbers(wanted) and numbers(wanted) != numbers(self.version):
            self.info["error"] = f"The update to {wanted} didn't install. This is still {self.version}."

    def check(self):
        """Looks on GitHub. Returns status(); a problem is in "error"."""
        try:
            release = latest(self.opener, tests=is_test(self.version))
        except UpdateError as e:
            self._set(error=str(e), checked=True)
            return self.status()
        newer = release if release and numbers(release["version"]) > numbers(self.version) else None
        with self.lock:
            self.release = newer
            self.info.update(available=newer["version"] if newer else "", error="", checked=True)
        return self.status()

    def busy(self):
        """Why an update must not happen now, or ""."""
        if self.engine.state in ("running", "loading"):
            return "Captions are live. Update after they end."
        try:
            now = self.now()
            window, upcoming = self.scheduler._current(now)
        except (ValueError, TypeError):
            return ""
        if window and not self.scheduler.held:
            return "Captions are scheduled now. Update after they end."
        if any(now < start <= now + QUIET_BEFORE for start, _ in upcoming):
            return "Captions are about to start. Update after the service."
        return ""

    def install(self):
        """Starts the update in the background; status() says how it goes."""
        bundle = app_bundle(self.executable)
        if not self.packaged or not self.quit or bundle is None:
            raise ValueError("Only the downloaded app can update itself. In the project folder, use git pull.")
        if not os.access(bundle.parent, os.W_OK) or not os.access(bundle, os.W_OK):
            raise ValueError("This copy can't be replaced where it is. Move SundayBridge to Applications, "
                             "open it from there and try again.")
        why = self.busy()
        if why:
            raise ValueError(why)
        with self.lock:
            if self.info["stage"]:
                raise ValueError("An update is running already.")
            if not self.release:
                raise ValueError("Check for updates first.")
            release = dict(self.release)
            self.info.update(stage="Downloading", percent=0, error="")
        self.thread = threading.Thread(target=self._install, args=(release, bundle), daemon=True)
        self.thread.start()

    def _install(self, release, bundle):
        work = None
        try:
            work = Path(tempfile.mkdtemp(prefix="sundaybridge-update-"))
            zip_path = work / ASSET
            download(release, zip_path, self.opener,
                     lambda done: self._set(percent=int(100 * done / release["size"]) if release["size"] else 0))
            self._set(stage="Checking the new version")
            new = unpack(zip_path, work / "new", release["version"], self.run)
            zip_path.unlink(missing_ok=True)
            why = self.busy()  # a service may have started while this was downloading
            if why:
                raise UpdateError(why)
            script = work / "swap.sh"
            script.write_text(SWAP_SCRIPT, encoding="utf-8")
            (self.folder / PENDING).write_text(json.dumps({"version": release["version"]}), encoding="utf-8")
            self._set(stage="Restarting")
            # its own session, so it outlives the app even when the app was started at login
            self.popen(["/bin/bash", str(script), str(bundle), str(new), str(os.getpid()), str(work)],
                       start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
            self.quit()
        except Exception as e:  # noqa: BLE001  (whatever happens has to reach the screen)
            if work:
                shutil.rmtree(work, ignore_errors=True)
            (self.folder / PENDING).unlink(missing_ok=True)
            print(f"[update] {type(e).__name__}: {e}", file=sys.stderr)
            self._set(stage="", percent=0, error=str(e) or type(e).__name__)

    def watch(self):
        """Looks now and every few hours (the downloaded app only)."""
        said = self.info["error"]  # keep "didn't install" on screen past the first look
        while True:
            self.check()
            if said and not self.status()["error"]:
                self._set(error=said)
                said = ""
            if self._stop.wait(CHECK_EVERY):
                return

    def start_thread(self):
        if self.packaged:
            threading.Thread(target=self.watch, daemon=True).start()
