import pathlib

import pytest

from shotpost import ready, system
from shotpost.errors import Problem


@pytest.fixture(autouse=True)
def computer(monkeypatch, tmp_path):
    """A computer without agents, whose models don't have to be downloaded."""
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(ready, "installed", lambda extra: extra == "beats")
    return tmp_path


def test_setup_says_what_is_there_and_what_is_left_out(capsys):
    ready.get_ready()
    said = capsys.readouterr().out
    assert "OK       ffmpeg" in said and "OK       beats" in said and "LEFT OUT speech" in said and "Ready." in said


def test_setup_stops_without_ffmpeg(monkeypatch, capsys):
    monkeypatch.setattr(ready.shutil, "which", lambda program: None)
    with pytest.raises(Problem, match="Install ffmpeg, and run shotpost setup again"):
        ready.get_ready()
    assert "MISSING  ffmpeg" in capsys.readouterr().out


def test_agents_get_the_skill(computer):
    ready.get_ready()
    assert not (computer / ".claude").exists()
    (computer / ".claude").mkdir()
    ready.get_ready()
    assert (computer / ".claude/skills/shotpost/SKILL.md").read_bytes() == ready.SKILL.read_bytes()


@pytest.mark.parametrize(
    "platform, tool, command",
    [
        ("win32", None, "winget install Gyan.FFmpeg"),
        ("darwin", "brew", "brew install ffmpeg"),
        ("darwin", None, "https://ffmpeg.org"),
        ("linux", "dnf", "sudo dnf install ffmpeg"),
        ("linux", None, "https://ffmpeg.org"),
    ],
)
def test_every_system_gets_its_own_command(monkeypatch, platform, tool, command):
    monkeypatch.setattr(system.sys, "platform", platform)
    monkeypatch.setattr(system.shutil, "which", lambda name: name == tool or None)
    assert command in system.how_to_install("ffmpeg")
