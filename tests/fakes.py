"""Stand-ins for the sites, on this computer. Each answers as the site's documentation says it does."""

import http.server
import json
import os
import re
import urllib.parse


def only_mine(path):
    """Whether nobody else can read path. Windows has no such mode; it keeps others out of the whole home folder."""
    return os.name == "nt" or path.stat().st_mode & 0o077 == 0


class Fake:
    """lose names a step whose answer is lost, although the site did it. drops lists the bytes after which an upload
    loses its connection. published has the text of every post that went public."""

    texts = True  # whether the text is sent along

    def __init__(self):
        self.url, self.lose, self.expired, self.drops = "", None, False, []
        self.published, self.got, self.starts = [], bytearray(), []

    def take(self, request, start, size):
        """Read an upload that begins at byte start. False if the connection drops."""
        self.starts.append(start)
        assert start == len(self.got), "the parts of an upload have to follow each other"
        drop = self.drops.pop(0) if self.drops else 0
        self.got += request.rfile.read(drop or size)
        return not drop

    def publish(self, text, answer):
        self.published.append(text)
        return None if self.lose == "publish" else answer

    def answer(self, request, path, query, size):
        """(status, answer, headers), or None to drop the connection."""
        if self.expired:
            request.rfile.read(size)
            return self.refusal
        return self.reply(request, path, query, size)


class YouTube(Fake):
    account = dict(client_id="c", client_secret="s", refresh_token="r")
    refusal = 400, {"error": "invalid_grant"}, {}
    link = "https://youtube.com/shorts/1 (public)"
    gone = False

    def patch(self, module):
        return {(module, "TOKEN"): "token", (module, "UPLOAD"): "start"}

    def reply(self, request, path, query, size):
        if path == "/token":
            request.rfile.read(size)
            return 200, {"access_token": "t"}, {}
        if path == "/start":
            self.got, self.meta = bytearray(), json.loads(request.rfile.read(size))
            self.whole = int(request.headers["X-Upload-Content-Length"])
            return 200, {}, {"Location": f"{self.url}/video"}
        if self.gone:
            return 404, {}, {}
        asked = request.headers["Content-Range"] or ""
        if not asked.startswith("bytes */"):
            sent = re.match(r"bytes (\d+)-(\d+)/(\d+)$", asked)
            assert not sent or (int(sent[2]), int(sent[3])) == (self.whole - 1, self.whole)
            if not self.take(request, int(sent[1]) if sent else 0, size):
                return None
            return self.publish(self.meta["snippet"]["description"], (201, {"id": "1"}, {}))
        if len(self.got) == self.whole:
            return 201, {"id": "1"}, {}
        return 308, {}, {"Range": f"bytes=0-{len(self.got) - 1}"} if self.got else {}


class Meta(Fake):
    account = dict(token="t", id="u")
    refusal = 400, {"error": {"code": 190}}, {}
    counted = "bytes_transferred"

    def patch(self, module):
        return {(module.meta, "GRAPH"): "../meta/graph", (module.meta, "RUPLOAD"): "../meta/rupload"}

    def rupload(self, request, size):
        self.whole = int(request.headers["file_size"])
        assert size == self.whole - int(request.headers["offset"])
        return (200, {"success": True}, {}) if self.take(request, int(request.headers["offset"]), size) else None

    def phase(self):
        done = len(self.got) == self.whole
        return {"status": "complete" if done else "in_progress", self.counted: len(self.got)}


class Instagram(Meta):
    link = "https://reel"

    def reply(self, request, path, query, size):
        if path.startswith("/rupload/ig-api-upload/v25.0/box"):
            return self.rupload(request, size)
        sent = dict(urllib.parse.parse_qsl(request.rfile.read(size).decode()))
        if path == "/graph/u/media":
            self.text = sent["caption"]
            return 200, {"id": "box"}, {}
        if path == "/graph/u/media_publish":
            return self.publish(self.text, (200, {"id": "media"}, {}))
        if path == "/graph/media":
            return None if self.lose == "link" else (200, {"permalink": self.link}, {})
        if path == "/graph/box":
            return 200, {"status_code": "FINISHED", "video_status": {"uploading_phase": self.phase()}}, {}
        return 200, {"username": "x"}, {}


