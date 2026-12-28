"""Gets a computer ready to edit: checks the programs, downloads the models and gives agents the skill."""

import importlib.util
import pathlib
import shutil

from .errors import Problem
from .files import save
from .person import pose_finder, quiet
from .settings import Settings
from .system import how_to_install
from .words import speech_model

SKILL = pathlib.Path(__file__).parent / "skill" / "SKILL.md"
EXTRAS = {
    "speech": ("faster_whisper", "captions, and pauses cut out of speech"),
    "person": ("mediapipe", "crops that follow a person"),
    "beats": ("librosa", "cuts on the beat of a song"),
    "photos": ("pillow_heif", "iPhone photos"),
}


def installed(extra):
    return importlib.util.find_spec(EXTRAS[extra][0]) is not None


def give_skill(agents):
    """Put the skill where Claude Code looks for it, if this computer has a folder for that."""
    if agents.is_dir():
        target = agents / "skills" / "shotpost" / SKILL.name
        target.parent.mkdir(parents=True, exist_ok=True)
        save(target, SKILL.read_bytes())
        print(f"OK       the agent skill, in {target}")


def get_ready():
    """Print what is there and what isn't, and download the models. Raises a Problem if editing can't work."""
    lacking = []
    for program, needed in (("ffmpeg", True), ("rclone", False)):
        if shutil.which(program) and (program != "ffmpeg" or shutil.which("ffprobe")):
            print(f"OK       {program}")
        else:
            print(
                f"{'MISSING ' if needed else 'OPTIONAL'} {program}{'' if needed else ', for footage in a cloud folder'}"
            )
            print(f"         {how_to_install(program)}")
            lacking += [program] * needed
    for extra, (_, use) in EXTRAS.items():
        print(f"{'OK      ' if installed(extra) else 'LEFT OUT'} {extra}: {use}")
    if installed("person"):
        print("Checking the person finder. The first time, this downloads 9 MB")
        finder = pose_finder()
        with quiet():
            finder.close()
    if installed("speech"):
        name = Settings().speech_model
        print(f"Checking the speech model {name}. The first time, this downloads about half a gigabyte")
        speech_model(name)
    give_skill(pathlib.Path.home() / ".claude")
    if lacking:
        raise Problem(f"Install {' and '.join(lacking)}, and run shotpost setup again")
    print("Ready. Start with: shotpost new NAME")
