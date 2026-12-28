import pytest

from raw2reel.errors import Problem
from raw2reel.project import folder


@pytest.fixture
def write(project):
    project.shots(dict(shot="question", kind="talk", script="Can you freeze eggs?"))
    (project.path / "raw2reel.toml").write_text('post_text = "{question}\\n#eggs {other}"')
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
    for name in ("shots.csv", "raw2reel.toml"):
        assert (tmp_path / "ep02" / name).read_bytes() == (project.path / name).read_bytes()
    with pytest.raises(Problem, match="already exists"):
        folder.new(tmp_path / "ep02")