class Facebook(Meta):
    account = dict(token="t", id="page")
    counted = "bytes_transfered"  # as Facebook spells it
    link = "https://www.facebook.com/reel/7"
    failed = False

    def reply(self, request, path, query, size):
        if path == "/rupload/video-upload/v25.0/7":
            return self.rupload(request, size)
        sent = dict(urllib.parse.parse_qsl(request.rfile.read(size).decode()))
        if path == "/graph/page/video_reels" and sent["upload_phase"] == "start":
            return 200, {"video_id": "7"}, {}
        if path == "/graph/page/video_reels":
            assert (sent["video_id"], sent["video_state"]) == ("7", "PUBLISHED")
            return self.publish(sent["description"], (200, {"success": True}, {}))
        if path == "/graph/7":
            state = {"processing_phase": {"status": "error" if self.failed else "complete"}}
            return (
                200,
                {"status": dict(state, uploading_phase=self.phase(), publishing_phase={"status": "complete"})},
                {},
            )
        return 200, {"name": "A Page"}, {}


class TikTok(Fake):
    account = dict(client_key="c", client_secret="s", refresh_token="r0")
    refusal = 200, {"error": "invalid_grant", "error_description": "it ended"}, {}
    link = "draft, finish it from your TikTok inbox"
    texts = False
    renewed = 0

    def patch(self, module):
        return {(module, "API"): "v2"}

    def reply(self, request, path, query, size):
        if path == "/upload":
            first, last, whole = map(
                int, re.match(r"bytes (\d+)-(\d+)/(\d+)$", request.headers["Content-Range"]).groups()
            )
            if first < len(self.got):
                request.rfile.read(size)
                return 416, {}, {"Content-Range": f"bytes 0-{len(self.got) - 1}/{whole}"}
            assert self.take(request, first, size) and size == last - first + 1
            if self.lose == "part" and len(self.starts) == 1:
                return None
            return 201 if last == whole - 1 else 206, {}, {}
        sent = request.rfile.read(size).decode()
        if path == "/v2/oauth/token/":
            assert dict(urllib.parse.parse_qsl(sent))["refresh_token"] == f"r{self.renewed}", (
                "an old token was used again"
            )
            self.renewed += 1
            return 200, {"access_token": "t", "refresh_token": f"r{self.renewed}", "refresh_expires_in": 31536000}, {}
        if path == "/v2/post/publish/inbox/video/init/":
            self.source = json.loads(sent)["source_info"]
            return 200, {"data": {"publish_id": "p", "upload_url": f"{self.url}/upload"}}, {}
        assert json.loads(sent) == {"publish_id": "p"}
        if len(self.got) == self.source["video_size"]:
            self.published.append("")
        return 200, {"data": {"status": "SEND_TO_USER_INBOX"}}, {}


class LinkedIn(Fake):
    account = dict(token="t")
    refusal = 401, {"code": "EXPIRED_ACCESS_TOKEN"}, {}
    link = "https://www.linkedin.com/feed/update/urn:li:share:1"
    PART = 400_000

    def patch(self, module):
        return {(module, "API"): "api"}

    def reply(self, request, path, query, size):
        if path == "/part":
            return (
                (200, {}, {"etag": f"e{query['n']}"}) if self.take(request, int(query["n"]) * self.PART, size) else None
            )
        sent = json.loads(request.rfile.read(size) or "{}")
        if path == "/api/v2/userinfo":
            return 200, {"sub": "me", "name": "A Person"}, {}
        assert request.headers["LinkedIn-Version"] and request.headers["X-Restli-Protocol-Version"] == "2.0.0"
        if query.get("action") == "initializeUpload":
            ask = sent["initializeUploadRequest"]
            assert ask["owner"] == "urn:li:person:me"
            self.parts = range(0, ask["fileSizeBytes"], self.PART)
            places = [
                dict(
                    uploadUrl=f"{self.url}/part?n={n}",
                    firstByte=at,
                    lastByte=min(at + self.PART, ask["fileSizeBytes"]) - 1,
                )
                for n, at in enumerate(self.parts)
            ]
            return 200, {"value": {"video": "urn:li:video:1", "uploadToken": "", "uploadInstructions": places}}, {}
        if query.get("action") == "finalizeUpload":
            assert sent["finalizeUploadRequest"]["uploadedPartIds"] == [f"e{n}" for n in range(len(self.parts))]
            return 200, {}, {}
        if path == "/api/rest/videos/urn%3Ali%3Avideo%3A1":
            return 200, {"status": "AVAILABLE"}, {}
        assert path == "/api/rest/posts" and sent["content"]["media"]["id"] == "urn:li:video:1"
        return self.publish(sent["commentary"], (201, {}, {"x-restli-id": "urn:li:share:1"}))


