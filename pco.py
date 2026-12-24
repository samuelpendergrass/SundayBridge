"""
Planning Center: sign-in and read-only access to Services. Standard library only.

Sign-in is OAuth with PKCE, so there is no client secret: the church registers the app once and
only its Client ID is needed. Tokens are kept in this Mac's Keychain, never in settings or git.

READ ONLY: the only requests are GETs to api.planningcenteronline.com, plus the sign-in POSTs.
(The Keychain, certificate and folder handling follow Bridgework's planning_center.py.)
"""
import base64
import hashlib
import json
import secrets
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "api.planningcenteronline.com"
API = f"https://{HOST}/services/v2"
AUTHORIZE = f"https://{HOST}/oauth/authorize"
TOKEN = f"https://{HOST}/oauth/token"
KEYCHAIN = "Church Captions Planning Center sign-in"
USER_AGENT = "ChurchCaptions (https://github.com/samuelpendergrass/SundayBridge)"


class NotSignedIn(Exception):
    pass


class NotFound(ConnectionError):
    """Planning Center has no such record: it was deleted, or this sign-in can't see it."""


class Keychain:
    """The signed-in tokens, in the macOS Keychain."""

    def _security(self, *args):
        return subprocess.run(["security", *args], capture_output=True, text=True)

    def load(self):
        try:
            r = self._security("find-generic-password", "-s", KEYCHAIN, "-w")
            d = json.loads(r.stdout.strip()) if r.returncode == 0 else None
        except (FileNotFoundError, ValueError):  # not a Mac, or unreadable
            return None
        return d if isinstance(d, dict) and d.get("refresh_token") else None

    def save(self, tok):
        try:
            r = self._security("add-generic-password", "-U", "-s", KEYCHAIN, "-a", "oauth",
                               "-w", json.dumps(tok))
        except FileNotFoundError:
            raise RuntimeError("signing in needs the macOS Keychain") from None
        if r.returncode != 0:
            raise RuntimeError(f"couldn't save to the Keychain: {r.stderr.strip()}")

    def clear(self):
        try:
            self._security("delete-generic-password", "-s", KEYCHAIN)
        except FileNotFoundError:
            pass


def ssl_context():
    """python.org's Python on a Mac may have no trusted certificates; use the Mac's own then."""
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) == 0 and sys.platform == "darwin":
        roots = subprocess.run(["security", "find-certificate", "-a", "-p",
                                "/System/Library/Keychains/SystemRootCertificates.keychain"],
                               capture_output=True, text=True).stdout
        if roots:
            ctx.load_verify_locations(cadata=roots)
    return ctx


def _open(req):
    return urllib.request.urlopen(req, context=ssl_context(), timeout=30)


def pkce_pair():
    """(verifier, challenge)"""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def authorize_url(client_id, redirect_uri, state, challenge):
    return AUTHORIZE + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code",
        "scope": "services", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})


