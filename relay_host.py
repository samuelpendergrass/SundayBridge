"""
Runs ON THE DROPLET (deploy_relay.py calls it). Keeps one relay per campus.

A campus is a settings file, /etc/captions-relay/NAME.env, holding its port and secret token.
Each runs as captions-relay@NAME, and Caddy serves it at https://DOMAIN/NAME/.
Its service logs are in /var/lib/captions-relay/NAME, readable by root only; removing a campus leaves them.

  python3 relay_host.py add NAME DOMAIN     add a campus (or reapply); prints its token as JSON
  python3 relay_host.py remove NAME DOMAIN
  python3 relay_host.py site ADDRESS        set up the monitoring website (monitor.py) at https://ADDRESS/, with
                                            {"client_id", "client_secret"} as JSON on stdin ("" keeps the saved ones); prints the link that
                                            makes whoever signs in with it the owner

The website's files are in /etc/captions-monitor: site.env (its Planning Center registration), read.env (the
read-only key the relays give it their logs for) and campuses.json (the relays' ports, no keys).
"""
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,28}[a-z0-9])?")
DOMAIN = re.compile(r"([a-z0-9-]+\.)+[a-z]{2,}")
FIRST_PORT = 8101
SITE_PORT = 8090
CLAIM_FOR = 24 * 3600  # how long the owner's link works

UNIT = """[Unit]
Description=Caption relay (%i)
After=network.target

[Service]
EnvironmentFile=/etc/captions-relay/%i.env
EnvironmentFile=-/etc/captions-monitor/read.env
ExecStart=/usr/bin/python3 /opt/captions/relay.py --port ${CAPTIONS_PORT}
WorkingDirectory=/opt/captions
DynamicUser=yes
StateDirectory=captions-relay/%i
StateDirectoryMode=0700
Environment=PYTHONDONTWRITEBYTECODE=1
Restart=always
RestartSec=2
LimitNOFILE=8192

[Install]
WantedBy=multi-user.target
"""


SITE_UNIT = f"""[Unit]
Description=Captions monitoring website
After=network.target

[Service]
EnvironmentFile=/etc/captions-monitor/site.env
EnvironmentFile=/etc/captions-monitor/read.env
ExecStart=/usr/bin/python3 /opt/captions/monitor.py --port {SITE_PORT}
WorkingDirectory=/opt/captions
DynamicUser=yes
StateDirectory=captions-monitor
StateDirectoryMode=0700
Environment=PYTHONDONTWRITEBYTECODE=1
Restart=always
RestartSec=2
LimitNOFILE=8192

[Install]
WantedBy=multi-user.target
"""


def private(path, text):
    """Written so that only root can read it, from the first byte."""
    path.unlink(missing_ok=True)
    path.touch(mode=0o600)
    path.write_text(text)


def site_folder(conf):
    folder = Path(conf).with_name("captions-monitor")
    folder.mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o755)  # the website, which is not root, reads campuses.json
    return folder


def site_address(conf):
    """The website's address, or "" when it is not set up."""
    try:
        return re.search(r"^MONITOR_URL=https://(\S+)$", (site_folder(conf) / "site.env").read_text(), re.M).group(1)
    except (OSError, AttributeError):
        return ""


def add_site(conf, address, given):
    """Keeps the registration, and returns the owner's one-time code ("" when nothing new was given). Only its hash is kept."""
    client, secret = (str(given.get(k) or "").strip() for k in ("client_id", "client_secret"))
    if not client and not secret:  # the same registration again; whoever is the owner stays the owner
        try:
            saved = (site_folder(conf) / "site.env").read_text()
        except OSError:
            sys.exit("Enter the Client ID and the Secret from Planning Center the first time")
        private(site_folder(conf) / "site.env", re.sub(r"^MONITOR_URL=.*$", f"MONITOR_URL=https://{address}", saved, flags=re.M))
        return ""
    for text in (client, secret):  # they go in a settings file
        if not re.fullmatch(r"[A-Za-z0-9_.~+/=-]{8,300}", text):
            sys.exit("The Client ID and Secret should be copied whole from Planning Center")
    code = secrets.token_urlsafe(32)
    private(site_folder(conf) / "site.env",
            f"MONITOR_URL=https://{address}\nPCO_CLIENT_ID={client}\nPCO_CLIENT_SECRET={secret}\n"
            f"CLAIM_HASH={hashlib.sha256(code.encode()).hexdigest()}\nCLAIM_UNTIL={int(time.time()) + CLAIM_FOR}\n")
    return code


def campuses(conf):
    """name -> {"port", "token"} for every campus set up."""
    out = {}
    for f in sorted(Path(conf).glob("*.env")):
        d = dict(line.split("=", 1) for line in f.read_text().splitlines() if "=" in line)
        out[f.stem] = {"port": int(d["CAPTIONS_PORT"]), "token": d["CAPTIONS_TOKEN"]}
    return out


def add(conf, name):
    """The campus's entry; an existing one keeps its port and token."""
    conf = Path(conf)
    conf.mkdir(parents=True, exist_ok=True)
    have = campuses(conf)
    if name not in have:
        used = {c["port"] for c in have.values()}
        port = next(p for p in range(FIRST_PORT, FIRST_PORT + 500) if p not in used)
        token = secrets.token_urlsafe(32)
        f = conf / f"{name}.env"
        f.touch(mode=0o600)
        f.write_text(f"CAPTIONS_PORT={port}\nCAPTIONS_TOKEN={token}\n")
        have = campuses(conf)
    return have[name]


