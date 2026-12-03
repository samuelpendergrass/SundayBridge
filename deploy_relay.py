#!/usr/bin/env python3
"""
Set up (or update) the public relay on an Ubuntu droplet. Run on the Mac, in this folder:

  python deploy_relay.py root@DROPLET_IP captions.yourchurch.org

First point the domain name at the droplet's IP address (an A record), and be able to
`ssh root@DROPLET_IP`. Use a droplet that does nothing else: this replaces its Caddy settings.
It writes relay.json here, which tells server.py where to send captions.
"""
import json
import re
import secrets
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = ["relay.py", "server.py", "live.py", "translate.py", "schedule.py", "push.py", "bench.py"]

SETUP = r"""set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q python3-numpy caddy
umask 077
printf 'CAPTIONS_TOKEN=%s\n' '__TOKEN__' > /etc/captions-relay.env
umask 022
chmod 755 /opt/captions
chmod 644 /opt/captions/*.py
cat > /etc/systemd/system/captions-relay.service <<'UNIT'
[Unit]
Description=Caption relay
After=network.target

[Service]
EnvironmentFile=/etc/captions-relay.env
ExecStart=/usr/bin/python3 /opt/captions/relay.py
WorkingDirectory=/opt/captions
DynamicUser=yes
Environment=PYTHONDONTWRITEBYTECODE=1
Restart=always
RestartSec=2
LimitNOFILE=8192

[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/caddy/Caddyfile <<'CADDY'
__DOMAIN__ {
	reverse_proxy 127.0.0.1:8080 {
		flush_interval -1
	}
}
CADDY
if ufw status 2>/dev/null | grep -q 'Status: active'; then ufw allow 80/tcp; ufw allow 443/tcp; fi
systemctl daemon-reload
systemctl enable captions-relay caddy
systemctl restart captions-relay caddy
sleep 2
systemctl is-active captions-relay caddy
"""


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    host, domain = sys.argv[1], sys.argv[2].lower()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+@[A-Za-z0-9.:-]+", host):
        sys.exit("The first value should look like root@203.0.113.5")
    if not re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", domain):
        sys.exit("The second value should be a domain name, like captions.yourchurch.org")
    cfg = HERE / "relay.json"
    token = (json.loads(cfg.read_text())["token"] if cfg.exists() else secrets.token_urlsafe(32))
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", token):
        sys.exit("The token in relay.json is not usable; delete the file and run this again.")

    subprocess.run(["ssh", host, "mkdir -p /opt/captions"], check=True)
    subprocess.run(["scp", "-q", *[str(HERE / f) for f in FILES], f"{host}:/opt/captions/"], check=True)
    # the script (with the token) goes over standard input, not the command line
    subprocess.run(["ssh", host, "bash -s"], check=True, text=True,
                   input=SETUP.replace("__TOKEN__", token).replace("__DOMAIN__", domain))
    cfg.touch(mode=0o600)
    cfg.write_text(json.dumps({"url": f"https://{domain}", "token": token}, indent=2))
    print(f"\nDone. Restart server.py, then open https://{domain} on a phone.")
    print(f"For offline alerts, add an uptime check on https://{domain}/mac-health")


if __name__ == "__main__":
    main()
