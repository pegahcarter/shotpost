import pytest

from shotpost import files, shotlist
from shotpost.errors import Problem
from shotpost.project import folder


def test_a_file_saved_by_a_windows_editor_reads_the_same(project, tmp_path):
    text = '[[shot]]\nname = "onions"\nkind = "broll"\n'
    (project.path / "shotpost.toml").write_text(text, encoding="utf-8-sig")
    assert folder.read_shots(project.path) == [dict(name="onions", kind="broll", clips=[])]
    (tmp_path / "plan.csv").write_text("file,kind\na.mp4,broll\n", encoding="utf-8-sig")
    assert files.read_csv(tmp_path / "plan.csv") == [dict(file="a.mp4", kind="broll")]


@pytest.mark.parametrize(
    "text, message",
    [
        ("", "has no \\[\\[shot\\]\\]"),
        ("[shot]\nname = 'a'", "two brackets"),
        ("[[shot]]\nkind = 'talk'", "shot 1 needs a name"),
        ("[[shot]]\nname = 'a'\n[[shot]]\nname = 'a'", "two shots are called a"),
        ("[[shot]]\nname = 'a'\ncolour = 'red'", "a: colour is not something a shot has"),
        ("[[shot]]\nname = 'a'\nclips = 'a.mp4'", "a: clips has to look like"),
        ("[[shot]]\nname = 'a'\nseconds = [2]", "a: seconds has to be a number"),
        ("[[shot]]\nname = 'a'", 'a: kind is ""'),
    ],
)
def test_a_mistake_in_the_project_file_is_named(project, text, message):
    (project.path / "shotpost.toml").write_text(text)
    with pytest.raises(Problem, match=message):
        folder.read_shots(project.path)


@pytest.mark.parametrize(
    "text, pairs", [("2-6.6", [(2, 6.6)]), ("2..6.6", [(2, 6.6)]), (".5-1 3.25..4", [(0.5, 1), (3.25, 4)]), ("", [])]
)
def test_parts_to_remove(text, pairs):
    assert shotlist.removed(text) == pairs


@pytest.mark.parametrize("text", ["1.2.3-5", "6-2", "2 - 6", "Feb 6"])
def test_a_remove_value_that_makes_no_sense_stops(text):
    with pytest.raises(Problem, match="should look like"):
        shotlist.removed(text)
