"""YouTube, through its Data API."""

import hashlib
import json
import pathlib

from ...errors import Problem
from .. import accounts
from ..site import UNSURE, Limits, Site
from ..web import Refused, ask, call, finished, form, upload

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
CATEGORY = "26"  # Howto & Style
SESSIONS = (
    "uploads"  # unfinished uploads. Anyone who has the address of one can use it, so they are kept with the sign-ins
)


def plain(text):
    """text without the characters YouTube refuses in a title or description."""
    return text.replace("<", "").replace(">", "")


def token():
    """A fresh access token, which lasts an hour."""
    account = accounts.load("youtube")
    fields = {name: account[name] for name in ("client_id", "client_secret", "refresh_token")}
    return call(TOKEN, data=form(dict(fields, grant_type="refresh_token")))[0]["access_token"]


def progress(session):
    """As progress in upload()."""
    status, body, headers = ask(
        session["url"],
        b"",
        {"Authorization": f"Bearer {token()}", "Content-Length": "0", "Content-Range": f"bytes */{session['size']}"},
        "PUT",
    )
    if status != 308:
        return finished(session["url"], status, body)
    has = int(headers["Range"].rsplit("-", 1)[1]) + 1 if headers.get("Range") else 0
    return has if has < session["size"] else None  # it has everything and is still putting the video together


def earlier(session):
    """How the upload of an earlier run ended: YouTube's answer, the number of bytes it has, or None if it was dropped."""
    try:
        has = progress(session)
    except Refused as e:
        if e.status in (401, 403, 429) or "invalid_grant" in e.body:
            raise
        return None
    if has is None:
        raise Problem(
            "YouTube has the whole video and is still working on it. Run the same command again in a few minutes"
        )
    return has


def address(done, session):
    return f"https://youtube.com/shorts/{done['id']} ({session['shown']})"


def keep(project, session=None):
    """Remember the unfinished upload of a project, or forget it."""
    key, kept = str(project.resolve()), accounts.saved(SESSIONS)
    kept.pop(key, None)
    accounts.save(SESSIONS, {**kept, key: session} if session else kept)


def unfinished(project):
    return accounts.saved(SESSIONS).get(str(project.resolve()))


class YouTube(Site):
    name = "youtube"
    about = "with the privacy you choose"
    prepared = False
    schedules = True
    limits = Limits(text_bytes=5000)

    def setup(self):
        path = pathlib.Path(
            input('Path of the "Desktop app" OAuth client file from Google Cloud: ').strip()
        ).expanduser()
        client = json.loads(path.read_text("utf-8")).get("installed") if path.is_file() else None
        if not client:
            raise Problem(f'{path} is not a "Desktop app" OAuth client file')
        client = {name: client[name] for name in ("client_id", "client_secret")}
        verifier, challenge = accounts.verifier_and_challenge()
        code, redirect = accounts.browser_code(
            AUTH,
            dict(
                client_id=client["client_id"],
                scope=SCOPE,
                code_challenge=challenge,
                code_challenge_method="S256",
                access_type="offline",
                prompt="consent",
            ),
        )
        answer, _ = call(
            TOKEN,
            data=form(
                dict(client, code=code, code_verifier=verifier, redirect_uri=redirect, grant_type="authorization_code")
            ),
        )
        ends = accounts.ending(answer.get("refresh_token_expires_in"))
        accounts.save(self.name, dict(client, refresh_token=answer["refresh_token"], ends=ends))
        if ends:
            print(
                f"Google ends this sign-in on {accounts.day(ends)}, most likely because the app is in Testing. For one that "
                "lasts, choose Publish app under Audience in Google Auth Platform, then run this again."
            )

    def check(self):
        token()
        return "the channel you signed in with"

    def settle(self, project):
        session = unfinished(project)
        has = earlier(session) if session else None
        if isinstance(has, dict):
            keep(project)
            return address(has, session)
        if has is None:
            return None
        print(f"youtube: an earlier upload stopped at {has / session['size']:.0%}, so nothing was posted there yet")
        return ""

    def open_session(self, post, meta, same):
        size = post.video.stat().st_size
        _, headers = call(
            UPLOAD,
            dict(uploadType="resumable", part="snippet,status"),
            meta,
            {
                "Authorization": f"Bearer {token()}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Length": str(size),
                "X-Upload-Content-Type": "video/*",
            },
            "POST",
        )
        session = dict(
            url=headers["Location"], size=size, same=same, shown=f"scheduled {post.at}" if post.at else post.privacy
        )
        keep(post.project, session)
        return session

    def send(self, post, note):
        """A later run can go on with an upload that stopped, if the video, text and settings are the same."""
        status = dict(privacyStatus="private" if post.at else post.privacy, selfDeclaredMadeForKids=False)
        if post.at:
            status["publishAt"] = post.at
        title = plain(post.title)
        if len(title) > 100:
            title = title[:97].rsplit(" ", 1)[0] + "..."
        meta = json.dumps(
            dict(snippet=dict(title=title, description=plain(post.text), categoryId=CATEGORY), status=status)
        ).encode()
        with post.video.open("rb") as f:
            same = hashlib.sha256(meta + hashlib.file_digest(f, "sha256").digest()).hexdigest()
        session = unfinished(post.project)
        has = earlier(session) if session and session["same"] == same else None
        if has is None:
            session, has = self.open_session(post, meta, same), 0

        def push(rest, start, size):
            headers = {
                "Authorization": f"Bearer {token()}",
                "Content-Type": "video/*",
                "Content-Length": str(size - start),
            }
            if start:
                headers["Content-Range"] = f"bytes {start}-{size - 1}/{size}"
            code, answer, _ = ask(session["url"], rest, headers, "PUT", timeout=120)
            return finished(session["url"], code, answer)

        note(UNSURE)
        done = has if isinstance(has, dict) else upload(post.video, push, lambda: progress(session), has)
        note(address(done, session))
        keep(post.project)
