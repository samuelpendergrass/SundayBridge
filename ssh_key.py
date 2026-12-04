"""
This Mac's SSH key for the relay server, so Add campus works without Terminal.

An existing key is used as it is and never replaced. A new one has no passphrase (the app cannot
type one). Only the public half is ever shown. A server this Mac has not seen is trusted only after
the person has compared its fingerprint with the one the server's own console shows.
"""
import re
import socket
import subprocess
from pathlib import Path

HOME = Path.home() / ".ssh"
NAMES = ("id_ed25519", "id_ecdsa", "id_rsa")
HOST = re.compile(r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?([A-Za-z0-9][A-Za-z0-9.-]*)")


def _run(cmd, run, **kw):
    try:
        return run(cmd, capture_output=True, text=True, timeout=30, **kw)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"{cmd[0]} didn't work: {e}") from None


def public_key(home=HOME):
    """The public line of this Mac's key, cleaned up so it is safe inside quotes, or ""."""
    for name in NAMES:
        try:
            parts = (Path(home) / f"{name}.pub").read_text(encoding="utf-8").split()
        except OSError:
            continue
        if len(parts) >= 2 and re.fullmatch(r"[a-z0-9@.-]+", parts[0]) and re.fullmatch(r"[A-Za-z0-9+/=]+", parts[1]):
            comment = re.sub(r"[^A-Za-z0-9@._-]", "", parts[2] if len(parts) > 2 else "")
            return " ".join(x for x in (parts[0], parts[1], comment) if x)
    return ""


def command(pub):
    """What to paste in the server's console: adds the key, then shows the server's fingerprint."""
    return (f"mkdir -p ~/.ssh && echo '{pub}' >> ~/.ssh/authorized_keys && "
            "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub") if pub else ""


def status(home=HOME):
    pub = public_key(home)
    return {"key": pub, "command": command(pub)}


def create(home=HOME, run=subprocess.run):
    home = Path(home)
    if public_key(home):
        return status(home)
    if any((home / name).exists() for name in NAMES):
        raise ValueError("This Mac already has a key without its public half. It was left alone.")
    home.mkdir(mode=0o700, exist_ok=True)
    comment = "sundaybridge@" + re.sub(r"[^A-Za-z0-9.-]", "", socket.gethostname())
    done = _run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", str(home / "id_ed25519")], run)
    if done.returncode != 0:
        raise ValueError((done.stderr or "ssh-keygen failed").strip()[-200:])
    return status(home)


def _address(host):
    m = HOST.fullmatch(str(host or "").strip())
    if not m:
        raise ValueError("The server address should look like root@203.0.113.5")
    return m.group(1)


def _scan(address, run):
    """(the server's key line, its fingerprint)"""
    got = _run(["ssh-keyscan", "-T", "10", "-t", "ed25519", address], run)
    lines = [x for x in (got.stdout or "").splitlines() if x and not x.startswith("#")]
    if not lines:
        raise ValueError("Couldn't reach the server. Check the address and that this Mac is online.")
    shown = _run(["ssh-keygen", "-lf", "-"], run, input=lines[0] + "\n")
    found = re.search(r"SHA256:[A-Za-z0-9+/]+", shown.stdout or "")
    if not found:
        raise ValueError("Couldn't read the server's fingerprint.")
    return lines[0], found.group(0)


def fingerprint(host, run=subprocess.run):
    return _scan(_address(host), run)[1]


def trust(host, seen, home=HOME, run=subprocess.run):
    """Remembers the server, if it still shows the fingerprint the person agreed to."""
    address, known = _address(host), Path(home) / "known_hosts"
    if known.exists() and _run(["ssh-keygen", "-F", address, "-f", str(known)], run).returncode == 0:
        raise ValueError("This Mac already knows a different key for that server. That needs looking into; "
                         "nothing was changed.")
    line, now = _scan(address, run)
    if now != seen:
        raise ValueError("The server's fingerprint changed while you were checking. Nothing was changed.")
    Path(home).mkdir(mode=0o700, exist_ok=True)
    old = known.read_text(encoding="utf-8") if known.exists() else ""
    with open(known, "a", encoding="utf-8") as f:
        f.write(("\n" if old and not old.endswith("\n") else "") + line + "\n")
