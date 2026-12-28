"""Every site a video can be posted to."""

from .bluesky import Bluesky
from .facebook import Facebook
from .instagram import Instagram
from .linkedin import LinkedIn
from .mastodon import Mastodon
from .tiktok import TikTok
from .youtube import YouTube

SITES = {site.name: site for site in (YouTube, Instagram, Facebook, TikTok, LinkedIn, Bluesky, Mastodon)}
