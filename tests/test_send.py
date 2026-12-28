import argparse
import time

import pytest

from shotpost import cli
from shotpost.errors import Problem
from shotpost.posting import accounts, send


@pytest.mark.parametrize(
    "text, site, said",
    [
        ("a" * 2201, "instagram", "takes 2200 characters and it has 2201"),
        ("#a " * 6, "instagram", "takes 5 hashtags and it has 6"),
        ("@a " * 21, "instagram", "takes 20 @ names and it has 21"),
        ("é" * 2501, "youtube", "takes 5000 bytes of text and it has 5002"),
        ("a" * 301, "bluesky", "takes 300 characters and it has 301"),
    ],
)
def test_text_a_site_would_refuse_stops_before_anything_is_posted(sites, text, site, said):
    (sites.path / "post.txt").write_text(text, "utf-8")
    with pytest.raises(Problem, match=f"{site} {said}"):
        sites.send("mastodon" if len(text) < 500 else "youtube", site)
    assert not sites["mastodon"].got and not sites["youtube"].got


def test_a_video_too_long_or_too_big_stops_before_anything_is_posted(sites, monkeypatch):
    monkeypatch.setattr(send, "duration", lambda _: 91)
    monkeypatch.setattr(send.SITES["instagram"].limits, "bytes", 1_000_000)
    with pytest.raises(
        Problem, match="takes 1 MB of video and it has 1.02; facebook takes 90 seconds of video and it has 91"
    ):
        sites.send("youtube", "instagram", "facebook")
    assert not sites["youtube"].got


def test_a_horizontal_video_goes_to_every_site_but_facebook(sites, monkeypatch):
    monkeypatch.setattr(send, "shape", lambda _: (1920, 1080))
    with pytest.raises(Problem, match="nothing was posted: facebook takes only vertical video"):
        sites.send("youtube", "facebook")
    assert not sites["youtube"].got
    sites.send(*(name for name in send.SITES if name != "facebook"))
    assert sites["youtube"].published == ["Title"]


def test_a_site_can_have_its_own_text(sites):
    (sites.path / "post.bluesky.txt").write_text("Short #eggs é https://a.example/b.", "utf-8-sig")
    sites.send("youtube", "bluesky")
    assert sites["youtube"].published == ["Title"]
    assert sites["bluesky"].published == ["Short #eggs é https://a.example/b."]
    marks = [
        (f["index"]["byteStart"], f["index"]["byteEnd"], f["features"][0]) for f in sites["bluesky"].record["facets"]
    ]
    text = sites["bluesky"].published[0].encode()
    assert [(text[a:b].decode(), f.get("tag") or f.get("uri")) for a, b, f in marks] == [
        ("#eggs", "eggs"),
        ("https://a.example/b", "https://a.example/b"),
    ]


def test_the_limit_of_a_mastodon_server_is_used(sites):
    sites["mastodon"].most = 4
    with pytest.raises(Problem, match="mastodon takes 4 characters and it has 5"):
        sites.send("mastodon")


def test_nothing_is_posted_without_a_yes(sites, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "ok")
    with pytest.raises(Problem, match="nothing was posted"):
        sites.send("youtube")
    assert not sites["youtube"].got


@pytest.mark.parametrize("options", [dict(at="2099-01-07T17:00:00-08:00"), dict(privacy="private")])
def test_what_should_not_be_public_yet_never_goes_to_a_site_that_would_show_it(sites, options):
    with pytest.raises(Problem, match="public right away"):
        sites.send("youtube", "instagram", **options)
    assert not sites["youtube"].got and not sites["instagram"].got


def test_a_reel_whose_link_lookup_fails_is_not_posted_again(sites):
    sites["instagram"].lose = "link"
    with pytest.raises(Problem):
        sites.send("instagram")
    sites["instagram"].lose = None
    sites.send("instagram")
    assert sites["instagram"].published == ["Title"]


