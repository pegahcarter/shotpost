import subprocess

import pytest

from shotpost import beats


def song(path, seconds):
    """120 beats a minute, with a bass note on the first beat of each bar and the chord changing there."""
    beat = "exp(-30*mod(t,0.5))*0.2*sin(2*PI*1000*t)"
    bass = "exp(-12*mod(t,2))*0.6*sin(2*PI*60*t)"
    chord = "0.1*sin(2*PI*(if(mod(floor(t/2),2),330,440))*t)"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc='{beat}+{bass}+{chord}':s=44100:d={seconds}",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.mark.parametrize("name, seconds", [("song.m4a", 30), ("song.mp3", 30), ("song.wav", 8), ("song.m4a", 21)])
def test_beats_of_any_format_and_length(tmp_path, name, seconds):
    found, length = beats.beat_times(song(tmp_path / name, seconds))
    assert length == pytest.approx(seconds, abs=0.06)
    gaps = [b - a for a, b in zip(found, found[1:])]
    assert len(found) > seconds
    assert sorted(gaps)[len(gaps) // 2] == pytest.approx(0.5, abs=0.03)


def test_the_first_beat_starts_a_bar(tmp_path):
    first = beats.beat_times(song(tmp_path / "song.m4a", 40))[0][0]
    assert min(first % 2, 2 - first % 2) < 0.06
