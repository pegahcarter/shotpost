import pathlib
import subprocess

import pytest

from shotpost import sound

# Speech from 1.2 to 3.3 s once delayed: "If you trip over a crack in the sidewalk", from ffmpeg's flite, which not
# every build of ffmpeg has.
LINE = pathlib.Path(__file__).with_name("line.flac")


def recording(path, volume, bang):
    graph = (
        f"[0:a]aresample=48000,volume={volume}dB,adelay=1000,apad[line];"
        f"[1:a]volume='if(between(t,4.2,4.3),{bang},0)':eval=frame[bang];"
        "[line][2:a][bang]amix=inputs=3:normalize=0:duration=shortest[a]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(LINE),
            "-f",
            "lavfi",
            "-i",
            "sine=200:r=48000:d=9",
            "-f",
            "lavfi",
            "-i",
            "anoisesrc=a=0.001:r=48000:d=9",
            "-filter_complex",
            graph,
            "-map",
            "[a]",
            "-t",
            "9",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.mark.parametrize("volume, bang", [(0, 0), (-15, 7), (-30, 0), (-30, 7)])
def test_words_are_kept_however_quiet_and_silence_is_cut(tmp_path, volume, bang):
    spans = sound.speech(recording(tmp_path / "talk.wav", volume, bang))
    assert any(s <= 1.25 and e >= 3.3 for s, e in spans)
    assert sum(e - s for s, e in spans) < 5


def test_speech_inside_a_quiet_part_splits_it():
    assert sound.without_speech([(0, 10)], [(4, 5)]) == [(0, 4), (5, 10)]
    assert sound.without_speech([(0, 10)], [(0.5, 5)]) == [(5, 10)]


def test_a_pause_keeps_its_place_when_a_word_only_touches_it():
    assert sound.without_speech([(3.35, 5)], [(1, 3.4)]) == [(3.35, 5)]
