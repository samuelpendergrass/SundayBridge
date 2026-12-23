"""
The Campuses page of the SundayBridge window: what `deploy_relay.py` does, without Terminal. It uses this
Mac's own SSH key for the droplet and never asks for or keeps a password.

  check   looks at the droplet and says what the run could break
  deploy  copies the code and adds the campus (in the background; status() says how it went)
  campuses  what is on the server now
  remove  takes a campus off the server (in the background, like deploy)
  site    sets up the website for every campus (in the background); site_update updates only the website
  use     takes the file made for another Mac and puts it to work on this one
"""
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

import deploy_relay
import paths
import push

IDLE = {"running": False, "error": "", "done": None}


def explain(text):
    """ssh's last words, in terms of what to do about them."""
    text = (text or "").strip()
    if "Permission denied" in text:
        return "The server didn't accept this Mac's SSH key. Add the key to the droplet, or run this from a Mac that has it."
    if "IDENTIFICATION HAS CHANGED" in text:
        return ("The server is not showing the key this Mac remembers. If the droplet was not rebuilt, "
                "don't go on; ask for help first.")
    if "Host key verification failed" in text:
        return "This Mac doesn't recognise the server yet. Use SSH key, then Test the connection."
    if "Could not resolve" in text or "timed out" in text or "Connection refused" in text or "No route" in text:
        return "Couldn't reach the server. Check the address and that this Mac is online."
    return text.splitlines()[-1][:200] if text else "The server setup failed."


def choose_file(prompt, run=subprocess.run):
    """
    The Mac's own "choose a file" window, run as a separate program so that nothing in it can take
    this app down (the window inside the app crashed on Cancel). Returns the path, or None.
    """
    try:
        done = run(["/usr/bin/osascript", "-e", "tell me to activate",
                    "-e", f'POSIX path of (choose file with prompt "{prompt}")'],
                   capture_output=True, text=True, encoding="utf-8", timeout=55)  # the app window gives up at 60
    except subprocess.TimeoutExpired:
        raise ValueError("The file window closed after a minute. Try again.") from None
    except OSError as e:
        raise ValueError(f"Couldn't open the file window: {e}") from None
    if done.returncode != 0:
        if "-128" in (done.stderr or ""):  # Cancel
            return None
        raise ValueError("Couldn't open the file window: " + (done.stderr or "").strip()[-200:])
    return done.stdout.rstrip("\n")


def choose_new_file(prompt, name, run=subprocess.run):
    """The Mac's "save as" window, apart from the app like choose_file. Returns the path, or None."""
    try:
        done = run(["/usr/bin/osascript", "-e", "tell me to activate",
                    "-e", f'POSIX path of (choose file name with prompt "{prompt}" default name "{name}")'],
                   capture_output=True, text=True, encoding="utf-8", timeout=55)
    except subprocess.TimeoutExpired:
        raise ValueError("The file window closed after a minute. Try again.") from None
    except OSError as e:
        raise ValueError(f"Couldn't open the file window: {e}") from None
    if done.returncode != 0:
        if "-128" in (done.stderr or ""):  # Cancel
            return None
        raise ValueError("Couldn't open the file window: " + (done.stderr or "").strip()[-200:])
    return done.stdout.rstrip("\n")


def runner(run=subprocess.run):
    """subprocess.run for ssh and scp that can never sit waiting for someone to type."""
    def go(cmd, **kw):
        cmd = [cmd[0], "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", *cmd[1:]]
        kw.update(check=False, stderr=subprocess.PIPE, text=True, timeout=600)
        done = run(cmd, **kw)
        if done.returncode != 0:
            raise RuntimeError(explain(done.stderr))
        return done
    return go