class Session:
    """The sign-in on this Mac, and GET requests made with it."""

    def __init__(self, store=None, opener=_open, sleep=time.sleep):
        self.store = store or Keychain()
        self.opener, self.sleep = opener, sleep
        self.lock = threading.RLock()  # a refresh token can be used only once
        self._tok, self._loaded = None, False

    def token(self):
        with self.lock:
            if not self._loaded:
                self._tok, self._loaded = self.store.load(), True
            return self._tok

    def sign_out(self):
        with self.lock:
            self.store.clear()
            self._tok, self._loaded = None, True

    def _token_post(self, fields):
        req = urllib.request.Request(
            TOKEN, method="POST", data=urllib.parse.urlencode(fields).encode(),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                     "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with self.opener(req) as resp:
                got = json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            try:
                why = json.loads(e.read().decode()).get("error", "")
            except Exception:  # noqa: BLE001
                why = ""
            if e.code >= 500 or e.code == 429:
                raise ConnectionError(f"Planning Center is busy ({e.code})") from e
            raise NotSignedIn(f"Planning Center didn't accept the sign-in ({e.code} {why}). "
                              "Sign in again.") from e
        except urllib.error.URLError as e:
            raise ConnectionError(f"couldn't reach Planning Center: {e.reason}") from e
        if not got.get("access_token") or not got.get("refresh_token"):
            raise NotSignedIn("Planning Center didn't send a complete sign-in. Sign in again.")
        return {"access_token": got["access_token"], "refresh_token": got["refresh_token"],
                "expires_at": time.time() + float(got.get("expires_in") or 7200)}

    def _keep(self, tok):
        self.store.save(tok)
        self._tok, self._loaded = tok, True

    def sign_in(self, client_id, code, redirect_uri, verifier):
        with self.lock:
            self._keep(self._token_post({"grant_type": "authorization_code", "code": code,
                                         "client_id": client_id, "redirect_uri": redirect_uri,
                                         "code_verifier": verifier}))

    def _bearer(self, client_id, renew=False):
        with self.lock:
            tok = self.token()
            if not tok:
                raise NotSignedIn("Not signed in to Planning Center.")
            if renew or float(tok.get("expires_at") or 0) < time.time() + 60:
                self._keep(self._token_post({"grant_type": "refresh_token", "client_id": client_id,
                                             "refresh_token": tok["refresh_token"]}))
            return "Bearer " + self._tok["access_token"]

    def get(self, client_id, path_or_url, **params):
        url = path_or_url if path_or_url.startswith("https://") else API + path_or_url
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        if urllib.parse.urlsplit(url).hostname != HOST:
            raise ValueError("refused: not Planning Center")
        renewed, waits = False, 0
        while True:
            req = urllib.request.Request(url, method="GET", headers={
                "Authorization": self._bearer(client_id), "User-Agent": USER_AGENT,
                "Accept": "application/json"})
            try:
                with self.opener(req) as resp:
                    return json.loads(resp.read().decode())
            except urllib.error.HTTPError as e:
                if e.code == 401 and not renewed:
                    renewed = True
                    self._bearer(client_id, renew=True)
                elif e.code == 429 and waits < 3:  # too many requests at once
                    waits += 1
                    self.sleep(float(e.headers.get("Retry-After") or 20))
                elif e.code == 401:
                    raise NotSignedIn("Planning Center didn't accept your sign-in. Sign in again.") from e
                elif e.code in (404, 410):
                    raise NotFound(f"Planning Center answered {e.code}") from e
                else:
                    raise ConnectionError(f"Planning Center answered {e.code}") from e
            except urllib.error.URLError as e:
                raise ConnectionError(f"couldn't reach Planning Center: {e.reason}") from e

    def all(self, client_id, path, **params):
        """Every record across pages."""
        page = self.get(client_id, path, per_page=100, **params)
        while True:
            yield from page.get("data", [])
            nxt = (page.get("links") or {}).get("next")
            if not nxt:
                return
            page = self.get(client_id, nxt)


def me(session, client_id):
    """Who is signed in, to show on the Settings screen: {"name", "photo", "organization"}."""
    a = (session.get(client_id, "/me").get("data") or {}).get("attributes") or {}
    name = a.get("full_name") or " ".join(x for x in (a.get("first_name"), a.get("last_name")) if x)
    photo = str(a.get("photo_thumbnail_url") or a.get("photo_thumbnail") or "")
    try:
        organization = (session.get(client_id, API).get("data") or {}).get("attributes", {}).get("name")
    except ConnectionError:
        organization = ""
    return {"name": str(name or "")[:80], "photo": photo if photo.startswith("https://") else "",
            "organization": str(organization or "")[:80]}


def _parent(record):
    data = ((record.get("relationships") or {}).get("parent") or {}).get("data")
    return data["id"] if data and data.get("type") == "Folder" else ""


def service_types(session, client_id):
    return [{"id": r["id"], "name": r["attributes"].get("name") or "", "parent": _parent(r)}
            for r in session.all(client_id, "/service_types")]


def folders(session, client_id):
    """Every folder, subfolders included (/folders may list only the top level)."""
    found = {r["id"]: {"id": r["id"], "name": r["attributes"].get("name") or "", "parent": _parent(r)}
             for r in session.all(client_id, "/folders")}
    todo, asked = list(found), set()
    while todo:
        fid = todo.pop(0)
        if fid in asked:
            continue
        asked.add(fid)
        try:
            subs = list(session.all(client_id, f"/folders/{fid}/folders"))
        except ConnectionError:
            continue  # leave this folder's subfolders out rather than fail the list
        for r in subs:
            if r["id"] not in found:
                found[r["id"]] = {"id": r["id"], "name": r["attributes"].get("name") or "",
                                  "parent": _parent(r) or fid}
                todo.append(r["id"])
    return list(found.values())
