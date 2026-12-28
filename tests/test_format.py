"""Videos of every size and frame rate that can be set."""

import re

import pytest

from shotpost import cli, media, words
from shotpost.project import cover, render

LOOK = dict(cover_at=0.5, card_color="#00FF00")


@pytest.fixture
def project(project, make_clip, monkeypatch):
    make_clip(project.raw / "talk.mp4", 2, "red", "sine=300:d=2,volume=4")
    make_clip(project.raw / "eggs.mp4", 2, "blue", size="320x180")
    project.plan = lambda **settings: project.shots(
        dict(name="intro", kind="talk", card="Eggs", clips=["talk.mp4"]),
        dict(name="eggs", kind="broll", seconds=1, crop="50", clips=["eggs.mp4"]),
        **LOOK,
        **settings,
    )
    monkeypatch.setattr(words, "transcribe", lambda *_: [(0.5, 1.5, "Hello")])
    return project


def picture(video, width):
    """The frame at 1 second, as a picture `width` wide, where the card and the caption are both on."""
    from PIL import Image

    out = video.with_suffix(".png")
    media.ffmpeg("-ss", 1, "-i", video, "-frames:v", 1, "-vf", f"scale={width}:-2:flags=area", out)
    with Image.open(out) as img:
        return img.convert("RGB")


@pytest.mark.parametrize("resolution, fps, size", [("720p", 24, (720, 1280)), ("4k", 60, (2160, 3840))])
def test_a_video_has_its_size_and_rate_and_looks_like_the_standard_one(project, resolution, fps, size):
    from PIL import ImageChops, ImageStat

    project.plan()
    standard = render.render(project.path)
    expected, seconds = picture(standard, 360), media.duration(standard)
    project.plan(resolution=resolution, fps=fps)
    video = render.render(project.path)
    assert media.shape(video) == size
    stream = media.ffprobe(
        video, "-select_streams", "v", "-count_packets", "-show_entries", "stream=avg_frame_rate,nb_read_packets"
    )["streams"][0]
    assert stream["avg_frame_rate"] == f"{fps}/1"
    assert int(stream["nb_read_packets"]) == pytest.approx(seconds * fps, abs=2)
    assert media.duration(video) == pytest.approx(seconds, abs=0.1)
    assert max(ImageStat.Stat(ImageChops.difference(expected, picture(video, 360))).mean) < 2
    profile = re.search(r"<profile [^>]*>", (project.path / "ep01.kdenlive").read_text())[0]
    assert f'width="{size[0]}" height="{size[1]}"' in profile and f'frame_rate_num="{fps}"' in profile


def test_a_cover_is_as_large_for_every_size_of_video(project):
    from PIL import Image

    project.plan(resolution="720p", fps=60)
    with Image.open(cover.cover(project.path)) as img:
        assert img.size == (1080, 1920)


def test_a_horizontal_video_fills_its_picture_and_shows_a_tall_clip_whole(project, make_clip):
    from PIL import Image

    project.plan(orientation="horizontal")
    made = render.render(project.path)
    assert media.shape(made) == (1920, 1080)
    profile = re.search(r"<profile [^>]*>", (project.path / "ep01.kdenlive").read_text())[0]
    assert 'width="1920" height="1080"' in profile and 'display_aspect_num="16"' in profile
    with Image.open(cover.cover(project.path)) as img:
        assert img.size == (1920, 1080)
        left, right = img.convert("RGB").getpixel((5, 540)), img.convert("RGB").getpixel((1914, 540))
        assert left[0] > 150 and right[0] > 150  # no black at the sides


@pytest.mark.parametrize("kind", ["clip", "photo"])
def test_a_tall_picture_in_a_horizontal_video_is_not_cut_off(tmp_path, kind):
    """Its top and bottom are blue, and they would be gone if it filled the width."""
    from PIL import Image

    from shotpost import fit

    img = Image.new("RGB", (360, 640), "red")
    img.paste("blue", (0, 0, 360, 60))
    img.paste("blue", (0, 580, 360, 640))
    img.save(tmp_path / "tall.png")
    source, out = tmp_path / "tall.png", tmp_path / "out.mp4"
    if kind == "clip":
        source = tmp_path / "tall.mp4"
        media.ffmpeg("-loop", 1, "-i", tmp_path / "tall.png", "-t", 1, "-pix_fmt", "yuv420p", source)
    fit.fit(source, 0.5, "broll", out, {}, media.Format(1080, 30, horizontal=True))
    media.ffmpeg("-i", out, "-frames:v", 1, tmp_path / "frame.png")
    with Image.open(tmp_path / "frame.png") as frame:
        assert frame.size == (1920, 1080)
        middle = [frame.convert("RGB").getpixel((960, y)) for y in (10, 540, 1070)]
        side = frame.convert("RGB").getpixel((100, 540))
    assert [max(range(3), key=color.__getitem__) for color in middle] == [2, 0, 2]
    assert side[0] > 150


def test_clips_without_a_project_can_have_another_size(tmp_path, make_clip, monkeypatch):
    make_clip(tmp_path / "a.mp4", 1, size="320x180")
    (tmp_path / "plan.csv").write_text("file,seconds,kind,crop\na.mp4,0.5,broll,50\n")
    monkeypatch.chdir(tmp_path)
    for command in (["fit", "plan.csv", "--fps", "60", "--horizontal"], ["vertical", "a.mp4", "--crop", "50"]):
        args = cli.parser().parse_args([*command, "--resolution", "720p"])
        args.run(args)
    fitted = tmp_path / "fitted" / "preview.mp4"
    assert media.shape(fitted) == (1280, 720) and media.shape(tmp_path / "vertical" / "a.mp4") == (720, 1280)
    rate = media.ffprobe(fitted, "-select_streams", "v", "-show_entries", "stream=avg_frame_rate")["streams"][0]
    assert rate["avg_frame_rate"] == "60/1"
