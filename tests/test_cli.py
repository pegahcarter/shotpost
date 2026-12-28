import pathlib
import subprocess
import sys

import pytest

from shotpost import media
from shotpost.errors import Problem


@pytest.mark.parametrize(
    "command, message",
    [
        (["build", "gone"], "shotpost.toml is missing"),
        (["post", "gone", "v.mp4", "--to", "myspace"], "myspace: not a site shotpost can post to"),
        (["setup", "myspace"], "myspace: not a site shotpost can post to"),
    ],
)
def test_a_problem_is_one_line_and_a_failed_command(tmp_path, command, message):
    p = subprocess.run([sys.executable, "-m", "shotpost", *command], capture_output=True, text=True, cwd=tmp_path)
    assert p.returncode == 1
    assert message in p.stderr
    assert len(p.stderr.splitlines()) == 1


def test_help_and_the_core_work_without_the_optional_packages(tmp_path):
    """Posting, photos and fitting clips without speech need only Pillow."""
    block = "import sys; [sys.modules.update({m: None}) for m in ('numpy', 'mediapipe', 'faster_whisper', 'librosa', 'pillow_heif')]; "
    code = (
        block
        + "import shotpost.cli, shotpost.project.build, shotpost.project.importing, shotpost.montage, shotpost.posting.send"
    )
    subprocess.run([sys.executable, "-c", code], check=True, cwd=tmp_path)


def test_a_missing_package_says_what_to_install(monkeypatch, tmp_path):
    from shotpost import beats, crop, person, sound, words

    for name in ("mediapipe", "faster_whisper", "faster_whisper.vad", "librosa", "pillow_heif"):
        monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.setattr(words, "_models", {})
    sound.voiced.cache_clear()
    file = pathlib.Path("a.heic")
    for work, extra in (
        (lambda: person.sightings(file, 0.1), "person"),
        (lambda: sound.voiced(file, 0), "speech"),
        (lambda: words.speech_model("small"), "speech"),
        (lambda: beats.beat_times(file), "beats"),
        (lambda: crop.open_photo(file), "photos"),
    ):
        with pytest.raises(Problem, match=f'the extra "{extra}"'):
            work()


def test_a_speech_model_that_can_not_be_had_is_named(monkeypatch):
    from shotpost import words

    whisper = pytest.importorskip("faster_whisper")

    def fail(*_, **__):
        raise ConnectionError("no network\nmore about it")

    monkeypatch.setattr(whisper, "WhisperModel", fail)
    monkeypatch.setattr(words, "_models", {})
    with pytest.raises(Problem, match=r"speech model small.en \(no network\)"):
        words.speech_model("small.en")


def test_other_code_can_catch_a_problem_and_go_on(tmp_path):
    with pytest.raises(Problem, match="gone.mp4"):
        media.duration(tmp_path / "gone.mp4")
