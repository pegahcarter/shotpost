from shotpost import crop, media


def test_clips_with_the_same_name_each_get_a_file(tmp_path, make_clip):
    colors = {"a/IMG_1.mp4": "red", "b/IMG_1.mp4": "blue", "b/img_1.mov": "green"}
    for name, color in colors.items():
        make_clip(tmp_path / name, 0.3, color, size="320x180")
    crop.make_vertical([tmp_path / name for name in colors], "50", tmp_path / "out", media.Format(1080, 30))
    made = sorted((tmp_path / "out").iterdir())
    assert [p.name.lower() for p in made] == ["img_1.mp4", "img_1_2.mp4", "img_1_3.mp4"]
    assert len({p.read_bytes() for p in made}) == 3
