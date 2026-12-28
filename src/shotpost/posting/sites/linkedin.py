"""LinkedIn, on a person's own profile."""

import getpass
import re
import urllib.parse

from ...errors import Problem
from .. import accounts
from ..site import UNSURE, Limits, Site
from ..web import call, form, parts, send_json, tries, wait_for

AUTH = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
API = "https://api.linkedin.com"
VERSION = "202610"  # LinkedIn drops a version about a year after its month
PORT, CALLBACK = 8765, "/callback"  # registered with the app as http://localhost:8765/callback


def escaped(text):
    """text with the characters that LinkedIn's text format reserves marked as plain ones. Hashtags stay hashtags."""
    return re.sub(r"[|{}@\[\]()<>\\*_~]|#(?!\w)", r"\\\g<0>", text)


class LinkedIn(Site):
    name = "linkedin"
    about = "public, right away"
    limits = Limits(characters=3000, shortest=3, seconds=1800, bytes=500_000_000)

    def setup(self):
        print(
            "In your app on linkedin.com/developers, add the products Share on LinkedIn and Sign In with LinkedIn using "
            f"OpenID Connect, and the redirect address http://localhost:{PORT}{CALLBACK}"
        )
        client = dict(
            client_id=input("Client ID: ").strip(), client_secret=getpass.getpass("Client secret (hidden): ").strip()
        )
        code, redirect = accounts.browser_code(
            AUTH,
            dict(client_id=client["client_id"], scope="openid profile w_member_social"),
            PORT,
            "localhost",
            CALLBACK,
        )
        answer, _ = call(
            TOKEN, data=form(dict(client, code=code, redirect_uri=redirect, grant_type="authorization_code"))
        )
        accounts.save(self.name, dict(token=answer["access_token"], ends=accounts.ending(answer.get("expires_in"))))
        print(f"Posts go to the profile of {self.check()}. The sign-in lasts about 60 days.")

    def headers(self):
        return {
            "Authorization": f"Bearer {self.account['token']}",
            "LinkedIn-Version": VERSION,
            "X-Restli-Protocol-Version": "2.0.0",
        }

    def person(self):
        return call(f"{API}/v2/userinfo", headers=self.headers())[0]

    def check(self):
        return self.person()["name"]

    def send(self, post, note):
        headers, owner = self.headers(), f"urn:li:person:{self.person()['sub']}"
        size, videos = post.video.stat().st_size, f"{API}/rest/videos"
        start = send_json(
            f"{videos}?action=initializeUpload",
            dict(
                initializeUploadRequest=dict(
                    owner=owner, fileSizeBytes=size, uploadCaptions=False, uploadThumbnail=False
                )
            ),
            headers,
        )[0]["value"]
        places = start["uploadInstructions"]
        done = []
        for number, _, data in parts(post.video, places[0]["lastByte"] - places[0]["firstByte"] + 1):
            _, answered = tries(
                lambda: call(
                    places[number - 1]["uploadUrl"],
                    data=data,
                    method="PUT",
                    headers={"Content-Type": "application/octet-stream"},
                )
            )
            done.append(answered["etag"])
        video = start["video"]
        send_json(
            f"{videos}?action=finalizeUpload",
            dict(
                finalizeUploadRequest=dict(video=video, uploadToken=start.get("uploadToken", ""), uploadedPartIds=done)
            ),
            headers,
        )

        def ready():
            state = call(f"{videos}/{urllib.parse.quote(video, safe='')}", headers=headers)[0]
            if state["status"] == "PROCESSING_FAILED":
                raise Problem(f"LinkedIn rejected the video: {state.get('processingFailureReason')}")
            return True if state["status"] == "AVAILABLE" else None

        wait_for(ready)
        note(UNSURE)
        _, answered = send_json(
            f"{API}/rest/posts",
            dict(
                author=owner,
                commentary=escaped(post.text),
                visibility="PUBLIC",
                lifecycleState="PUBLISHED",
                distribution=dict(feedDistribution="MAIN_FEED", targetEntities=[], thirdPartyDistributionChannels=[]),
                content=dict(media=dict(title=post.title, id=video)),
                isReshareDisabledByAuthor=False,
            ),
            headers,
        )
        note(f"https://www.linkedin.com/feed/update/{answered['x-restli-id']}")
