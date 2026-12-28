import pytest

from shotpost.errors import Problem


@pytest.mark.parametrize("kind", ["talk", "voice"])
def test_a_silent_clip_used_for_speech_is_named(project, make_clip, kind):
    make_clip(project.raw / "mute.mp4")
    project.shots(dict(name="intro", kind=kind, clips=["mute.mp4"]))
    with pytest.raises(Problem, match="mute.mp4 has no sound"):
        project.build()
