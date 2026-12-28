"""What Instagram and Facebook share: one sign-in and one way to upload."""

import getpass

from ..errors import Problem
from . import accounts
from .web import ask, call, finished, upload

GRAPH = "https://graph.facebook.com/v25.0"
RUPLOAD = "https://rupload.facebook.com"
VERSION = "v25.0"


def sign_in(fields):
    """(long-lived user token, when it ends, the Pages the person manages with these fields)."""
    app_id = input("Meta app ID: ").strip()
    app_secret = getpass.getpass("Meta app secret (hidden): ").strip()
    short = getpass.getpass("User token from Graph API Explorer (hidden): ").strip()
    answer, _ = call(
        f"{GRAPH}/oauth/access_token",
        dict(grant_type="fb_exchange_token", client_id=app_id, client_secret=app_secret, fb_exchange_token=short),
    )
    token = answer["access_token"]
    pages = call(f"{GRAPH}/me/accounts", dict(fields=fields, access_token=token))[0]["data"]
    return token, accounts.ending(answer.get("expires_in")), pages


def pick(choices, names, none):
    """The choice the person makes, or the only one."""
    if not choices:
        raise Problem(none)
    if len(choices) == 1:
        return choices[0]
    for i, name in enumerate(names, 1):
        print(f"{i}. {name}")
    answer = input("Which number? ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(choices):
        raise Problem("that is not one of the numbers")
    return choices[int(answer) - 1]


def get(node, token, fields):
    return call(f"{GRAPH}/{node}", dict(fields=fields, access_token=token))[0]


def send_file(video, address, token, uploading):
    """Upload video to address. uploading() is the site's uploading_phase, which says how far it is."""

    def push(rest, start, size):
        code, answer, _ = ask(
            address,
            rest,
            {
                "Authorization": f"OAuth {token}",
                "offset": str(start),
                "file_size": str(size),
                "Content-Type": "application/octet-stream",
                "Content-Length": str(size - start),
            },
            "POST",
            timeout=120,
        )
        return finished(address, code, answer)

    def progress():
        phase = uploading()
        # Facebook spells this field with one r
        has = int(phase.get("bytes_transferred") or phase.get("bytes_transfered") or 0)
        return phase if phase.get("status") == "complete" else has if has < video.stat().st_size else None

    upload(video, push, progress)
