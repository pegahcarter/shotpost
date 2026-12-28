import pytest

from shotpost import fit, media, shotlist
from shotpost.errors import Problem
from shotpost.project import folder


def row(**values):
    return [dict(dict(name="eggs", kind="broll"), **values)]


@pytest.mark.parametrize(
    "values, said",
    [
        (dict(remove="1-2"), "remove has no effect on a broll clip"),
        (dict(kind="talk", max_speed="2"), "max_speed has no effect on a talk clip"),
        (dict(kind="voice", uncut="3"), "uncut has no effect on a voice clip"),
        (dict(max_speed="0.5"), "max_speed below 1 has no effect"),
    ],
)
def test_a_setting_that_does_nothing_is_reported(capsys, values, said):
    shotlist.check_edits(row(**values), "name")
    assert f"NOTE eggs: {said}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "values", [dict(seconds="0"), dict(weight="0"), dict(**{"from": "-2"}), dict(kind="talk", uncut="-1")]
)
def test_a_number_that_cannot_work_stops(values):
    with pytest.raises(Problem, match="eggs: "):
        shotlist.check_edits(row(**values), "name")


def test_normal_settings_say_nothing(capsys):
    shotlist.check_edits(row(seconds="2", weight="1", max_speed="1.5", crop="0", **{"from": "0"}), "name")
    shotlist.check_edits(row(kind="talk", seconds="", weight="", uncut="3", remove="2-6.6"), "name")
    shotlist.check_edits(row(kind="photo", seconds="fill", crop="50"), "name")
    assert capsys.readouterr().out == ""


def test_a_new_episode_starts_without_notes(tmp_path, capsys):
    folder.new(tmp_path / "ep01")
    capsys.readouterr()
    shotlist.check_edits(folder.read_shots(tmp_path / "ep01"), "name")
    assert capsys.readouterr().out == ""


def test_removing_a_part_after_the_end_is_reported(tmp_path, make_clip):
    clip = make_clip(tmp_path / "a.mp4", 2, sound="sine=300:d=2,volume=4")
    assert (
        "the clip ends at 2.0s"
        in fit.fit(clip, 2, "talk", tmp_path / "out.mp4", {"remove": "60-70"}, media.Format(1080, 30))[1]
    )