def caddyfile(domain, all_campuses, site=""):
    blocks = "".join(
        f"\tredir /{n} /{n}/ 308\n"
        f"\thandle_path /{n}/* {{\n"
        f"\t\treverse_proxy 127.0.0.1:{c['port']} {{\n"
        f"\t\t\tflush_interval -1\n"
        f"\t\t}}\n"
        f"\t}}\n"
        for n, c in sorted(all_campuses.items()))
    main = f"{domain} {{\n{blocks}\thandle {{\n\t\trespond \"Not found\" 404\n\t}}\n}}\n"
    if site:  # after the captions, whose address deploy_relay.py reads from the first line
        main += f"{site} {{\n\treverse_proxy 127.0.0.1:{SITE_PORT} {{\n\t\tflush_interval -1\n\t}}\n}}\n"
    return main


def run(*cmd, check=True):
    # stdout is kept for the JSON answer
    subprocess.run(cmd, check=check, stdout=sys.stderr)


def running(unit, tries=5):
    """Waits out a restart in progress, as a crashing relay comes back every 2 seconds."""
    for i in range(tries):
        if subprocess.run(["systemctl", "is-active", "--quiet", unit]).returncode == 0:
            return True
        if i < tries - 1:
            subprocess.run(["sleep", "2"])
    return False


def why(unit):
    """The unit's log goes to stderr in full; the app shows only the last line, so it gets the error."""
    log = subprocess.run(["journalctl", "-u", unit, "-n", "40", "--no-pager", "-o", "cat"],
                         text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
    print(log, file=sys.stderr)
    lines = [ln.strip() for ln in log.splitlines() if ln.strip()]
    errors = [ln for ln in lines if "Error" in ln or "error:" in ln]
    return (errors or lines or ["no log"])[-1][:160]


def domain_in_use(caddy):
    """The captions' address, from the Caddy settings written before."""
    try:
        first = re.match(r"(\S+) \{", Path(caddy).read_text())
    except OSError:
        return ""
    return first.group(1) if first and DOMAIN.fullmatch(first.group(1)) else ""


def main(argv, conf="/etc/captions-relay", caddy="/etc/caddy/Caddyfile",
         units="/etc/systemd/system", run=run, alive=None, stdin=sys.stdin):
    alive = alive or running
    if len(argv) == 2 and argv[0] == "site":
        action, name, address, domain = "site", "site", argv[1], domain_in_use(caddy)
        if not DOMAIN.fullmatch(address):
            sys.exit("That is not a web address")
        if not domain or not campuses(conf):
            sys.exit("Set up a campus first")
        if address == domain:
            sys.exit("The website needs its own address, not the one phones use")
    elif len(argv) == 3 and argv[0] in ("add", "remove"):
        action, name, domain = argv
    else:
        sys.exit(__doc__)
    if not NAME.fullmatch(name):
        sys.exit("A campus name uses lower-case letters, numbers and hyphens, like north-side")
    if not DOMAIN.fullmatch(domain):
        sys.exit("That is not a domain name")
    units = Path(units)
    # the single relay of the first version
    old = units / "captions-relay.service"
    if old.exists():
        run("systemctl", "disable", "--now", "captions-relay", check=False)
        old.unlink()
        Path(str(conf) + ".env").unlink(missing_ok=True)
    (units / "captions-relay@.service").write_text(UNIT)

    folder = site_folder(conf)
    if not (folder / "read.env").exists():
        private(folder / "read.env", f"MONITOR_TOKEN={secrets.token_urlsafe(32)}\n")
    entry = code = None
    if action == "add":
        entry = add(conf, name)
    elif action == "site":
        code = add_site(conf, address, json.load(stdin))
        (units / "captions-monitor.service").write_text(SITE_UNIT)
    else:
        if name not in campuses(conf):
            sys.exit(f"There is no campus called {name}")
        run("systemctl", "disable", "--now", f"captions-relay@{name}", check=False)
        (Path(conf) / f"{name}.env").unlink()

    every = campuses(conf)
    site = site_address(conf)
    (folder / "campuses.json").write_text(json.dumps({n: c["port"] for n, c in every.items()}))
    os.chmod(folder / "campuses.json", 0o644)
    Path(caddy).write_text(caddyfile(domain, every, site))
    os.chmod(caddy, 0o644)
    run("systemctl", "daemon-reload")
    for n in every:  # restart all, so every campus runs the code just copied
        run("systemctl", "enable", f"captions-relay@{n}")
        run("systemctl", "restart", f"captions-relay@{n}")
    if site:
        run("systemctl", "enable", "captions-monitor")
        run("systemctl", "restart", "captions-monitor")
    run("systemctl", "enable", "caddy")
    run("systemctl", "restart", "caddy")
    run("sleep", "2")
    down = [u for u in [f"captions-relay@{n}" for n in every] + (["captions-monitor"] if site else []) + ["caddy"]
            if not alive(u)]
    if down:
        sys.exit("; ".join(f"{u} is not running on the server ({why(u)})" for u in down))
    if action == "site":
        return print(json.dumps({"site": f"https://{site}/", "claim": code and f"https://{site}/claim?code={code}"}))
    print(json.dumps({"campuses": sorted(every), "token": entry and entry["token"]}))


if __name__ == "__main__":
    main(sys.argv[1:])
