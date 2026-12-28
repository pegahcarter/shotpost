import pytest

from raw2reel import fit, media, person


@pytest.fixture
def followed(monkeypatch):
    """The clips the person finder was asked about; it always puts the person at the left edge."""
    asked = []
    monkeypatch.setattr(person, "follow", lambda path: asked.append(path) or [(0.0, 0.0)])
    return asked


@pytest.mark.parametrize(
    "size, cropped",
    [
        ("320x180", True),
        ("240x240", True),
        ("240x320", True),
        ("180x320", False),
        ("182x320", False),
        ("160x320", False),
    ],
)
def test_every_clip_wider_than_9_16_follows_the_person(tmp_path, make_clip, followed, size, cropped):
    clip, out = make_clip(tmp_path / "a.mp4", 0.3, size=size), tmp_path / "out.mp4"
    fit.fit(clip, 0.2, "broll", out, {})
    assert bool(followed) == cropped
    assert media.shape(out) == (media.W, media.H)


@pytest.mark.parametrize("size, noted", [("240x320", False), ("180x320", True)])
def test_a_crop_that_does_nothing_is_reported(tmp_path, make_clip, size, noted):
    clip = make_clip(tmp_path / "a.mp4", 0.3, size=size)
    _, note = fit.fit(clip, 0.2, "broll", tmp_path / "out.mp4", {"crop": "10"})
    assert ("crop has no effect" in note) == noted
