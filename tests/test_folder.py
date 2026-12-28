import pytest

from shotpost import settings
from shotpost.errors import Problem
from shotpost.project import folder


def test_a_new_project_can_copy_another(project, tmp_path):
    project.shots(dict(name="question", kind="talk", script="Freeze eggs?", clips=["a.mp4"]), hashtags="#eggs")
    folder.new(tmp_path / "ep02", like=project.path)
    [shot], [copy] = folder.read_shots(project.path), folder.read_shots(tmp_path / "ep02")
    assert copy == {**shot, "clips": []}
    assert settings.load(tmp_path / "ep02") == settings.load(project.path)
    with pytest.raises(Problem, match="already exists"):
        folder.new(tmp_path / "ep02")
