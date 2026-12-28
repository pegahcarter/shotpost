"""Sign-ins, kept in files that only you can read."""

import base64
import datetime
import hashlib
import http.server
import json
import os
import secrets
import time
import urllib.parse
import webbrowser

from .. import files
from ..errors import Problem

WARN_DAYS = 7  # say so when a sign-in has this many days left


def save(name, value):
    files.CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(files.CONFIG / f"{name}.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f)


def saved(name):
    path = files.CONFIG / f"{name}.json"
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def load(site):
    account = saved(site)
    if not account:
        raise Problem(f"not signed in to {site} yet. Run: shotpost setup {site}")
    return account


def ending(seconds):
    """When a sign-in that lasts this many more seconds ends, or None if the site didn't say."""
    return time.time() + int(seconds) if seconds else None


def day(moment):
    date = datetime.datetime.fromtimestamp(moment)
    return f"{date:%B} {date.day}"


def warn_ending(site):
    """Say when a sign-in is about to end, while there is still time to renew it."""
    ends = saved(site).get("ends")
    if ends and ends - time.time() < WARN_DAYS * 86400:
        print(f"NOTE the {site} sign-in ends on {day(ends)}. Before then, run: shotpost setup {site}")


def verifier_and_challenge(hexadecimal=False):
    """A PKCE pair. Most sites want the challenge in base64, TikTok wants it in hexadecimal."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode())
    return verifier, digest.hexdigest() if hexadecimal else base64.urlsafe_b64encode(digest.digest()).decode().rstrip(
        "="
    )


def browser_code(url, params, port=0, host="127.0.0.1", path=""):
    """(code, redirect address) from a sign-in in the browser, which ends at a small server on this computer.
    port is 0 for any free one, for sites that don't need the address in advance."""
    state, got = secrets.token_urlsafe(16), {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if query.get("state") == state:
                got.update(query)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab.")

        def log_message(self, *_):
            pass

    class Server(http.server.HTTPServer):
        allow_reuse_address = os.name != "nt"  # on Windows it would share the port with a program that has it already

    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError as e:
        raise Problem(f"port {port} on this computer is in use ({e}). Close the program that uses it and try again")
    with server:
        redirect = f"http://{host}:{server.server_port}{path}"
        address = f"{url}?{urllib.parse.urlencode({**params, 'redirect_uri': redirect, 'response_type': 'code', 'state': state})}"
        print(f"Sign in with the account that should post. If no browser opens, visit:\n{address}")
        webbrowser.open(address)
        while not got:
            server.handle_request()
    if "code" not in got:
        raise Problem(f"sign-in failed: {got.get('error_description') or got.get('error')}")
    return got["code"], redirect
