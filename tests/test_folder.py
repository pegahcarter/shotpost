import pytest

from shotpost import settings
from shotpost.errors import Problem
from shotpost.project import folder


@pytest.fixture
def write(project):
    question = dict(name="question", kind="talk", script="Can you freeze eggs?", clips=["a.mp4"])
    project.shots(question, post_text="{question}\n#eggs {other}")
    return lambda replace=False: folder.write_post(project.path, replace)


def test_changed_post_text_is_kept_until_you_ask(project, write):
    text = project.path / "post.txt"
    write()
    write()  # the same text again is fine
    assert text.read_text() == "Can you freeze eggs?\n#eggs {other}\n"
    text.write_text("mine")
    with pytest.raises(Problem, match="may have your changes"):
        write()
    assert text.read_text() == "mine"
    write(replace=True)
    assert text.read_text() == "Can you freeze eggs?\n#eggs {other}\n"


def test_a_new_project_can_copy_another(project, write, tmp_path):
    folder.new(tmp_path / "ep02", like=project.path)
    [shot], [copy] = folder.read_shots(project.path), folder.read_shots(tmp_path / "ep02")
    assert copy == {**shot, "clips": []}
    assert settings.load(tmp_path / "ep02") == settings.load(project.path)
    with pytest.raises(Problem, match="already exists"):
        folder.new(tmp_path / "ep02")
