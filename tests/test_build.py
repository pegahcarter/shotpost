import pathlib
import xml.etree.ElementTree as ET

import pytest

from shotpost import cache
from shotpost import media as ff
from shotpost.errors import Problem
from shotpost.project import build, versions


@pytest.fixture
def built(project, make_clip):
    make_clip(project.raw / "a.mp4")
    make_clip(project.raw / "b.mp4", color="blue")
    project.shots(
        dict(name="onions", kind="broll", seconds=1, clips=["a.mp4"]),
        dict(name="eggs", kind="broll", seconds=1, clips=["b.mp4"]),
    )
    project.build()
    return project


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file() and "cache" not in p.parts}


def media(project):
    """The files a Kdenlive project uses, captions included. It names them from its own folder."""
    names = [p.text for p in ET.parse(project).iter("property") if p.get("name") in ("resource", "av.filename")]
    assert not any(pathlib.Path(name).is_absolute() for name in names)
    return [project.parent / name for name in names if name != "black"]


def test_the_project_plays_clips_that_exist(built):
    paths = media(built.path / "ep01.kdenlive")
    assert len(set(paths)) == 3 and all(p.is_file() for p in paths)


@pytest.mark.parametrize(
    "row, options, message",
    [
        (dict(max_speed="fast"), {}, 'eggs: max_speed "fast"'),
        (dict(remove="6-2"), {}, 'eggs: remove "6-2"'),
        (dict(seconds="long"), {}, 'eggs: seconds "long"'),
        ({}, dict(music="missing.mp3"), "missing.mp3 does not exist"),
    ],
)
def test_a_wrong_setting_stops_before_anything_changes(built, row, options, message):
    built.shots(
        dict(name="onions", kind="broll", seconds=1), {"name": "eggs", "kind": "broll", "seconds": 1, **row}, **options
    )
    before = files(built.path)
    with pytest.raises(Problem, match=message):
        built.build()
    assert files(built.path) == before


def test_a_build_that_fails_halfway_leaves_the_last_one(built, monkeypatch):
    before = files(built.path / "build")
    built.shots(dict(name="onions", kind="broll", seconds=0.5))
    monkeypatch.setattr(build, "write_project", lambda *_: ff.run("ffmpeg", "-no_such_option"))
    with pytest.raises(Problem):
        built.build()
    assert files(built.path / "build") == before
    monkeypatch.undo()
    built.build()
    assert set(media(built.path / "ep01.kdenlive")) == {
        built.path / "build" / name for name in ("01_onions.mp4", "captions.srt")
    }
    assert not list(built.path.glob("build.*"))


def test_a_moved_project_still_finds_its_clips(built, tmp_path):
    moved = built.path.rename(tmp_path / "elsewhere")
    assert all(p.is_file() for p in media(moved / "ep01.kdenlive"))


def test_a_renamed_project_folder_keeps_its_changed_project_and_clips(built, tmp_path):
    built.path = built.path.rename(tmp_path / "ep02")
    file = built.path / "ep01.kdenlive"
    assert versions.next_version(built.path) == (file, built.path / "build")
    file.write_text(file.read_text() + "<!-- edited -->")
    before = files(built.path / "build")
    built.shots(dict(name="onions", kind="broll", seconds=0.5))
    built.build()
    assert files(built.path / "build") == before
    assert (built.path / "ep02-2.kdenlive").exists()


def test_a_project_changed_in_kdenlive_is_left_alone(built, capsys):
    file = built.path / "ep01.kdenlive"
    file.write_text(file.read_text() + "<!-- edited -->")
    before = files(built.path / "build"), file.read_bytes()
    built.shots(dict(name="onions", kind="broll", seconds=0.5))
    built.build()
    built.build()
    assert (files(built.path / "build"), file.read_bytes()) == before
    assert "stay as they are" in capsys.readouterr().out
    assert all(p.parent.name == "build-2" for p in media(built.path / "ep01-2.kdenlive"))
    assert not (built.path / "ep01-3.kdenlive").exists()


def test_building_again_replaces_a_project_nobody_changed(built):
    built.build()
    assert [p.name for p in built.path.glob("*.kdenlive")] == ["ep01.kdenlive"]


def test_a_build_stopped_between_its_renames_is_put_back(built):
    (built.path / "build").rename(built.path / "build.old")
    assert versions.next_version(built.path) == (built.path / "ep01.kdenlive", built.path / "build")
    assert (built.path / "build" / "01_onions.mp4").exists()


def test_a_clip_missing_from_the_cache_is_made_again(built):
    for clip in (built.path / "cache").glob("*.mp4"):
        clip.unlink()
    built.build()
    assert len(list((built.path / "cache").glob("*.mp4"))) == 2


def test_heard_words_are_kept_without_a_clip(tmp_path):
    kept = cache.Kept(tmp_path)
    kept.get(lambda _: ["word"], "x", makes_clip=False)
    assert kept.get(lambda _: 1 / 0, "x", makes_clip=False)[0] == ["word"]
