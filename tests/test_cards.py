import pytest

from shotpost import cards
from shotpost.errors import Problem
from shotpost.media import Format


def dark_pixels(picture):
    from PIL import Image

    with Image.open(picture) as img:
        assert img.size == (1080, 1920)
        return sum(n for n, (r, g, b, a) in img.getcolors(1 << 20) if a and (r, g, b) == (31, 42, 68))


def test_only_text_under_the_heading_gets_the_background(tmp_path):
    cards.card(tmp_path / "one.png", "A heading", "#C2410C", "#1F2A44", Format(1080, 30))
    cards.card(tmp_path / "two.png", "A heading | and more text", "#C2410C", "#1F2A44", Format(1080, 30))
    assert dark_pixels(tmp_path / "one.png") == 0
    assert dark_pixels(tmp_path / "two.png") > 1000


@pytest.mark.parametrize("seconds, frames", [("", 60), ("1", 30), ("9", 60)])
def test_a_card_covers_all_clips_of_its_shot_or_the_seconds_given(project, make_clip, seconds, frames):
    from shotpost.project import build

    make_clip(project.raw / "a.mp4")
    make_clip(project.raw / "b.mp4", color="blue")
    clips = ["a.mp4", "b.mp4"]
    project.shots(dict(name="eggs", kind="broll", seconds=2, card="Eggs", card_seconds=seconds, clips=clips))
    made = []
    real = build.make_cards
    build.make_cards = lambda *args: made.extend(real(*args)) or made
    try:
        project.build()
    finally:
        build.make_cards = real
    assert [(start, length) for _, start, length in made] == [(0, frames)]


def test_a_color_that_cannot_be_read_is_named():
    with pytest.raises(Problem, match='eggs: card_color "greenish"'):
        cards.check_color("greenish", "eggs")


def box(picture):
    from PIL import Image

    with Image.open(picture) as img:
        return img.getbbox()


def draw(path, text="A heading", **style):
    cards.card(path, text, "#C2410C", "#1F2A44", Format(1080, 30), **style)
    return path


def test_a_line_break_in_the_text_ends_a_line(tmp_path):
    one, two = box(draw(tmp_path / "one.png")), box(draw(tmp_path / "two.png", "A\nheading"))
    assert two[3] - two[1] > one[3] - one[1]
    assert two[2] - two[0] < one[2] - one[0]
