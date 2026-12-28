import itertools
import subprocess

import pytest

from shotpost import beats, fit, media


@pytest.fixture
def two_halves(tmp_path):
    """A 10 s clip that is red until 5 s and blue after it."""
    path = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=180x320:r=30:d=5",
            "-f",
            "lavfi",
            "-i",
            "color=blue:s=180x320:r=30:d=5",
            "-filter_complex",
            "[0][1]concat",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    return path


def first_color(path):
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-vf",
            "scale=1:1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    return "red" if raw[0] > raw[2] else "blue"


@pytest.mark.parametrize(
    "edits, seconds, speed, color, noted",
    [
        ({}, 4, 2.5, "red", False),
        ({"from": "5"}, 4, 1.25, "blue", False),
        ({"from": "5", "max_speed": "1"}, 4, 1, "blue", False),
        ({"from": "9"}, 2, 1, "blue", True),
    ],
)
def test_the_clip_starts_where_from_says(two_halves, tmp_path, edits, seconds, speed, color, noted):
    out = tmp_path / "out.mp4"
    made, note = fit.fit(two_halves, seconds, "broll", out, edits, media.Format(1080, 30))
    assert made == pytest.approx(speed)
    assert first_color(out) == color
    assert media.duration(out) == pytest.approx(seconds, abs=0.02)
    assert ("starts at 8.0s" in note) == noted


def test_a_cut_on_the_beat_fits_the_footage_after_from(two_halves):
    rows = [{"file": "clip.mp4", "seconds": "9", "kind": "broll", "from": "5"}]
    beats.snap(rows, two_halves.parent, ([float(b) for b in range(1, 20)], 20), 1, 30)
    assert rows[0]["seconds"] == 5


def test_the_beats_start_over_with_the_song(tmp_path):
    rows = [{"file": "photo.jpg", "seconds": "2.3", "kind": "broll"} for _ in range(4)]
    beats.snap(rows, tmp_path, ([0.5, 1.5, 2.5], 3.2), 2, 30)
    ends = list(itertools.accumulate(r["seconds"] for r in rows))
    assert ends == pytest.approx([2.5, 3.7, 6.9, 8.9], abs=1 / 30)  # 0.5 and 2.5 of each time through


def test_a_photo_among_the_cooking_clips_can_last_as_long_as_planned(tmp_path):
    rows = [{"file": "photo.jpg", "seconds": "2.2", "kind": "broll"}]
    beats.snap(rows, tmp_path, ([float(b) for b in range(1, 20)], 20), 1, 30)
    assert rows[0]["seconds"] == 2
