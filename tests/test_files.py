import pytest

from raw2reel import shotlist
from raw2reel.errors import Problem
from raw2reel.project import folder


def test_a_file_saved_by_excel_reads_the_same(project):
    (project.path / "shots.csv").write_text("shot,kind\nonions,broll\n", encoding="utf-8-sig")
    (project.path / "takes.csv").write_text("shot,file\nonions,a.mp4\n", encoding="utf-8-sig")
    assert folder.read_shots(project.path) == [dict(shot="onions", kind="broll")]
    assert folder.read_takes(project.path) == [("onions", "a.mp4")]


@pytest.mark.parametrize(
    "text, pairs", [("2-6.6", [(2, 6.6)]), ("2..6.6", [(2, 6.6)]), (".5-1 3.25..4", [(0.5, 1), (3.25, 4)]), ("", [])]
)
def test_parts_to_remove(text, pairs):
    assert shotlist.removed(text) == pairs


@pytest.mark.parametrize("text", ["1.2.3-5", "6-2", "2 - 6", "Feb 6"])
def test_a_remove_value_that_makes_no_sense_stops(text):
    with pytest.raises(Problem, match="should look like"):
        shotlist.removed(text)
