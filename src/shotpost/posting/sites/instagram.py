"""Instagram Reels, for a professional account that is linked to a Facebook Page."""

from ...errors import Problem
from .. import accounts, meta
from ..site import UNSURE, Limits, Site
from ..web import call, form, wait_for


class Instagram(Site):
    name = "instagram"
    about = "public, right away"
    # Instagram announced a limit of 5 hashtags in December 2025; its API reference still says 30
    hashtags = 5
    limits = Limits(characters=2200, hashtags=5, names=20, shortest=3, seconds=900, bytes=300_000_000)

    def setup(self):
        token, ends, pages = meta.sign_in("name,instagram_business_account{id,username}")
        found = [p["instagram_business_account"] for p in pages if p.get("instagram_business_account")]
        user = meta.pick(
            found,
            [f"@{a['username']}" for a in found],
            "no Instagram professional account is linked to a Facebook Page you manage",
        )
        accounts.save(self.name, dict(token=token, id=user["id"], ends=ends))
        print(f"Posts go to @{user['username']}. The sign-in lasts about 60 days.")

    def check(self):
        account = self.account
        return f"@{meta.get(account['id'], account['token'], 'username')['username']}"

    def send(self, post, note):
        token, user = self.account["token"], self.account["id"]
        box = call(
            f"{meta.GRAPH}/{user}/media",
            data=form(
                dict(
                    media_type="REELS",
                    upload_type="resumable",
                    caption=post.text,
                    share_to_feed="true",
                    access_token=token,
                )
            ),
        )[0]["id"]
        meta.send_file(
            post.video,
            f"{meta.RUPLOAD}/ig-api-upload/{meta.VERSION}/{box}",
            token,
            lambda: meta.get(box, token, "video_status").get("video_status", {}).get("uploading_phase", {}),
        )

        def ready():
            state = meta.get(box, token, "status_code,status")
            if state.get("status_code") in ("ERROR", "EXPIRED"):
                raise Problem(f"Instagram rejected the video: {state.get('status')}")
            return True if state.get("status_code") == "FINISHED" else None

        wait_for(ready)
        note(UNSURE)
        media = call(f"{meta.GRAPH}/{user}/media_publish", data=form(dict(creation_id=box, access_token=token)))[0][
            "id"
        ]
        note(f"posted, media {media}")
        note(meta.get(media, token, "permalink").get("permalink", f"posted, media {media}"))
