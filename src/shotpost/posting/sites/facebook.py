"""Facebook Reels, for a Page."""

from ...errors import Problem
from .. import accounts, meta
from ..site import UNSURE, Limits, Site
from ..web import call, form, wait_for


class Facebook(Site):
    name = "facebook"
    about = "public, right away"
    limits = Limits(shortest=3, seconds=90, only_vertical=True)

    def setup(self):
        _, _, pages = meta.sign_in("name,access_token")
        page = meta.pick(pages, [p["name"] for p in pages], "you don't manage a Facebook Page")
        accounts.save(self.name, dict(token=page["access_token"], id=page["id"]))
        print(f"Posts go to the Page {page['name']}.")

    def check(self):
        account = self.account
        return f"the Page {meta.get(account['id'], account['token'], 'name')['name']}"

    def send(self, post, note):
        token, page = self.account["token"], self.account["id"]
        reels = f"{meta.GRAPH}/{page}/video_reels"
        video = call(reels, data=form(dict(upload_phase="start", access_token=token)))[0]["video_id"]

        def status():
            return meta.get(video, token, "status").get("status", {})

        meta.send_file(
            post.video,
            f"{meta.RUPLOAD}/video-upload/{meta.VERSION}/{video}",
            token,
            lambda: status().get("uploading_phase", {}),
        )
        note(UNSURE)
        call(
            reels,
            data=form(
                dict(
                    upload_phase="finish",
                    video_id=video,
                    video_state="PUBLISHED",
                    title=post.title,
                    description=post.text,
                    access_token=token,
                )
            ),
        )
        link = f"https://www.facebook.com/reel/{video}"
        note(f"{link} (Facebook is still working on it)")

        def published():
            now = status()
            for phase in ("processing_phase", "publishing_phase"):
                if now.get(phase, {}).get("status") == "error":
                    note(None)
                    raise Problem(f"Facebook could not publish the video: {now[phase]}")
            return True if now.get("publishing_phase", {}).get("status") == "complete" else None

        wait_for(published)
        note(link)
