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


def colors(picture):
    from PIL import Image

    with Image.open(picture) as img:
        return {(r, g, b) for _, (r, g, b, a) in img.getcolors(1 << 20) if a == 255}


def box(picture):
    from PIL import Image

    with Image.open(picture) as img:
        return img.getbbox()


def draw(path, text="A heading", **style):
    cards.card(path, text, "#C2410C", "#1F2A44", Format(1080, 30), **style)
    return path


def test_text_is_white_with_a_black_outline_unless_it_has_a_color(tmp_path):
    assert {(255, 255, 255), (0, 0, 0)} <= colors(draw(tmp_path / "plain.png"))
    own = colors(draw(tmp_path / "own.png", text_color="#00FF00"))
    assert (0, 255, 0) in own and not own & {(255, 255, 255), (0, 0, 0)}


def test_a_line_break_in_the_text_ends_a_line(tmp_path):
    one, two = box(draw(tmp_path / "one.png")), box(draw(tmp_path / "two.png", "A\nheading"))
    assert two[3] - two[1] > one[3] - one[1]
    assert two[2] - two[0] < one[2] - one[0]


@pytest.mark.parametrize("where", ["shot", "settings"])
def test_a_shot_or_the_settings_give_the_look_of_a_card(project, make_clip, where):
    make_clip(project.raw / "a.mp4")
    look = dict(card_text_color="#00FF00", card_size=100, card_top=400)
    shot = dict(name="eggs", kind="broll", seconds=1, card="Eggs", clips=["a.mp4"])
    project.shots(shot | (look if where == "shot" else {}), **(look if where == "settings" else {}))
    _, folder = project.build()
    picture = next(folder.glob("card_*.png"))
    assert (0, 255, 0) in colors(picture)
    assert box(picture)[1] == 400 - 14  # the box starts a little above the text


@pytest.mark.parametrize("name, value", [("card_text_color", "greenish"), ("card_size", 0), ("card_top", -1)])
def test_a_look_that_cannot_be_drawn_stops_the_build(project, make_clip, name, value):
    make_clip(project.raw / "a.mp4")
    project.shots(dict(name="eggs", kind="broll", card="Eggs", clips=["a.mp4"], **{name: value}))
    with pytest.raises(Problem, match=f"eggs: {name}"):
        project.build()
