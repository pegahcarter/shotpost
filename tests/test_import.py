import pytest

from shotpost.errors import Problem
from shotpost.project import importing


@pytest.fixture
def answer(project, monkeypatch):
    """answer("1", "s")(sources): run an import that gives these answers; running out of them is Ctrl-C."""

    def answers(*given):
        left = iter(given)

        def reply(_):
            try:
                return next(left)
            except StopIteration:
                raise KeyboardInterrupt

        def run(*sources, replace=False):
            monkeypatch.setattr("builtins.input", reply)
            importing.import_clips(project.path, sources, replace=replace)

        return run

    project.shots(dict(name="onions", kind="broll"), dict(name="closing", kind="talk"))
    return answers


def test_a_second_import_adds_to_the_first(project, answer, make_clip, tmp_path):
    a, b = make_clip(tmp_path / "a.mp4"), make_clip(tmp_path / "b.mp4", color="blue")
    answer("1")(a)
    answer("1")(b)
    assert list(project.clips()) == ["onions"]
    assert [(project.raw / file).read_bytes() for file in project.clips()["onions"]] == [a.read_bytes(), b.read_bytes()]


def test_stopping_halfway_keeps_the_answers_and_the_next_run_skips_them(project, answer, make_clip, tmp_path):
    for color in ("red", "green", "blue"):
        make_clip(tmp_path / "shoot" / f"{color}.mp4", color=color)
    with pytest.raises(KeyboardInterrupt):
        answer("1", "1")(tmp_path / "shoot")
    assert len(project.clips()["onions"]) == 2
    answer("1")(tmp_path / "shoot")
    assert len(project.clips()["onions"]) == 3


def test_a_new_talking_take_replaces_the_old_one_and_says_so(project, answer, make_clip, tmp_path, capsys):
    answer("2")(make_clip(tmp_path / "a.mp4"))
    [old] = project.clips()["closing"]
    answer("2")(make_clip(tmp_path / "b.mp4", color="blue"))
    [now] = project.clips()["closing"]
    assert now != old
    assert f"takes the place of {old}" in capsys.readouterr().out
    assert (project.raw / old).exists()


def test_replace_starts_over(project, answer, make_clip, tmp_path):
    clip = make_clip(tmp_path / "a.mp4")
    answer("1")(clip)
    answer("2")(clip, replace=True)
    assert list(project.clips()) == ["closing"]


def test_a_named_shot_is_not_asked_about(project, answer, make_clip, tmp_path):
    clips = make_clip(tmp_path / "a.mp4"), make_clip(tmp_path / "b.mp4", color="blue")
    importing.import_clips(project.path, clips, shot="onions")
    assert len(project.clips()["onions"]) == 2


@pytest.mark.parametrize("shot, message", [("carrots", "not in shotpost.toml"), ("closing", "takes one clip")])
def test_a_named_shot_has_to_fit_the_clips(answer, project, make_clip, tmp_path, shot, message):
    clips = make_clip(tmp_path / "a.mp4"), make_clip(tmp_path / "b.mp4")
    with pytest.raises(Problem, match=message):
        importing.import_clips(project.path, clips, shot=shot)
    assert project.clips() == {}


def test_an_import_keeps_the_rest_of_the_project_file(project, make_clip, tmp_path):
    file = project.path / "shotpost.toml"
    file.write_text('# mine\ncard_color = "red" # and this\n\n[[shot]]\nname = "eggs" # soft\nkind = "broll"\n')
    importing.import_clips(project.path, [make_clip(tmp_path / "a.mp4")], shot="eggs")
    assert file.read_text() == (
        '# mine\ncard_color = "red" # and this\n\n[[shot]]\nname = "eggs" # soft\nkind = "broll"\n'
        'clips = ["01_eggs_001.mp4"]\n'
    )
