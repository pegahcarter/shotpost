"""Uploads that a later run goes on with."""

import pytest
from fakes import only_mine

from shotpost import files
from shotpost.errors import Problem
from shotpost.posting import accounts, web
from shotpost.posting.sites.youtube import SESSIONS


@pytest.fixture
def stopped(sites, monkeypatch):
    """The sites after a run that gave up on YouTube after a third of the video."""
    sites["youtube"].drops = [340_000]
    monkeypatch.setattr(web, "WAITS", ())
    with pytest.raises(Problem, match="upload stopped at"):
        sites.send("youtube", privacy="private")
    monkeypatch.setattr(web, "WAITS", (0, 0, 0))
    assert sites["youtube"].published == []
    return sites


def test_the_next_run_goes_on_with_a_stopped_upload(stopped, capsys):
    stopped.send("youtube", privacy="private")
    assert stopped["youtube"].starts == [0, 340_000]
    assert "an earlier upload stopped at 33%" in capsys.readouterr().out
    assert stopped["youtube"].published == ["Title"]
    assert accounts.saved(SESSIONS) == {}


@pytest.mark.parametrize("change", ["text", "video", "privacy"])
def test_a_stopped_upload_of_something_else_is_not_gone_on_with(stopped, change):
    if change == "text":
        (stopped.path / "post.txt").write_text("New title\n")
    if change == "video":
        stopped.video = stopped.video[::-1]
        (stopped.path / "v.mp4").write_bytes(stopped.video)
    stopped.send("youtube", privacy="unlisted" if change == "privacy" else "private")
    assert stopped["youtube"].starts == [0, 0]
    assert stopped["youtube"].got == stopped.video
    assert stopped["youtube"].meta["snippet"]["title"] == ("New title" if change == "text" else "Title")
    assert len(stopped["youtube"].published) == 1


def test_an_upload_that_finished_after_the_run_stopped_is_recorded_and_not_repeated(stopped):
    stopped["youtube"].got = bytearray(stopped.video)
    stopped.send("youtube")
    assert stopped["youtube"].published == []
    assert stopped.record() == {"youtube": "https://youtube.com/shorts/1 (private)"}


def test_an_upload_youtube_no_longer_knows_stops_the_next_run(stopped):
    stopped["youtube"].gone = True
    with pytest.raises(Problem, match="may already be up"):
        stopped.send("youtube")


def test_the_address_of_an_upload_is_only_in_a_private_file(stopped):
    address = f"{stopped['youtube'].url}/video"
    assert address not in (stopped.path / "posted.json").read_text()
    kept = files.CONFIG / f"{SESSIONS}.json"
    assert address in kept.read_text() and only_mine(kept)


def test_an_answer_that_was_lost_is_asked_for_again(sites):
    sites["youtube"].lose = "publish"
    sites.send("youtube")
    assert sites["youtube"].published == ["Title"]
    assert sites.record() == {"youtube": "https://youtube.com/shorts/1 (public)"}


def test_a_scheduled_video_is_private_until_then(sites):
    sites.send("youtube", at="2099-01-07T17:00:00-08:00")
    assert sites["youtube"].meta["status"]["privacyStatus"] == "private"
    assert sites["youtube"].meta["status"]["publishAt"] == "2099-01-07T17:00:00-08:00"
    assert "scheduled 2099" in sites.record()["youtube"]


def test_a_long_title_is_shortened_at_a_word(sites):
    (sites.path / "post.txt").write_text("word " * 30)
    sites.send("youtube")
    title = sites["youtube"].meta["snippet"]["title"]
    assert len(title) <= 100 and title.endswith("word...")
