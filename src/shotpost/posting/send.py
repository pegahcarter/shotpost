"""Posts a project's video to one or more sites, each at most once."""

import contextlib
import json
import pathlib
import re
import tempfile

from ..errors import Problem
from ..files import need_files, save
from ..media import duration, shape
from . import accounts
from .site import UNSURE, Post
from .sites import SITES
from .video import prepare
from .web import Refused

NOTES = "---"  # in a text file: what follows this line is for you and is never posted


def without_notes(text):
    return re.split(rf"^{NOTES}\s*$", text, maxsplit=1, flags=re.M)[0].strip()


class Record:
    """posted.json: where the video went. A site that has it, or may have it, is never sent it again."""

    def __init__(self, project):
        self.file = project / "posted.json"
        self.sites = json.loads(self.file.read_text("utf-8")) if self.file.exists() else {}

    def note(self, name, text):
        """text is what is known about the post, or None if there is none."""
        self.sites.pop(name, None)
        if text:
            self.sites[name] = text
        save(self.file, json.dumps(self.sites, indent=2).encode())


@contextlib.contextmanager
def signed_in(site):
    """Say what to run when a site turns out to have ended the sign-in."""
    try:
        yield
    except Refused as e:
        if e.status != 401 and not re.search(site.expired, e.body):
            raise
        raise Problem(f"{e}\nThe sign-in no longer works. Run: shotpost setup {site.name}")


def chosen(names):
    unknown = [name for name in names if name not in SITES]
    if unknown:
        raise Problem(f"{', '.join(unknown)}: not a site shotpost can post to. The sites are {', '.join(SITES)}")
    return [SITES[name]() for name in dict.fromkeys(names)]


def text_for(project, site):
    """The text in post.SITE.txt, or else in post.txt."""
    path = next((p for p in (project / f"post.{site.name}.txt", project / "post.txt") if p.exists()), None)
    if not path:
        raise Problem(f"{project / 'post.txt'} is missing. Write it, or run: shotpost text {project}")
    text = without_notes(path.read_text("utf-8-sig"))
    if not text:
        raise Problem(f"{path} is empty")
    return text


def still_to_do(sites, project, record):
    """The sites that don't have the video. Stops if one of them may have it."""
    for site in sites:
        if record.sites.get(site.name) == UNSURE:
            with signed_in(site):
                became = site.settle(project)
            if became is None:
                raise Problem(
                    f"{site.name}: an earlier run stopped while publishing, so the video may already be up. Look at the "
                    f"account. If it isn't there, delete the {site.name} line from {record.file} and run this again."
                )
            record.note(site.name, became)
    for site in sites:
        if site.name in record.sites:
            print(
                f"{site.name}: already posted ({record.sites[site.name]}), skipping. Delete it from {record.file} to post again."
            )
    return [site for site in sites if site.name not in record.sites]


def check_limits(posts):
    facts, over = {}, []
    for site, post in posts:
        video = post.video
        if video not in facts:
            facts[video] = duration(video), video.stat().st_size, shape(video)
        over += [f"{site.name} {problem}" for problem in site.limits.problems(post.text, *facts[video])]
    if over:
        raise Problem(f"nothing was posted: {'; '.join(over)}. A shorter text for one site can go in post.SITE.txt")


def send(project, video, names, privacy="public", at=None):
    """Post after the person confirms. Every check for every site comes first, so a problem can't leave the video on
    some of them only."""
    sites = chosen(names)
    for site in sites:
        if (at or privacy != "public") and not site.schedules:
            raise Problem(
                f"{site.name} posts are public right away. Leave out --at and --privacy, or post there separately"
            )
    need_files([video])
    texts = {site.name: text_for(project, site) for site in sites}
    record = Record(project)
    sites = still_to_do(sites, project, record)
    if not sites:
        return
    with tempfile.TemporaryDirectory() as tmp:
        for site in sites:
            with signed_in(site):
                account = site.check()
            how = (f"scheduled {at}" if at else privacy) if site.schedules else site.about
            print(f"{site.name}: {account} ({how})")
            accounts.warn_ending(site.name)
        copies = {width: pathlib.Path(tmp) / f"{width}.mp4" for width in {s.widest for s in sites if s.prepared}}
        for width, copy in copies.items():
            prepare(video, copy, width)
        posts = [
            (
                site,
                Post(
                    project,
                    copies[site.widest] if site.prepared else video,
                    texts[site.name].split("\n")[0],
                    texts[site.name],
                    privacy,
                    at,
                ),
            )
            for site in sites
        ]
        check_limits(posts)
        print(f"Video: {video}")
        for text in dict.fromkeys(post.text for _, post in posts):
            print(f"\nText for {', '.join(site.name for site, post in posts if post.text == text)}:\n{text}")
        if input('\nType "post" to publish this video and text: ').strip() != "post":
            raise Problem("nothing was posted")
        for site, post in posts:
            with signed_in(site):
                site.send(post, lambda text: record.note(site.name, text))
            print(f"{site.name}: {record.sites[site.name]}")
