from shotpost.project import build, folder, importing


def test_import_names_the_files_it_cannot_read(tmp_path, make_clip, capsys):
    make_clip(tmp_path / "shoot" / "a.mp4")
    (tmp_path / "shoot" / "b.mkv").write_bytes(b"")
    assert [p.name for p in importing.gather([tmp_path / "shoot"], tmp_path)] == ["a.mp4"]
    assert "NOT USED b.mkv" in capsys.readouterr().out


def test_build_names_every_clip_it_leaves_out(project, make_clip, capsys):
    for name in "abcd":
        make_clip(project.raw / f"{name}.mp4", sound="sine=300:d=2")
    project.takes(("onions", "a.mp4"), ("renamed", "b.mp4"), ("line1", "c.mp4"), ("line2", "d.mp4"))
    project.shots(
        *(
            dict(shot=s, kind=k)
            for s, k in (("onions", "broll"), ("line1", "voice"), ("line2", "voice"), ("line3", "voice"))
        )
    )
    build.check(project.path, folder.read_shots(project.path), None, None, None)
    out = capsys.readouterr().out
    assert "b.mp4 was imported for renamed" in out
    assert "only one voiceover is used, line1; leaving out line2" in out
    assert "no clip for line3" in out
