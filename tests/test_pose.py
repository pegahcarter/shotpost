import hashlib
import io

import pytest

from shotpost import person
from shotpost.errors import Problem


@pytest.fixture
def model(tmp_path, monkeypatch):
    """Where the pose model goes, with a small stand-in to download."""
    monkeypatch.setattr(person, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(person, "POSE_SHA256", hashlib.sha256(b"model").hexdigest())
    monkeypatch.setattr(person.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(b"model"))
    return tmp_path / "cache" / "pose_landmarker_full.task"


def test_a_damaged_model_is_downloaded_again(model):
    model.parent.mkdir(parents=True)
    model.write_bytes(b"mod")
    assert person.pose_model().read_bytes() == b"model"


def test_a_good_model_is_not_downloaded_again(model, monkeypatch):
    person.pose_model()
    monkeypatch.setattr(person.urllib.request, "urlopen", None)
    assert person.pose_model() == model


def test_a_missing_system_library_is_named(model, monkeypatch):
    vision = pytest.importorskip("mediapipe.tasks.python.vision")

    def fail(_):
        raise OSError("libEGL.so.1: cannot open shared object file")

    monkeypatch.setattr(vision.PoseLandmarker, "create_from_options", fail)

    with pytest.raises(Problem, match="libEGL.so.1.*apt install libegl1"):
        person.pose_finder()
