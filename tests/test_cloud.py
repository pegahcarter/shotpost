import shutil

import pytest

from shotpost.errors import Problem
from shotpost.project import cloud, importing

pytestmark = pytest.mark.skipif(not shutil.which("rclone"), reason="needs rclone")


@pytest.fixture
def folder(project, tmp_path, make_clip, monkeypatch):
    """A folder on this computer, which rclone reads like one in the cloud, and a project that uses it."""
    project.shots(
        dict(name="chop", kind="broll", seconds=1),
        dict(name="fry", kind="broll", seconds=1),
        cloud_folder=f"{(tmp_path / 'cloud').as_posix()}/{{project}}",
    )
    made = tmp_path / "cloud" / "ep01"
    make_clip(made / "raw" / "chop" / "IMG_1.mp4")
    make_clip(made / "raw" / "fry" / "IMG_2.mp4", color="blue")
    (made / "raw" / "notes.txt").write_text("not footage")
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("asked about a clip"))
    return made


def test_footage_comes_down_and_the_video_goes_up(project, folder):
    video = cloud.make(project.path)
    assert project.clips() == {"chop": ["01_chop_001.mp4"], "fry": ["02_fry_002.mp4"]}
    assert (folder / "finished" / "ep01.mp4").read_bytes() == video.read_bytes()
    assert not (project.path / "cache" / "footage").exists()


def test_only_new_footage_is_taken(project, folder, make_clip, capsys):
    cloud.make(project.path)
    first = (folder / "finished" / "ep01.mp4").read_bytes()
    cloud.make(project.path)
    assert "No new footage" in capsys.readouterr().out
    make_clip(folder / "raw" / "fry" / "IMG_3.mp4", color="green")
    cloud.make(project.path)
    assert "Downloading 1 files" in capsys.readouterr().out
    assert len(project.clips()["fry"]) == 2
    assert (folder / "finished" / "ep01.mp4").read_bytes() != first


def test_a_video_that_shotpost_did_not_upload_stays(project, folder):
    (folder / "finished").mkdir()
    (folder / "finished" / "ep01.mp4").write_text("edited by hand")
    with pytest.raises(Problem, match="is not the video that shotpost uploaded"):
        cloud.make(project.path)
    assert (folder / "finished" / "ep01.mp4").read_text() == "edited by hand"


def test_an_import_that_stops_is_finished_the_next_time(project, folder, make_clip, monkeypatch):
    make_clip(folder / "raw" / "IMG_0.mp4")

    def nobody(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", nobody)
    with pytest.raises(Problem, match="Nobody is here to say which shot .*IMG_0.mp4"):
        cloud.make(project.path)
    monkeypatch.setattr("builtins.input", lambda _: "s")
    cloud.make(project.path)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("asked again about a skipped clip"))
    cloud.make(project.path)
    assert {name: len(files) for name, files in project.clips().items()} == {"chop": 1, "fry": 1}


def test_a_missing_folder_or_setting_says_what_to_do(project, folder):
    shutil.rmtree(folder / "raw")
    with pytest.raises(Problem, match="finds no folder .*drive.file"):
        cloud.make(project.path)
    project.shots(dict(name="chop", kind="broll"))
    with pytest.raises(Problem, match="has no cloud_folder"):
        cloud.make(project.path)


def test_auto_asks_about_a_second_take(project, make_clip, tmp_path, monkeypatch):
    project.shots(dict(name="opening", kind="talk", script="How do you freeze eggs?"))
    takes = [make_clip(tmp_path / f"{n}.mp4", color=color, sound="sine") for n, color in ((1, "red"), (2, "blue"))]
    monkeypatch.setattr(importing.words, "transcribe", lambda *_: [(0, 1, "How do you freeze eggs?")])
    asked = []
    monkeypatch.setattr("builtins.input", lambda question: asked.append(question) or "s")
    importing.import_clips(project.path, takes, auto=True)
    assert len(asked) == 1 and project.clips() == {"opening": ["01_opening_001.mp4"]}
