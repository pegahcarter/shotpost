import pytest

from shotpost.errors import Problem
from shotpost.project import cover


@pytest.fixture
def project(project, make_clip):
    make_clip(project.raw / "a.mp4", 2, "red")
    make_clip(project.raw / "b.mp4", 2, "blue")
    project.plan = lambda **settings: project.shots(
        dict(name="a", kind="broll", seconds=1, card="First card", clips=["a.mp4"]),
        dict(name="b", kind="broll", seconds=1, clips=["b.mp4"]),
        **settings,
    )
    return project


def colors(path):
    """(the color of the bottom right corner, how much of the picture is the heading's color)"""
    from PIL import Image

    with Image.open(path) as img:
        assert img.size == (1080, 1920)
        heading = sum(
            abs(r - 0) + abs(g - 255) + abs(b - 0) < 90 for r, g, b in img.resize((108, 192)).get_flattened_data()
        )
        return img.getpixel((1070, 1910)), heading


def test_a_sheet_of_frames_comes_before_one_is_chosen(project):
    from PIL import Image

    project.plan()
    out = cover.cover(project.path)
    assert out.name == "cover_choices.jpg"
    with Image.open(out) as sheet:
        first, last = sheet.getpixel((200, 400)), sheet.getpixel((sheet.width - 50, sheet.height - 50))
    assert first[0] > 200 and last[2] > 200


@pytest.mark.parametrize("at, shows", [(0, 0), (0.97, 0), (1, 2), (1.9, 2)])
def test_the_cover_is_the_chosen_frame_with_the_title(project, at, shows):
    project.plan(cover_at=at, cover_title="Eggs", card_color="#00FF00")
    corner, heading = colors(cover.cover(project.path))
    assert corner[shows] > 200 and heading > 100


def test_choosing_a_cover_does_not_build_again(project, capsys):
    project.plan()
    cover.cover(project.path)
    capsys.readouterr()
    project.plan(cover_at=1)
    cover.cover(project.path)
    assert "Total" not in capsys.readouterr().out


def test_a_time_after_the_end_is_named(project):
    project.plan(cover_at=9)
    with pytest.raises(Problem, match="Its clips end at 2.0s"):
        cover.cover(project.path)
