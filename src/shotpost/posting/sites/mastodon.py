"""Mastodon, on any server."""

import getpass
import hashlib
import io
import uuid

from .. import accounts
from ..site import UNSURE, Limits, Site
from ..web import ask, call, finished, send_json, tries, wait_for


class Multipart:
    """A form with one file in it, read piece by piece so that a big video isn't loaded into memory."""

    def __init__(self, file, name):
        mark = uuid.uuid4().hex
        head = (
            f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: video/mp4\r\n\r\n"
        ).encode()
        tail = f"\r\n--{mark}--\r\n".encode()
        size = file.seek(0, io.SEEK_END)
        file.seek(0)
        self.pieces = [io.BytesIO(head), file, io.BytesIO(tail)]
        self.headers = {
            "Content-Type": f"multipart/form-data; boundary={mark}",
            "Content-Length": str(len(head) + size + len(tail)),
        }

    def read(self, size=-1):
        while self.pieces:
            if data := self.pieces[0].read(size):
                return data
            self.pieces.pop(0)
        return b""


class Mastodon(Site):
    name = "mastodon"
    about = "public, right away"
    limits = Limits(characters=500)

    def setup(self):
        server = input("Server, such as mastodon.social: ").strip().removeprefix("https://").strip("/")
        print(
            f"Make an application at https://{server}/settings/applications with profile, write:media and write:statuses"
        )
        accounts.save(
            self.name, dict(server=f"https://{server}", token=getpass.getpass("Its access token (hidden): ").strip())
        )
        print(f"Posts go to {self.check()}.")

    def headers(self):
        return {"Authorization": f"Bearer {self.account['token']}"}

    def check(self):
        server = self.account["server"]
        rules = call(f"{server}/api/v2/instance")[0].get("configuration", {})
        self.limits = Limits(
            characters=rules.get("statuses", {}).get("max_characters", 500),
            bytes=rules.get("media_attachments", {}).get("video_size_limit"),
        )
        name = call(f"{server}/api/v1/accounts/verify_credentials", headers=self.headers())[0]["username"]
        return f"@{name}@{server.removeprefix('https://')}"

    def send(self, post, note):
        server, headers = self.account["server"], self.headers()

        def push():
            with post.video.open("rb") as f:
                body = Multipart(f, "video.mp4")
                return call(f"{server}/api/v2/media", data=body, headers={**headers, **body.headers})[0]["id"]

        media = tries(push)

        def ready():
            address = f"{server}/api/v1/media/{media}"
            status, body, _ = ask(address, headers=headers)
            return None if status == 206 else finished(address, status, body)

        wait_for(ready, every=5)
        key = hashlib.sha256(f"{media} {post.text}".encode()).hexdigest()  # makes a repeat of the same request safe
        note(UNSURE)
        made = tries(
            lambda: send_json(
                f"{server}/api/v1/statuses",
                dict(status=post.text, media_ids=[media], visibility="public"),
                {**headers, "Idempotency-Key": key},
            )
        )[0]
        note(made["url"])
