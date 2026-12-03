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

First point the domain at the droplet's IP address (an A record), and be able to
`ssh root@DROPLET_IP`. Use a droplet that does nothing else: this replaces its Caddy settings.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import relay_host

HERE = Path(__file__).resolve().parent
FILES = ["relay.py", "relay_host.py", "server.py", "live.py", "translate.py", "schedule.py",
         "push.py", "pco.py", "planning.py", "bench.py"]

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
    if not re.fullmatch(r"[A-Za-z0-9_.-]+@[A-Za-z0-9.:-]+", host):
        sys.exit("The first value should look like root@203.0.113.5")
    if not relay_host.DOMAIN.fullmatch(domain):
        sys.exit("The second value should be a domain name, like captions.yourchurch.org")
    if not relay_host.NAME.fullmatch(name):
        sys.exit("The campus name uses lower-case letters, numbers and hyphens, like north-side")
    return host, domain, name, flags


def main():
    host, domain, name, flags = parse(sys.argv[1:])
    remove = "--remove" in flags
    subprocess.run(["ssh", host, "mkdir -p /opt/captions"], check=True)
    subprocess.run(["scp", "-q", *[str(HERE / f) for f in FILES], f"{host}:/opt/captions/"], check=True)
    script = SETUP.format(action="remove" if remove else "add", name=name, domain=domain)
    done = subprocess.run(["ssh", host, "bash -s"], check=True, text=True, input=script,
                          stdout=subprocess.PIPE)
    answer = json.loads(done.stdout.strip().splitlines()[-1])

    print(f"\nCampuses on the droplet: {', '.join(answer['campuses']) or 'none'}")
    if remove:
        print(f"Removed {name}. Delete relay.json on that Mac and restart its server.")
        return
    cfg = HERE / (f"relay-{name}.json" if "--other-mac" in flags else "relay.json")
    cfg.touch(mode=0o600)
    cfg.write_text(json.dumps({"url": f"https://{domain}/{name}", "token": answer["token"]}, indent=2))
    if "--other-mac" in flags:
        print(f"Wrote {cfg.name}. Copy it to the {name} Mac, rename it relay.json and restart server.py.")
    else:
        print("Wrote relay.json. Restart server.py on this Mac.")
    print(f"Public link : https://{domain}/{name}/")
    print(f"Uptime check: https://{domain}/{name}/mac-health")


if __name__ == "__main__":
    main()
