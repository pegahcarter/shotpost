import pytest

from raw2reel import montage
from raw2reel.errors import Problem
from raw2reel.project import folder


def test_an_unknown_kind_stops_instead_of_dropping_the_clip(project):
    project.shots(dict(shot="onions", kind="brol"))
    with pytest.raises(Problem, match='onions: kind is "brol"'):
        folder.read_shots(project.path)


def test_capitals_and_spaces_in_a_kind_do_not_matter(project):
    project.shots(dict(shot="intro", kind=" Talk "))
    assert folder.read_shots(project.path)[0]["kind"] == "talk"


def test_a_plan_checks_every_kind_before_it_starts(tmp_path):
    plan = tmp_path / "plan.csv"
    plan.write_text("file,seconds,kind\na.mp4,1,broll\nb.mp4,1,tlak\n")
    with pytest.raises(Problem, match='b.mp4: kind is "tlak"'):
        montage.montage(plan, tmp_path / "out")
    assert not (tmp_path / "out").exists()
