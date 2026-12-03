"""
Runs ON THE DROPLET (deploy_relay.py calls it). Keeps one relay per campus.

A campus is a settings file, /etc/captions-relay/NAME.env, holding its port and secret token.
Each runs as captions-relay@NAME, and Caddy serves it at https://DOMAIN/NAME/.

  python3 relay_host.py add NAME DOMAIN     add a campus (or reapply); prints its token as JSON
  python3 relay_host.py remove NAME DOMAIN
"""
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,28}[a-z0-9])?")
DOMAIN = re.compile(r"([a-z0-9-]+\.)+[a-z]{2,}")
FIRST_PORT = 8101

UNIT = """[Unit]
Description=Caption relay (%i)
After=network.target

[Service]
EnvironmentFile=/etc/captions-relay/%i.env
ExecStart=/usr/bin/python3 /opt/captions/relay.py --port ${CAPTIONS_PORT}
WorkingDirectory=/opt/captions
DynamicUser=yes
Environment=PYTHONDONTWRITEBYTECODE=1
Restart=always
RestartSec=2
LimitNOFILE=8192

[Install]
WantedBy=multi-user.target
"""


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


def caddyfile(domain, all_campuses):
    blocks = "".join(
        f"\tredir /{n} /{n}/ 308\n"
        f"\thandle_path /{n}/* {{\n"
        f"\t\treverse_proxy 127.0.0.1:{c['port']} {{\n"
        f"\t\t\tflush_interval -1\n"
        f"\t\t}}\n"
        f"\t}}\n"
        for n, c in sorted(all_campuses.items()))
    return f"{domain} {{\n{blocks}\thandle {{\n\t\trespond \"Not found\" 404\n\t}}\n}}\n"


def run(*cmd, check=True):
    # stdout is kept for the JSON answer
    subprocess.run(cmd, check=check, stdout=sys.stderr)


def main(argv, conf="/etc/captions-relay", caddy="/etc/caddy/Caddyfile",
         units="/etc/systemd/system", run=run):
    if len(argv) != 3 or argv[0] not in ("add", "remove"):
        sys.exit(__doc__)
    action, name, domain = argv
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

    entry = None
    if action == "add":
        entry = add(conf, name)
    else:
        if name not in campuses(conf):
            sys.exit(f"There is no campus called {name}")
        run("systemctl", "disable", "--now", f"captions-relay@{name}", check=False)
        (Path(conf) / f"{name}.env").unlink()

    every = campuses(conf)
    Path(caddy).write_text(caddyfile(domain, every))
    os.chmod(caddy, 0o644)
    run("systemctl", "daemon-reload")
    for n in every:  # restart all, so every campus runs the code just copied
        run("systemctl", "enable", f"captions-relay@{n}")
        run("systemctl", "restart", f"captions-relay@{n}")
    run("systemctl", "enable", "caddy")
    run("systemctl", "restart", "caddy")
    run("sleep", "2")
    for unit in [f"captions-relay@{n}" for n in every] + ["caddy"]:
        run("systemctl", "is-active", unit)
    print(json.dumps({"campuses": sorted(every), "token": entry and entry["token"]}))


if __name__ == "__main__":
    main(sys.argv[1:])