class Setup:
    def __init__(self, folder=None, run=subprocess.run):
        self.folder, self.run = Path(folder or paths.data_dir()), runner(run)
        self.lock = threading.Lock()
        self.job = dict(IDLE)
        self.thread = None

    def status(self):
        with self.lock:
            return dict(self.job)

    @staticmethod
    def values(body):
        """(host, domain, name, flags), checked the same way the Terminal script checks them."""
        host = str(body.get("host") or "").strip()
        if host and "@" not in host:
            host = "root@" + host
        domain = re.sub(r"^https?://|/.*$", "", str(body.get("domain") or "").strip())
        name = str(body.get("name") or "").strip()
        flags = ["--other-mac"] if body.get("other_mac") else []
        try:
            return deploy_relay.parse([host, domain, name, *flags])
        except SystemExit as e:
            text = str(e).replace("The first value", "The server address").replace("The second value", "The link's domain")
            raise ValueError(text) from None

    def test(self, body):
        """Can this Mac sign in to the server? Nothing is changed. Returns the address used."""
        host = str(body.get("host") or "").strip()
        if "@" not in host:
            host = "root@" + host
        host = self.values({"host": host, "domain": "example.org", "name": "test"})[0]
        try:
            self.run(["ssh", host, "true"])
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValueError(f"Couldn't reach the server: {e}") from None
        except RuntimeError as e:
            raise ValueError(str(e)) from None
        return host

    def look(self, host):
        """(campus names, the domain in use or "") on the server."""
        try:
            seen = self.run(["ssh", host, deploy_relay.LOOK], stdout=subprocess.PIPE).stdout
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ValueError(f"Couldn't reach the server: {e}") from None
        except RuntimeError as e:
            raise ValueError(str(e)) from None
        return deploy_relay.read_droplet(seen)

    def campuses(self, body):
        host = self.values({"host": body.get("host"), "domain": "example.org", "name": "list"})[0]
        names, domain = self.look(host)
        mine = deploy_relay.my_link(self.folder)
        return {"host": host, "domain": domain,
                "campuses": [{"name": n, "mine": mine == f"https://{domain}/{n}"} for n in names]}

    def begin(self, work):
        """Runs work() in the background, one at a time; status() says how it went."""
        with self.lock:
            if self.job["running"]:
                raise ValueError("The server is being changed already.")
            self.job = {"running": True, "error": "", "done": None}

        def go():
            try:
                result, error = work(), ""
            except Exception as e:  # noqa: BLE001  (whatever happens has to reach the screen)
                result, error = None, str(e) or type(e).__name__
                print(f"[relay setup] {type(e).__name__}: {e}", file=sys.stderr)
            with self.lock:
                self.job = {"running": False, "error": error, "done": result}

        self.thread = threading.Thread(target=go, daemon=True)
        self.thread.start()

    def remove(self, body, disconnect=lambda: None):
        """Takes a campus off the server. Its name has to be typed."""
        host = self.values({"host": body.get("host"), "domain": "example.org", "name": "list"})[0]
        names, domain = self.look(host)  # look again: never trust an old list
        name = str(body.get("name") or "")
        if name not in names:
            raise ValueError(f"There is no campus called {name} on the server.")
        if not domain:
            raise ValueError("The server's link settings couldn't be read, so nothing was changed.")
        if str(body.get("typed") or "").strip() != name:
            raise ValueError(f"Type the campus name ({name}) to go ahead.")
        host, domain, name, _ = self.values({"host": host, "domain": domain, "name": name})
        mine = deploy_relay.my_link(self.folder) == f"https://{domain}/{name}"

        def work():
            deploy_relay.install(host, domain, name, ["--remove"], run=self.run, folder=self.folder)
            if mine:  # its key opens nothing now
                (self.folder / "relay.json").unlink(missing_ok=True)
                disconnect()
            return {"removed": name, "mine": mine}

        self.begin(work)
        return {"host": host}

    def check(self, body):
        host, domain, name, flags = self.values(body)
        campuses, current = self.look(host)
        mine = deploy_relay.my_link(self.folder)
        warnings = deploy_relay.dangers(name, domain, flags, campuses, current, mine)
        if not flags and mine and not mine.endswith(f"/{name}"):
            warnings.append(f"This Mac publishes to {mine}/ now. It will switch to https://{domain}/{name}/, "
                            "and phones on the old link will stop getting captions.")
        return {"host": host, "domain": domain, "name": name, "campuses": campuses, "warnings": warnings}

    def deploy(self, body, connect=lambda: None):
        """Starts the setup. A run that could break something needs the campus name typed."""
        seen = self.check(body)  # look again: never trust an old answer
        _, _, name, flags = self.values(body)
        if seen["warnings"] and str(body.get("typed") or "").strip() != name:
            raise ValueError(f"Type the campus name ({name}) to go ahead.")

        def work():
            done = deploy_relay.install(seen["host"], seen["domain"], name, flags, run=self.run, folder=self.folder)
            if not flags:
                connect()
            return done

        self.begin(work)
        return seen

    def site(self, body):
        """The website for every campus (monitor.py), at its own address beside the captions'."""
        host, address, _, _ = self.values({"host": body.get("host"), "domain": body.get("address"), "name": "site"})
        names, domain = self.look(host)
        if not names or not domain:
            raise ValueError("Set up a campus on that server first.")
        if address == domain:
            raise ValueError("The website needs its own address, not the one phones use.")
        client, secret = (str(body.get(k) or "").strip() for k in ("client_id", "client_secret"))
        if bool(client) != bool(secret):
            raise ValueError("Enter both the Client ID and the Secret, or leave both blank to keep the saved ones.")
        self.begin(lambda: deploy_relay.install_site(host, address, client, secret, run=self.run))
        return {"host": host}

    def site_update(self, body):
        """Only the website, with this app's version of it."""
        host = self.values({"host": body.get("host"), "domain": "example.org", "name": "site"})[0]
        self.begin(lambda: deploy_relay.update_site(host, run=self.run))
        return {"host": host}

    def use(self, text, connect=lambda: None):
        """relay.json from a campus file chosen on this Mac."""
        try:
            d = json.loads(text)
            url, token = str(d["url"]), str(d["token"])
            if urlsplit(url).scheme != "https" or not urlsplit(url).netloc or not token:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise ValueError("That isn't a campus file (it should be the relay-NAME.json made on the Campuses page).") from None
        save(self.folder / "relay.json", url, token)
        push.load_config(self.folder / "relay.json")
        connect()
        return url.rstrip("/") + "/"

    def reveal(self, name, run=subprocess.run):
        """Shows a campus file in Finder."""
        if not re.fullmatch(r"[a-z0-9-]{1,30}", str(name)):
            raise ValueError("unknown campus")
        f = self.folder / f"relay-{name}.json"
        if not f.exists():
            raise ValueError("That campus file isn't there any more.")
        if sys.platform == "darwin":
            run(["/usr/bin/open", "-R", str(f)], check=False)


def save(path, url, token):
    """It holds a key: only this Mac user may read it."""
    path.touch(mode=0o600)
    os.chmod(path, 0o600)
    path.write_text(json.dumps({"url": url, "token": token}, indent=2), encoding="utf-8")