class Bluesky(Fake):
    refusal = 400, {"error": "ExpiredToken"}, {}
    link = "https://bsky.app/profile/me.example/post/3k"
    PART = 300_000
    finished = False

    @property
    def account(self):
        return dict(handle="me.example", password="p", server=self.url)

    def patch(self, module):
        return {(module, "VIDEO"): ""}

    def reply(self, request, path, query, size):
        method = path.removeprefix("/xrpc/")
        if method == "app.bsky.video.uploadPart":
            return (200, {}, {}) if self.take(request, (int(query["partNumber"]) - 1) * self.PART, size) else None
        sent = json.loads(request.rfile.read(size) or "{}")
        if method == "com.atproto.server.createSession":
            home = {"service": [{"id": "#atproto_pds", "serviceEndpoint": self.url}]}
            return 200, {"did": "did:plc:me", "handle": "me.example", "accessJwt": "a", "didDoc": home}, {}
        if method == "com.atproto.server.getServiceAuth":
            assert query["aud"].startswith("did:web:")
            return 200, {"token": query["lxm"]}, {}
        if method == "app.bsky.video.getUploadLimits":
            assert request.headers["Authorization"] == f"Bearer {method}"
            if self.lose == "limit":
                return 401, {"canUpload": False, "message": "too many videos today"}, {}
            return 200, {"canUpload": True}, {}
        if method == "app.bsky.video.startUpload":
            self.whole = sent["sizeBytes"]
            return 200, {"jobId": "j", "partSizeBytes": self.PART, "partCount": -(-self.whole // self.PART)}, {}
        if method == "app.bsky.video.getUploadStatus":
            return 200, {"state": "completed", "completedJobId": "done"} if self.finished else {"state": "created"}, {}
        if method == "app.bsky.video.finishUpload":
            assert not self.finished and len(self.got) == self.whole
            self.finished = True
            return None if self.lose == "finish" else (200, {"completedJobId": "done"}, {})
        if method == "app.bsky.video.getJobStatus":
            assert query["jobId"] == "done"
            return 200, {"jobStatus": {"state": "JOB_STATE_COMPLETED", "blob": {"ref": "b"}}}, {}
        assert method == "com.atproto.repo.createRecord"
        self.record = sent["record"]
        assert self.record["embed"]["video"] == {"ref": "b"}
        return self.publish(self.record["text"], (200, {"uri": "at://did:plc:me/app.bsky.feed.post/3k"}, {}))


class Mastodon(Fake):
    refusal = 401, {"error": "The access token was revoked"}, {}
    link = "https://example/@me/1"
    most = 500
    asked = 0

    @property
    def account(self):
        return dict(server=self.url, token="t")

    def patch(self, module):
        return {}

    def reply(self, request, path, query, size):
        body = request.rfile.read(size)
        if path == "/api/v2/instance":
            return 200, {"configuration": {"statuses": {"max_characters": self.most}}}, {}
        if path == "/api/v1/accounts/verify_credentials":
            return 200, {"username": "me"}, {}
        if path == "/api/v2/media":
            mark = request.headers["Content-Type"].split("boundary=")[1].encode()
            head, _, rest = body.partition(b"\r\n\r\n")
            assert head.startswith(b"--" + mark) and b'name="file"' in head
            self.got += rest.removesuffix(b"\r\n--" + mark + b"--\r\n")
            return 202, {"id": "9"}, {}
        if path == "/api/v1/media/9":
            self.asked += 1
            return 206 if self.asked == 1 else 200, {"id": "9"}, {}
        assert path == "/api/v1/statuses" and request.headers["Idempotency-Key"]
        sent = json.loads(body)
        assert sent["media_ids"] == ["9"]
        return self.publish(sent["status"], (200, {"url": self.link}, {}))


def handler(fakes):
    """The request handler of one server for all of fakes. The first part of an address names the site."""

    def pick(path):
        _, name, rest = path.split("/", 2)
        if name == "meta":  # Instagram and Facebook share their addresses, and differ in what they ask about
            name = "facebook" if re.search(r"/(page|7)(/|$)", path) else "instagram"
        return fakes[name], f"/{rest}"

    class Handler(http.server.BaseHTTPRequestHandler):
        def do(self):
            url = urllib.parse.urlparse(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            fake, path = pick(url.path)
            answer = fake.answer(self, path, query, int(self.headers["Content-Length"] or 0))
            if answer is None:
                self.close_connection = True
                return
            status, body, headers = answer
            body = json.dumps(body).encode()
            self.send_response(status)
            for name, value in {**headers, "Content-Length": len(body)}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PUT = do

        def log_message(self, *_):
            pass

    return Handler


FAKES = dict(
    youtube=YouTube,
    instagram=Instagram,
    facebook=Facebook,
    tiktok=TikTok,
    linkedin=LinkedIn,
    bluesky=Bluesky,
    mastodon=Mastodon,
)
