#!/usr/bin/env python3
"""
Set up or update the public relay on an Ubuntu droplet. Run on a Mac, in this folder.

  python deploy_relay.py root@DROPLET_IP DOMAIN CAMPUS
      Adds the campus (or updates it) and writes relay.json for THIS Mac.

  ... --other-mac     for a campus whose Mac you are not on: writes relay-CAMPUS.json instead;
                      copy it to that Mac and rename it relay.json
  ... --remove        takes the campus off the droplet

CAMPUS is the last part of the public link, e.g. north gives https://DOMAIN/north/
Running it again for any campus also updates the code for all of them, and restarts them,
so don't run it during a service.

It stops and asks you to type the campus name before anything that could harm another campus:
using a name that already exists for a different Mac, changing the domain, or removing a campus.

First point the domain at the droplet's IP address (an A record), and be able to
`ssh root@DROPLET_IP`. Use a droplet that does nothing else: this replaces its Caddy settings.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import paths
import relay_host

HERE = Path(__file__).resolve().parent
FILES = ["relay.py", "relay_host.py", "server.py", "live.py", "gpu.py", "translate.py", "schedule.py",
         "push.py", "pco.py", "planning.py", "bench.py", "app_page.py", "app_settings.py", "updates.py", "lyrics.py", "relay_setup.py", "deploy_relay.py", "ssh_key.py", "guide.py", "paths.py", "transfer.py", "words.py", "sharing.py", "versions.py", "finder.py", "service_log.py",
         "report.py", "monitor.py", "monitor_page.py"]

SITE_FILES = ["monitor.py", "monitor_page.py", "update_website.sh"]  # all it takes to update only the website

# everything but the final answer goes to stderr, so stdout is just the JSON
SETUP = """set -eu
export DEBIAN_FRONTEND=noninteractive
{{
apt-get update -q
apt-get install -y -q python3-numpy caddy
chmod 755 /opt/captions
chmod 644 /opt/captions/*.py
if ufw status 2>/dev/null | grep -q 'Status: active'; then ufw allow 80/tcp; ufw allow 443/tcp; fi
}} >&2
PYTHONDONTWRITEBYTECODE=1 python3 /opt/captions/relay_host.py {action} {name} {domain}
"""


def parse(argv):
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 3 or flags - {"--other-mac", "--remove"}:
        sys.exit(__doc__)
    host, domain, name = args[0], args[1].lower(), args[2].lower()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.:-]*", host):
        sys.exit("The first value should look like root@203.0.113.5")
    if not relay_host.DOMAIN.fullmatch(domain):
        sys.exit("The second value should be a domain name, like captions.yourchurch.org")
    if not relay_host.NAME.fullmatch(name):
        sys.exit("The campus name uses lower-case letters, numbers and hyphens, like north-side")
    return host, domain, name, flags


# what is on the droplet already: one campus per line, then the Caddy settings
LOOK = "for f in /etc/captions-relay/*.env; do [ -e \"$f\" ] && basename \"$f\" .env; done; echo ---; cat /etc/caddy/Caddyfile 2>/dev/null || true"


def read_droplet(text):
    """(campus names, the domain in use or "") from the output of LOOK."""
    names, _, caddy = text.partition("---")
    first = re.search(r"^(\S+) \{", caddy, re.M)
    domain = first.group(1) if first and relay_host.DOMAIN.fullmatch(first.group(1)) else ""
    return names.split(), domain


def my_link(folder=None):
    """The campus link this Mac publishes to now, or ""."""
    try:
        return json.loads((Path(folder or paths.data_dir()) / "relay.json").read_text(encoding="utf-8"))["url"].rstrip("/")
    except (OSError, ValueError, KeyError, AttributeError):
        return ""


def dangers(name, domain, flags, campuses, current_domain, mine):
    """What this run could break for someone else, in words. Empty when it is safe."""
    out = []
    others = [c for c in campuses if c != name]
    if "--remove" in flags:
        out.append(f"This REMOVES the campus '{name}'. Its public link stops working.")
    elif name in campuses and ("--other-mac" in flags or not mine.endswith(f"/{name}")):
        out.append(f"The campus '{name}' ALREADY EXISTS. This hands out its key: if another Mac is using "
                   "it, the two will overwrite each other's captions on that public link.")
    if current_domain and domain != current_domain and (others or name in campuses):
        out.append(f"The server uses {current_domain}. Changing it to {domain} BREAKS the link of every "
                   "campus until each Mac is set up again.")
    return out


def confirm(name, problems, ask=input):
    print("\n" + "!" * 70)
    for p in problems:
        print(f"WARNING: {p}")
    print("!" * 70)
    try:
        typed = ask(f"\nTo go ahead, type the campus name ({name}). Anything else stops: ")
    except (EOFError, KeyboardInterrupt):
        typed = ""
    return typed.strip() == name


def main():
    host, domain, name, flags = parse(sys.argv[1:])
    remove = "--remove" in flags
    paths.prepare()  # relay.json goes in the data folder
    seen = subprocess.run(["ssh", host, LOOK], check=True, text=True, stdout=subprocess.PIPE).stdout
    problems = dangers(name, domain, flags, *read_droplet(seen), my_link())
    if problems and not confirm(name, problems):
        sys.exit("Stopped. Nothing was changed.")
    done = install(host, domain, name, flags)
    print(f"\nCampuses on the droplet: {', '.join(done['campuses']) or 'none'}")
    if remove:
        print(f"Removed {name}. Delete relay.json on that Mac and restart its server.")
        return
    if "--other-mac" in flags:
        print(f"Wrote {done['file']}. Copy it to the {name} Mac, rename it relay.json and restart server.py.")
    else:
        print(f"Wrote {done['file']}. Restart SundayBridge or server.py on this Mac.")
    print(f"Public link : {done['link']}")
    print(f"Uptime check: {done['health']}")


def install(host, domain, name, flags, run=subprocess.run, folder=None):
    """Copies the code to the droplet, adds or removes the campus, and writes this campus's file."""
    remove = "--remove" in flags
    run(["ssh", host, "mkdir -p /opt/captions"], check=True)
    run(["scp", "-q", *[str(HERE / f) for f in FILES], f"{host}:/opt/captions/"], check=True)
    script = SETUP.format(action="remove" if remove else "add", name=name, domain=domain)
    done = run(["ssh", host, "bash -s"], check=True, text=True, input=script, stdout=subprocess.PIPE)
    answer = json.loads(done.stdout.strip().splitlines()[-1])
    out = {"campuses": answer["campuses"], "name": name, "file": "", "link": f"https://{domain}/{name}/",
           "health": f"https://{domain}/{name}/mac-health"}
    if remove:
        return out
    cfg = Path(folder or paths.data_dir()) / (f"relay-{name}.json" if "--other-mac" in flags else "relay.json")
    cfg.touch(mode=0o600)
    cfg.write_text(json.dumps({"url": f"https://{domain}/{name}", "token": answer["token"]}, indent=2))
    out["file"] = cfg.name
    return out


# Before the website first goes on: the server as it is now, and undo.sh, which puts it back. A server that already
# has the website keeps the copy it has. Certificates, campuses, their keys and their logs are not touched by either.
KEEP = r"""set -eu
[ -e /opt/captions/monitor.py ] && exit 0
b=/opt/captions-before
rm -rf "$b"
cp -a /opt/captions "$b"
cp -a /etc/caddy/Caddyfile "$b/Caddyfile"
cp -a "/etc/systemd/system/captions-relay@.service" "$b/relay.unit"
cat > "$b/undo.sh" <<'UNDO'
set -eu
b=/opt/captions-before
systemctl disable --now captions-monitor 2>/dev/null || true
rm -f /opt/captions/*.py
cp -a "$b"/*.py /opt/captions/
cp -a "$b/Caddyfile" /etc/caddy/Caddyfile
cp -a "$b/relay.unit" "/etc/systemd/system/captions-relay@.service"
rm -f /etc/systemd/system/captions-monitor.service /etc/captions-monitor/site.env
systemctl daemon-reload
for f in /etc/captions-relay/*.env; do systemctl restart "captions-relay@$(basename "$f" .env)"; done
systemctl restart caddy
echo "The server is back to how it was before the website."
UNDO
"""


def install_site(host, address, client_id, client_secret, run=subprocess.run):
    """Copies the code and sets up the website. The secret goes in on stdin, so it is never in a command or a file here."""
    run(["ssh", host, "bash -s"], check=True, text=True, input=KEEP, stdout=subprocess.PIPE)
    run(["scp", "-q", *[str(HERE / f) for f in FILES], f"{host}:/opt/captions/"], check=True)
    done = run(["ssh", host, "chmod 644 /opt/captions/*.py && PYTHONDONTWRITEBYTECODE=1 python3 "
                f"/opt/captions/relay_host.py site {address}"], check=True, text=True, stdout=subprocess.PIPE,
               input=json.dumps({"client_id": client_id, "client_secret": client_secret}))
    return json.loads(done.stdout.strip().splitlines()[-1])


def update_site(host, run=subprocess.run):
    """Updates only the website, with this copy's files. Captions are not restarted, and nothing is asked."""
    new = "/opt/captions-website-new"
    run(["ssh", host, f"mkdir -p {new}/files"], check=True)
    run(["scp", "-q", *[str(HERE / f) for f in SITE_FILES], f"{host}:{new}/files/"], check=True)
    run(["ssh", host, f"FROM=file://{new} bash {new}/files/update_website.sh files"], check=True, text=True, stdout=subprocess.PIPE)
    return {"site_updated": True}


if __name__ == "__main__":
    main()
