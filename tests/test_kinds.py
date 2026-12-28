import pytest

from shotpost import media, montage
from shotpost.errors import Problem
from shotpost.project import folder


def test_an_unknown_kind_stops_instead_of_dropping_the_clip(project):
    project.shots(dict(name="onions", kind="brol"))
    with pytest.raises(Problem, match='onions: kind is "brol"'):
        folder.read_shots(project.path)


def test_capitals_and_spaces_in_a_kind_do_not_matter(project):
    project.shots(dict(name="intro", kind=" Talk "))
    assert folder.read_shots(project.path)[0]["kind"] == "talk"


def test_a_plan_checks_every_kind_before_it_starts(tmp_path):
    plan = tmp_path / "plan.csv"
    plan.write_text("file,seconds,kind\na.mp4,1,broll\nb.mp4,1,tlak\n")
    with pytest.raises(Problem, match='b.mp4: kind is "tlak"'):
        montage.montage(plan, tmp_path / "out", media.Format(1080, 30))
    assert not (tmp_path / "out").exists()
