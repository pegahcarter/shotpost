import pytest

from shotpost import settings
from shotpost.errors import Problem


def test_a_project_without_a_file_uses_the_defaults_then_its_folders_then_its_own(tmp_path):
    project = tmp_path / "ep01"
    project.mkdir()
    assert settings.load(project) == settings.Settings()
    (tmp_path / "shotpost.toml").write_text('card_color = "red"')
    assert settings.load(project).card_color == "red"
    (project / "shotpost.toml").write_text("clips_at_once = 1")
    assert settings.load(project) == settings.Settings(card_color="red", clips_at_once=1)


@pytest.mark.parametrize(
    "text, message",
    [
        ("colour = 'red'", "colour is not a setting"),
        ("clips_at_once = 'two'", "has to be a whole number"),
        ("clips_at_once = 0", "1 or more"),
        ("on_beat = 2", "needs music"),
        ("orientation = 'wide'", "orientation has to be one of vertical, horizontal"),
        ("resolution = '8k'", "resolution has to be one of 720p, 1080p, 1440p, 4k"),
        ("fps = 29", "fps has to be one of 24, 25, 30, 50, 60"),
        ("language = 'es'", "knows only English"),
        ("language = ", "shotpost.toml"),
    ],
)
def test_a_wrong_setting_is_named(tmp_path, text, message):
    (tmp_path / "shotpost.toml").write_text(text)
    with pytest.raises(Problem, match=message):
        settings.load(tmp_path)


def test_a_song_is_found_from_the_file_that_names_it(tmp_path):
    project = tmp_path / "ep01"
    project.mkdir()
    (tmp_path / "shotpost.toml").write_text('music = "songs/a.mp3"\non_beat = 2')
    assert settings.load(project).music == str(tmp_path / "songs" / "a.mp3")
