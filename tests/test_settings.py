import pytest

from raw2reel import settings
from raw2reel.errors import Problem


def test_a_project_without_a_file_uses_the_defaults_and_else_its_own_or_its_folders(tmp_path):
    project = tmp_path / "ep01"
    project.mkdir()
    assert settings.load(project) == settings.Settings()
    (tmp_path / "raw2reel.toml").write_text('card_color = "red"')
    assert settings.load(project).card_color == "red"
    (project / "raw2reel.toml").write_text("clips_at_once = 1")
    assert settings.load(project) == settings.Settings(clips_at_once=1)


@pytest.mark.parametrize(
    "text, message",
    [
        ("colour = 'red'", "colour is not a setting"),
        ("clips_at_once = 'two'", "has to be a whole number"),
        ("clips_at_once = 0", "1 or more"),
        ("language = 'es'", "knows only English"),
        ("language = ", "raw2reel.toml"),
    ],
)
def test_a_wrong_setting_is_named(tmp_path, text, message):
    (tmp_path / "raw2reel.toml").write_text(text)
    with pytest.raises(Problem, match=message):
        settings.load(tmp_path)
