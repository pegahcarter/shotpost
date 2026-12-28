"""TikTok drafts. TikTok lets apps it hasn't audited post only privately, so the video goes to the account's inbox,
where the person adds the text and publishes it."""

import getpass

from ...errors import Problem
from .. import accounts
from ..site import Limits, Site
from ..web import ask, call, finished, form, send_json, tries, wait_for

AUTH = "https://www.tiktok.com/v2/auth/authorize/"
API = "https://open.tiktokapis.com/v2"
PORT, CALLBACK = 8765, "/callback/"  # registered with the app as http://127.0.0.1:8765/callback/
CHUNK = 10_000_000  # TikTok takes 5 to 64 MB, and up to 128 MB in the last one


def chunks(size):
    """[(first byte, byte after the last)] as TikTok counts them: the last one also takes what is left over."""
    count = max(size // CHUNK, 1)
    return [(n * CHUNK, size if n == count - 1 else (n + 1) * CHUNK) for n in range(count)]


class TikTok(Site):
    name = "tiktok"
    about = "as a draft; open the message in your TikTok inbox to add the text and publish it"
    hashtags = 5
    widest = 2160  # it takes up to 4096 on either side
    limits = Limits(seconds=600, bytes=4_000_000_000)

    def setup(self):
        print(f"In your app on developers.tiktok.com, add the redirect address http://127.0.0.1:{PORT}{CALLBACK}")
        client = dict(
            client_key=input("Client key: ").strip(), client_secret=getpass.getpass("Client secret (hidden): ").strip()
        )
        verifier, challenge = accounts.verifier_and_challenge(hexadecimal=True)
        code, redirect = accounts.browser_code(
            AUTH,
            dict(
                client_key=client["client_key"],
                scope="video.upload",
                code_challenge=challenge,
                code_challenge_method="S256",
            ),
            PORT,
            path=CALLBACK,
        )
        self.renew(client, code=code, code_verifier=verifier, redirect_uri=redirect, grant_type="authorization_code")

    def renew(self, client, **grant):
        """Save the refresh token that TikTok gives, which can be a new one each time, and return the access token."""
        answer, _ = call(f"{API}/oauth/token/", data=form({**client, **grant}))
        if "access_token" not in answer:
            raise Problem(
                f"TikTok refused the sign-in: {answer.get('error_description') or answer.get('error')}. "
                "Run shotpost setup tiktok again"
            )
        accounts.save(
            self.name,
            dict(client, refresh_token=answer["refresh_token"], ends=accounts.ending(answer.get("refresh_expires_in"))),
        )
        return answer["access_token"]

    def headers(self):
        account = self.account
        client = {name: account[name] for name in ("client_key", "client_secret")}
        token = self.renew(client, refresh_token=account["refresh_token"], grant_type="refresh_token")
        return {"Authorization": f"Bearer {token}"}

    def check(self):
        self.headers()
        return "the account you signed in with"

    def send(self, post, note):
        headers, size = self.headers(), post.video.stat().st_size
        ranges = chunks(size)
        start = send_json(
            f"{API}/post/publish/inbox/video/init/",
            dict(
                source_info=dict(
                    source="FILE_UPLOAD", video_size=size, chunk_size=min(CHUNK, size), total_chunk_count=len(ranges)
                )
            ),
            headers,
        )[0]["data"]
        with post.video.open("rb") as f:
            for first, after in ranges:
                f.seek(first)
                data = f.read(after - first)
                tries(lambda: self.put(start["upload_url"], data, first, size))

        def arrived():
            state = send_json(f"{API}/post/publish/status/fetch/", dict(publish_id=start["publish_id"]), headers)[0][
                "data"
            ]
            if state["status"] == "FAILED":
                raise Problem(f"TikTok rejected the video: {state.get('fail_reason')}")
            return True if state["status"] in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE") else None

        wait_for(arrived)
        note("draft, finish it from your TikTok inbox")

    def put(self, url, data, first, size):
        last = first + len(data) - 1
        status, body, headers = ask(
            url, data, {"Content-Type": "video/mp4", "Content-Range": f"bytes {first}-{last}/{size}"}, "PUT"
        )
        has = headers.get("Content-Range") or ""
        if status == 416 and has.split("/")[0].endswith(f"-{last}"):
            return  # it had arrived, only the answer was lost
        if status // 100 != 2:
            finished(url, status, body)
