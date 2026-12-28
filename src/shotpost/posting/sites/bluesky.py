"""Bluesky, through the AT Protocol and Bluesky's video service."""

import datetime
import getpass
import json
import re
import time
import urllib.parse

from ...errors import Problem
from ...media import shape
from .. import accounts
from ..site import UNSURE, Limits, Site
from ..web import Refused, Unavailable, call, parts, send_json, tries, wait_for

VIDEO, VIDEO_ID = "https://video.bsky.app", "did:web:video.bsky.app"
TOKEN_SECONDS = 1800


def facets(text):
    """Links and hashtags in text. Bluesky shows only the marked ones as such, and counts in bytes."""
    found = []
    for m in re.finditer(r"https?://\S+[^\s.,;:!?)]|(?<!\w)#(\w*[^\W\d]\w*)", text):
        start = len(text[: m.start()].encode())
        kind = dict(tag=m[1]) if m[1] else dict(uri=m[0])
        found.append(
            dict(
                index=dict(byteStart=start, byteEnd=start + len(m[0].encode())),
                features=[{"$type": f"app.bsky.richtext.facet#{'tag' if m[1] else 'link'}", **kind}],
            )
        )
    return found


class Session:
    """A sign-in to the server that holds the account, and through it to the video service."""

    def __init__(self, account):
        answer = send_json(
            f"{account['server']}/xrpc/com.atproto.server.createSession",
            dict(identifier=account["handle"], password=account["password"]),
        )[0]
        services = answer.get("didDoc", {}).get("service", [])
        self.server = next(
            (s["serviceEndpoint"] for s in services if s["id"].endswith("#atproto_pds")), account["server"]
        )
        self.id, self.handle = answer["did"], answer["handle"]
        self.headers = {"Authorization": f"Bearer {answer['accessJwt']}"}

    def video_headers(self, method="com.atproto.repo.uploadBlob", audience=None):
        """A short-lived token that lets the video service do one thing for this account."""
        audience = audience or f"did:web:{urllib.parse.urlparse(self.server).hostname}"
        answer = call(
            f"{self.server}/xrpc/com.atproto.server.getServiceAuth",
            dict(aud=audience, lxm=method, exp=int(time.time()) + TOKEN_SECONDS),
            headers=self.headers,
        )[0]
        return {"Authorization": f"Bearer {answer['token']}"}


class Bluesky(Site):
    name = "bluesky"
    about = "public, right away"
    hashtags = 2
    limits = Limits(characters=300, seconds=600, bytes=300_000_000)

    def setup(self):
        handle = input("Bluesky handle, such as name.bsky.social: ").strip().lstrip("@")
        password = getpass.getpass(
            "App password, from Settings > Privacy and security > App passwords (hidden): "
        ).strip()
        server = input("Server (Enter for bsky.social): ").strip().rstrip("/") or "https://bsky.social"
        account = dict(handle=handle, password=password, server=server if "://" in server else f"https://{server}")
        Session(account)
        accounts.save(self.name, account)

    def check(self):
        session, method = Session(self.account), "app.bsky.video.getUploadLimits"
        headers = session.video_headers(method, VIDEO_ID)
        try:
            allowed = call(f"{VIDEO}/xrpc/{method}", headers=headers)[0]
        except Refused as e:  # a limit that was reached comes with the same status as a wrong token
            if '"canUpload"' not in e.body:
                raise
            allowed = json.loads(e.body)
        if not allowed.get("canUpload"):
            raise Problem(
                f"Bluesky takes no video from this account now: {allowed.get('message') or allowed.get('error')}"
            )
        return f"@{session.handle}"

    def send(self, post, note):
        session = Session(self.account)
        blob = self.upload(session, post.video)
        width, height = shape(post.video)
        now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        record = {
            "$type": "app.bsky.feed.post",
            "text": post.text,
            "createdAt": now,
            "facets": facets(post.text),
            "embed": {"$type": "app.bsky.embed.video", "video": blob, "aspectRatio": dict(width=width, height=height)},
        }
        note(UNSURE)
        made = send_json(
            f"{session.server}/xrpc/com.atproto.repo.createRecord",
            dict(repo=session.id, collection="app.bsky.feed.post", record=record),
            session.headers,
        )[0]
        note(f"https://bsky.app/profile/{session.handle}/post/{made['uri'].rsplit('/', 1)[1]}")

    def upload(self, session, video):
        """Send the video in parts and return the reference that a post needs."""
        service = f"{VIDEO}/xrpc/app.bsky.video"
        start = send_json(
            f"{service}.startUpload",
            dict(sizeBytes=video.stat().st_size, mimeType="video/mp4", name=video.name),
            session.video_headers(),
        )[0]
        job = start["jobId"]
        for number, _, data in parts(video, start["partSizeBytes"]):
            address = f"{service}.uploadPart?{urllib.parse.urlencode(dict(jobId=job, partNumber=number))}"
            tries(
                lambda: call(
                    address, data=data, headers={**session.video_headers(), "Content-Type": "application/octet-stream"}
                )
            )

        def finish():
            """Safe to repeat: it asks first, in case an earlier try got through and only its answer was lost."""
            state = call(f"{service}.getUploadStatus", dict(jobId=job), headers=session.video_headers())[0]
            if state["state"] == "completed":
                return state
            if state["state"] == "finishing":
                raise Unavailable("Bluesky is still putting the video together")
            return send_json(f"{service}.finishUpload", dict(jobId=job), session.video_headers())[0]

        made = tries(finish)["completedJobId"]

        def ready():
            state = call(f"{service}.getJobStatus", dict(jobId=made))[0]["jobStatus"]
            if state["state"] == "JOB_STATE_FAILED":
                raise Problem(f"Bluesky rejected the video: {state.get('message') or state.get('error')}")
            return state.get("blob")

        return wait_for(ready, every=2)
