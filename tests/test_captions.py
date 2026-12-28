from shotpost import captions


def written(tmp_path, lines):
    captions.write_srt(tmp_path / "c.srt", captions.spread(lines))
    return [block.split("\n")[1:3] for block in (tmp_path / "c.srt").read_text().split("\n\n") if block.strip()]


def test_normal_captions_keep_their_times(tmp_path):
    assert written(tmp_path, [(1, 2.5, "one"), (2.5, 4, "two")]) == [
        ["00:00:01,000 --> 00:00:02,500", "one"],
        ["00:00:02,500 --> 00:00:04,000", "two"],
    ]


def test_captions_that_start_together_are_shown_one_after_the_other(tmp_path):
    assert written(tmp_path, [(1, 2, "b first"), (1, 3, "a second")]) == [
        ["00:00:01,000 --> 00:00:01,400", "b first"],
        ["00:00:01,400 --> 00:00:03,000", "a second"],
    ]


def test_a_very_short_caption_stays_long_enough_and_none_is_fine(tmp_path):
    assert written(tmp_path, [(1, 1.1, "hi")]) == [["00:00:01,000 --> 00:00:01,400", "hi"]]
    assert written(tmp_path, []) == []
