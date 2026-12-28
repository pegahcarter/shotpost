"""What every site has in common."""

import dataclasses
import pathlib
import re

from . import accounts

UNSURE = "publishing, result unknown"  # in posted.json until the site has answered


@dataclasses.dataclass
class Post:
    project: pathlib.Path
    video: pathlib.Path  # the file for this site: as rendered, or a prepared copy
    title: str
    text: str
    privacy: str = "public"
    at: str | None = None


@dataclasses.dataclass
class Limits:
    """What a site takes. None is no limit, or none that it tells."""

    characters: int | None = None
    hashtags: int | None = None
    names: int | None = None
    text_bytes: int | None = None
    seconds: float | None = None
    shortest: float = 0
    bytes: int | None = None
    only_vertical: bool = False

    def problems(self, text, seconds, size, shape):
        """What is over a limit, in words."""
        counts = [
            (self.characters, len(text), "characters"),
            (self.text_bytes, len(text.encode()), "bytes of text"),
            (self.hashtags, len(re.findall(r"#\w+", text)), "hashtags"),
            (self.names, len(re.findall(r"(?<!\w)@\w+", text)), "@ names"),
            (self.seconds, seconds, "seconds of video"),
            (self.bytes and self.bytes / 1e6, size / 1e6, "MB of video"),
        ]
        found = [
            f"takes {most:g} {what} and it has {has:.4g}"
            for most, has, what in counts
            if most is not None and has > most
        ]
        if seconds < self.shortest:
            found.append(f"needs {self.shortest:g} seconds of video and it has {seconds:.1f}")
        if self.only_vertical and shape[0] >= shape[1]:
            found.append("takes only vertical video")
        return found


class Site:
    """A place to post to. A new one needs a module with a subclass, and a line in sites/__init__.py."""

    name = ""  # as in --to
    about = ""  # what happens to a post there, for the confirmation
    limits = Limits()
    prepared = True  # whether it gets a copy that prepare() makes
    widest = 1080  # pixels of that copy's short side; a larger video is made smaller for this site
    hashtags = 3  # in a draft of its text
    schedules = False  # whether privacy and time can be chosen
    expired = r'"code":\s*190\b|invalid_grant|ExpiredToken|EXPIRED_ACCESS_TOKEN|access_token_invalid'  # in the answer to an ended sign-in

    @property
    def account(self):
        return accounts.load(self.name)

    def setup(self):
        """Ask for what the site needs to sign in, and save it."""
        raise NotImplementedError

    def check(self):
        """Try the sign-in and return the account it is for. May set self.limits to what the site says."""
        raise NotImplementedError

    def send(self, post, note):
        """Post it. note(text) records what is known, with UNSURE just before the step that can't be repeated
        and None if it turns out that nothing was posted."""
        raise NotImplementedError

    def settle(self, project):
        """What became of a post whose answer never came: its address, "" if nothing was posted, or None if unknown."""
        return None
