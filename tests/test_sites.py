"""What every site has to do the same way. A new site only needs a stand-in in fakes.py to be tested here."""

import shutil

import pytest
from fakes import FAKES

from shotpost.errors import Problem
from shotpost.posting.sites import SITES

every_site = pytest.mark.parametrize("site", FAKES)
public = [site for site in FAKES if site != "tiktok"]  # TikTok gets a draft, so a second one does no harm


def test_every_site_is_tested():
    assert set(FAKES) == set(SITES)


@every_site
def test_a_site_gets_the_whole_video_and_the_text_once(sites, site):
    sites.send(site, site)
    sites.send(site)
    assert sites[site].got == sites.video
    assert sites[site].published == ["Title" if sites[site].texts else ""]
    assert sites.record() == {site: sites[site].link}


@every_site
def test_an_expired_sign_in_stops_before_anything_is_posted_anywhere(sites, site, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("asked to publish"))
    sites[site].expired = True
    with pytest.raises(Problem) as stopped:
        sites.send(*FAKES)
    assert f"shotpost setup {site}" in str(stopped.value)
    assert not any(sites[name].got for name in FAKES)


@pytest.mark.parametrize("site", ["youtube", "instagram", "facebook"])
def test_a_dropped_upload_goes_on_from_where_it_stopped(sites, site):
    sites[site].drops = [300_000, 100_000]
    sites.send(site)
    assert sites[site].starts == [0, 300_000, 400_000]
    assert sites[site].got == sites.video
    assert sites[site].published == ["Title"]


@pytest.mark.parametrize("site", [site for site in public if site not in ("youtube", "mastodon")])
def test_a_post_whose_answer_was_lost_is_not_made_again(sites, site):
    """YouTube and Mastodon can be asked again without posting twice, the others can't."""
    sites[site].lose = "publish"
    with pytest.raises(Problem):
        sites.send(site)
    sites[site].lose = None
    with pytest.raises(Problem, match="may already be up"):
        sites.send(site)
    assert len(sites[site].published) == 1


@every_site
def test_an_upload_is_not_read_into_memory_at_once(sites, site, monkeypatch):
    from shotpost.posting import send

    monkeypatch.setattr(send, "prepare", lambda video, out, widest: shutil.copy(video, out))
    monkeypatch.setattr(send.pathlib.Path, "read_bytes", lambda path: pytest.fail(f"read all of {path}"))
    sites.send(site)
