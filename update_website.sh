# Runs ON THE DROPLET. Updates only the website (monitor.py, monitor_page.py) and restarts only that; the caption
# relays and Caddy are not touched, so captions carry on. If the new one doesn't start, the old one is put back.
#   ssh root@DROPLET_IP 'curl -fsSL https://raw.githubusercontent.com/samuelpendergrass/SundayBridge/VERSION/update_website.sh | bash -s VERSION'
# VERSION is a commit, a tag or a branch. "bash -s back" puts back the website from before the last update.
set -eu
version=${1:?which version?}
app=${ROOT:-}/opt/captions
before=${ROOT:-}/opt/captions-website-before
from=${FROM:-https://raw.githubusercontent.com/samuelpendergrass/SundayBridge}
files="monitor.py monitor_page.py"
[ -e "$app/monitor.py" ] || { echo "The website isn't set up on this server. Use Set up the website first." >&2; exit 1; }

answers() {
  for _ in 1 2 3 4 5 6 7 8; do
    sleep 1
    curl -fsS -m 3 http://127.0.0.1:8090/healthz >/dev/null 2>&1 && return 0
  done
  return 1
}
put() {  # each file is replaced in one step
  for f in $files; do install -m 644 "$1/$f" "$app/$f.new" && mv "$app/$f.new" "$app/$f"; done
  systemctl restart captions-monitor
}

if [ "$version" = back ]; then
  put "$before"
  answers && echo "The website from before the last update is back. Captions were not touched."
  exit
fi
new=$(mktemp -d)
trap 'rm -rf "$new"' EXIT
cp "$app"/*.py "$new/"
for f in $files; do curl -fsSL -m 60 -o "$new/$f" "$from/$version/$f"; done
(cd "$new" && PYTHONDONTWRITEBYTECODE=1 python3 -c "import monitor, monitor_page") ||
  { echo "This version of the website needs newer code on the server. Use Set up this campus once instead. Nothing was changed." >&2; exit 1; }
mkdir -p "$before"
for f in $files; do cp -p "$app/$f" "$before/$f"; done
put "$new"
if answers; then
  echo "The website is updated. Captions were not touched."
else
  put "$before"
  echo "The new website didn't start, so the old one was put back. Captions were not touched." >&2
  exit 1
fi
