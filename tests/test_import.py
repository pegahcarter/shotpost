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

    project.shots(dict(shot="onions", kind="broll"), dict(shot="closing", kind="talk"))
    return answers


def test_a_second_import_adds_to_the_first(project, answer, make_clip, tmp_path):
    a, b = make_clip(tmp_path / "a.mp4"), make_clip(tmp_path / "b.mp4", color="blue")
    answer("1")(a)
    answer("1")(b)
    takes = project.read_takes()
    assert [shot for shot, _ in takes] == ["onions", "onions"]
    assert [(project.raw / file).read_bytes() for _, file in takes] == [a.read_bytes(), b.read_bytes()]


def test_stopping_halfway_keeps_the_answers_and_the_next_run_skips_them(project, answer, make_clip, tmp_path):
    for color in ("red", "green", "blue"):
        make_clip(tmp_path / "shoot" / f"{color}.mp4", color=color)
    with pytest.raises(KeyboardInterrupt):
        answer("1", "1")(tmp_path / "shoot")
    assert len(project.read_takes()) == 2
    answer("1")(tmp_path / "shoot")
    assert len(project.read_takes()) == 3


def test_a_new_talking_take_replaces_the_old_one_and_says_so(project, answer, make_clip, tmp_path, capsys):
    answer("2")(make_clip(tmp_path / "a.mp4"))
    old = project.read_takes()[0][1]
    answer("2")(make_clip(tmp_path / "b.mp4", color="blue"))
    assert len(project.read_takes()) == 1 and project.read_takes()[0][1] != old
    assert f"takes the place of {old}" in capsys.readouterr().out
    assert (project.raw / old).exists()


def test_replace_starts_over(project, answer, make_clip, tmp_path):
    clip = make_clip(tmp_path / "a.mp4")
    answer("1")(clip)
    answer("2")(clip, replace=True)
    assert [shot for shot, _ in project.read_takes()] == ["closing"]


def test_a_named_shot_is_not_asked_about(project, answer, make_clip, tmp_path):
    clips = make_clip(tmp_path / "a.mp4"), make_clip(tmp_path / "b.mp4", color="blue")
    importing.import_clips(project.path, clips, shot="onions")
    assert [shot for shot, _ in project.read_takes()] == ["onions", "onions"]


@pytest.mark.parametrize("shot, message", [("carrots", "not in shots.csv"), ("closing", "takes one clip")])
def test_a_named_shot_has_to_fit_the_clips(answer, project, make_clip, tmp_path, shot, message):
    clips = make_clip(tmp_path / "a.mp4"), make_clip(tmp_path / "b.mp4")
    with pytest.raises(Problem, match=message):
        importing.import_clips(project.path, clips, shot=shot)
    assert project.read_takes() == []