def test_a_video_facebook_could_not_process_can_be_posted_again(sites):
    sites["facebook"].failed = True
    with pytest.raises(Problem, match="could not publish"):
        sites.send("facebook")
    assert sites.record() == {}


def test_a_mastodon_post_whose_answer_was_lost_is_asked_for_again(sites):
    fake = sites["mastodon"]
    keys = []
    real = fake.publish

    def publish(text, answer):
        keys.append(text)
        fake.lose = None if len(keys) > 1 else "publish"
        return real(text, answer)

    fake.publish = publish
    sites.send("mastodon")
    assert sites.record() == {"mastodon": fake.link}


def test_an_account_that_reached_blueskys_limit_is_told_so(sites):
    sites["bluesky"].lose = "limit"
    with pytest.raises(Problem, match="too many videos today"):
        sites.send("bluesky")


def test_a_bluesky_upload_that_was_finished_is_not_finished_twice(sites):
    sites["bluesky"].lose = "finish"
    sites.send("bluesky")
    assert sites["bluesky"].published == ["Title"]


@pytest.mark.parametrize("days, said", [(3, True), (30, False), (None, False)])
def test_a_sign_in_about_to_end_is_mentioned(sites, capsys, days, said):
    if days:
        accounts.save("youtube", dict(accounts.load("youtube"), ends=time.time() + days * 86400))
    sites.send("youtube")
    assert ("sign-in ends on" in capsys.readouterr().out) == said


@pytest.mark.parametrize("text", ["tomorrow", "2099-01-07T17:00:00", "2020-01-07T17:00:00-08:00"])
def test_a_time_that_cannot_work_stops_early(text):
    with pytest.raises(argparse.ArgumentTypeError):
        cli.later(text)


def test_notes_and_empty_texts(sites):
    (sites.path / "post.txt").write_text("---\nonly notes")
    with pytest.raises(Problem, match="is empty"):
        sites.send("youtube")


def test_the_copy_for_the_sites_plays(tmp_path, make_clip):
    from shotpost.media import ffprobe
    from shotpost.posting.video import prepare

    prepare(make_clip(tmp_path / "a.mov", 1, sound="sine=300"), tmp_path / "b.mp4", 1080)
    assert [s["codec_name"] for s in ffprobe(tmp_path / "b.mp4", "-show_entries", "stream=codec_name")["streams"]] == [
        "h264",
        "aac",
    ]
    data = (tmp_path / "b.mp4").read_bytes()
    assert data.index(b"moov") < data.index(b"mdat") and b"elst" not in data


@pytest.mark.parametrize(
    "size, widest, made", [("360x640", 180, (180, 320)), ("640x360", 180, (320, 180)), ("360x640", 720, (360, 640))]
)
def test_a_copy_is_made_smaller_for_a_site_but_never_larger(tmp_path, make_clip, size, widest, made):
    from shotpost.media import shape
    from shotpost.posting.video import prepare

    prepare(make_clip(tmp_path / "a.mp4", 0.3, size=size), tmp_path / "b.mp4", widest)
    assert shape(tmp_path / "b.mp4") == made


def test_each_site_gets_the_size_it_takes(sites, monkeypatch):
    monkeypatch.setattr(send, "prepare", lambda video, out, widest: out.write_bytes(b"%d" % widest * 1000))
    sites.send("youtube", "instagram", "tiktok")
    assert sites["youtube"].got == sites.video
    assert sites["instagram"].got == b"1080" * 1000 and sites["tiktok"].got == b"2160" * 1000


def test_a_tiktok_part_whose_answer_was_lost_is_not_sent_twice(sites, monkeypatch):
    from shotpost.posting.sites import tiktok

    monkeypatch.setattr(tiktok, "CHUNK", 400_000)
    sites["tiktok"].lose = "part"
    sites.send("tiktok")
    assert sites["tiktok"].starts == [0, 400_000]
    assert sites["tiktok"].got == sites.video
