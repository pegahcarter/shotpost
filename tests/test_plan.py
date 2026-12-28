import pytest

from raw2reel import words
from raw2reel.project import folder, timeline


@pytest.fixture
def lengths(project, make_clip, monkeypatch):
    """lengths(vo_len, *rows): the planned seconds of one clip per row."""

    def run(vo_len, *rows):
        for r in rows:
            make_clip(project.raw / f"{r['shot']}.mp4", 0.2)
        project.takes(*((r["shot"], f"{r['shot']}.mp4") for r in rows))
        project.shots(*rows)
        monkeypatch.setattr(timeline, "speech", lambda *_: [(0.0, 4.0)])
        return timeline.plan(project.path, folder.read_shots(project.path), vo_len)

    return run


def test_cooking_covers_the_voiceover_around_a_shot_with_a_set_length(lengths):
    items = lengths(
        20,
        dict(shot="a", kind="broll", seconds=2),
        dict(shot="b", kind="broll", weight=1),
        dict(shot="c", kind="broll", weight=2),
    )
    assert [i["seconds"] for i in items] == pytest.approx([2, 18.5 / 3, 18.5 * 2 / 3])


def test_set_lengths_alone_are_left_as_they_are(lengths):
    items = lengths(20, dict(shot="a", kind="broll", seconds=2), dict(shot="b", kind="broll", seconds=3))
    assert [i["seconds"] for i in items] == [2, 3]


def test_voice_room_ends_at_the_next_talking_clip():
    items = [
        dict(kind=k, seconds=s)
        for k, s in (("talk", 3), ("broll", 4), ("photo", 1), ("broll", 2), ("talk", 5), ("broll", 9))
    ]
    assert timeline.voice_room(items) == 7
    assert timeline.voice_room(items[:1]) == 0


@pytest.mark.parametrize("seconds, warned", [(1, True), (3, False)])
def test_a_voiceover_that_would_run_into_speech_is_reported(project, make_clip, monkeypatch, capsys, seconds, warned):
    sound = "sine=300:d=2,volume=4"
    make_clip(project.raw / "a.mp4", 3)
    make_clip(project.raw / "t.mp4", 2, sound=sound)
    make_clip(project.raw / "v.mp4", 2, sound=sound)
    project.takes(("a", "a.mp4"), ("t", "t.mp4"), ("v", "v.mp4"))
    project.shots(
        dict(shot="v", kind="voice"), dict(shot="a", kind="broll", seconds=seconds), dict(shot="t", kind="talk")
    )
    monkeypatch.setattr(words, "transcribe", lambda *_: [])
    project.build()
    assert ("two voices will overlap" in capsys.readouterr().out) == warned
