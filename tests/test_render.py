"""The finished video, looked at frame by frame."""

import subprocess

import pytest

from shotpost import media, words
from shotpost.errors import Problem
from shotpost.project import render


@pytest.fixture
def project(project, make_clip, monkeypatch):
    tone = "sine=300:d=3,volume=4"
    make_clip(project.raw / "talk.mp4", 3, "red", tone)
    make_clip(project.raw / "eggs.mp4", 3, "blue")
    project.shots(
        dict(name="intro", kind="talk", card="Eggs", card_seconds=1, clips=["talk.mp4"]),
        dict(name="eggs", kind="broll", seconds=2, clips=["eggs.mp4"]),
    )
    monkeypatch.setattr(words, "transcribe", lambda *_: [(1.5, 2.5, "Hello")])
    return project


def pixel(video, seconds, x, y):
    """The color at one place and moment, as (red, green, blue)."""
    cut = f"crop=1:1:{x}:{y},format=rgb24"
    seek = ["ffmpeg", "-v", "error", "-ss", str(seconds), "-i", str(video)]
    return tuple(
        subprocess.run([*seek, "-frames:v", "1", "-vf", cut, "-f", "rawvideo", "-"], capture_output=True).stdout
    )


def white(video, seconds):
    """How many pixels of the caption's place are white."""
    seek = ["ffmpeg", "-v", "error", "-ss", str(seconds), "-i", str(video), "-frames:v", "1"]
    grey = subprocess.run(
        [*seek, "-vf", "crop=1080:200:0:1080,format=gray", "-f", "rawvideo", "-"], capture_output=True
    ).stdout
    return sum(value > 230 for value in grey)


def frame_times(video):
    found = media.ffprobe(video, "-select_streams", "v", "-show_entries", "frame=pts_time")["frames"]
    return [float(f["pts_time"]) for f in found]


def test_the_video_has_the_clips_card_captions_and_sound_in_their_places(project):
    video = render.render(project.path)
    assert video == project.path / "ep01.mp4"
    times = frame_times(video)
    assert times == pytest.approx([n / 30 for n in range(len(times))], abs=0.001)
    length = len(times) / 30
    assert media.duration(video) == pytest.approx(length, abs=0.05)
    assert pixel(video, 0.5, 10, 10)[0] > 200 and pixel(video, length - 1, 10, 10)[2] > 200  # red, then blue
    assert pixel(video, 0.5, 450, 200) != pixel(video, 1.5, 450, 200)  # the card goes after a second
    assert white(video, 2) > 1000 and white(video, 1) == 0 and white(video, length - 1) == 0
    levels = [
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-ss",
                str(at),
                "-t",
                "1",
                "-i",
                str(video),
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
        ).stderr
        for at in (1, length - 1.2)
    ]
    loud = [float(level.split("max_volume: ")[1].split(" dB")[0]) for level in levels]
    assert loud[0] > -20 and loud[1] < -60


def test_only_clips_that_changed_are_made_again(project, capsys):
    render.render(project.path)
    assert "2 of 2 clips were new or changed" in capsys.readouterr().out
    render.render(project.path)
    out = capsys.readouterr().out
    assert "0 of 2 clips were new or changed" in out and "Next:" not in out  # and it didn't build
    file = project.path / "shotpost.toml"
    file.write_text(file.read_text().replace('card = "Eggs"', 'card = "Two eggs"'))
    render.render(project.path)
    assert "1 of 2 clips were new or changed" in capsys.readouterr().out


def test_a_project_changed_in_kdenlive_is_not_rendered_without_the_changes(project):
    render.render(project.path)
    file = project.path / "ep01.kdenlive"
    file.write_text(file.read_text() + "<!-- edited -->")
    with pytest.raises(Problem, match="Export the video from Kdenlive"):
        render.render(project.path)
    project.build()
    assert render.render(project.path) == project.path / "ep01-2.mp4"


def test_the_video_to_post_is_the_one_that_render_made(project):
    with pytest.raises(Problem, match="Run: shotpost render"):
        render.rendered(project.path)
    video = render.render(project.path)
    assert render.rendered(project.path) == video
    video.write_bytes(b"something else")
    with pytest.raises(Problem, match="Run: shotpost render"):
        render.rendered(project.path)


def test_a_video_from_elsewhere_is_not_replaced(project, tmp_path):
    (project.path / "ep01.mp4").write_bytes(b"exported by hand")
    with pytest.raises(Problem, match="not a video that render made"):
        render.render(project.path)
    assert (project.path / "ep01.mp4").read_bytes() == b"exported by hand"
    assert render.render(project.path, tmp_path / "other.mp4").exists()


def test_a_voiceover_longer_than_the_clips_ends_over_black(project, make_clip):
    make_clip(project.raw / "voice.mp4", 4, sound="sine=300:d=4,volume=4")
    project.shots(
        dict(name="v", kind="voice", clips=["voice.mp4"]),
        dict(name="eggs", kind="broll", seconds=2, clips=["eggs.mp4"]),
    )
    video = render.render(project.path)
    assert media.duration(video) == pytest.approx(4, abs=0.1)
    assert pixel(video, 1, 10, 10)[2] > 200 and max(pixel(video, 3, 10, 10)) < 10


@pytest.mark.parametrize("clips", [["a.mp4"], ["a.mp4", "b.mp4"]])
def test_a_card_fades_out_at_its_end(project, make_clip, clips):
    for name in clips:
        make_clip(project.raw / name, color="black")
    shot = dict(name="eggs", kind="broll", seconds=2, card="Eggs", card_fade=1, clips=clips)
    project.shots(shot, card_color="#00FF00")
    video = render.render(project.path)
    # The box's margin above the text, so no glyph of any system font covers it.
    green = [pixel(video, at, 540, 160)[1] for at in (0.5, 1.25, 1.75, 1.96)]
    assert green[0] > 200 and green == sorted(green, reverse=True)
    assert 100 < green[1] < 220 and green[3] < 40
    file = (project.path / "ep01.kdenlive").read_text()
    assert '<filter in="30" out="59">' in file and '<property name="alpha">0=1;29=0</property>' in file
