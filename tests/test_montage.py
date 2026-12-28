import pytest

from shotpost import cli, media, montage, sound


@pytest.fixture
def run(tmp_path, monkeypatch):
    def main(*args):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr("sys.argv", ["shotpost", *args])
        cli.main()

    return main


def test_an_apostrophe_or_colon_in_a_clip_name(tmp_path, make_clip, run):
    names = ["mom's clip.mp4", "12:30.mp4"]
    for name in names:
        make_clip(tmp_path / name, 1)
    (tmp_path / "plan.csv").write_text("file,seconds,kind\n" + "".join(f"{n},0.5,broll\n" for n in names))
    run("fit", "plan.csv")
    assert media.duration(tmp_path / "fitted" / "preview.mp4") == pytest.approx(1, abs=0.05)


def test_a_short_song_plays_again_to_the_end(tmp_path, make_clip):
    make_clip(tmp_path / "a.mp4", 4, sound="anullsrc")
    song = make_clip(tmp_path / "song.mp4", 1, sound="sine=440:d=1,volume=4")
    out = tmp_path / "joined.mp4"
    montage.join([tmp_path / "a.mp4"], song, out)
    assert media.duration(out) == pytest.approx(4, abs=0.05)
    assert not sound.pauses(out, 0.5)


def test_a_clip_named_like_a_web_address(tmp_path, make_clip, run):
    make_clip(tmp_path / "12:30.mp4", 0.3, size="320x180")
    run("vertical", "12:30.mp4", "--crop", "50")
    assert (tmp_path / "vertical" / "12:30.mp4").exists()
