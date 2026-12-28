"""The files of a project folder that you edit: shotpost.toml and post.txt."""

import tomlkit

from .. import settings
from ..errors import Problem
from ..files import save
from ..shotlist import EDITS, check_kinds

KINDS = "talk", "broll", "voice", "photo"
KEYS = "name", "kind", "script", "seconds", "weight", *EDITS, "card", "card_color", "card_seconds", "clips"
NOTES = "---"  # in post.txt: what follows this line is for you and is never posted
NEW = """\
# Settings for the whole video. Take the # away from a line to use it.
# music = "song.mp3"
# on_beat = 2            # end shots on the main beats of the song
# post_text = "{opening} #hashtag"

# The shots, in the order of the video. "shotpost import" fills in their clips.

[[shot]]
name = "opening"
kind = "talk"            # someone speaks on camera
script = "Say in one line what the video is about."
card = "Your title"

[[shot]]
name = "voiceover"
kind = "voice"           # heard over the broll shots that follow
script = "What you say over the clips that follow."

[[shot]]
name = "step1"
kind = "broll"           # shown without its sound

[[shot]]
name = "step2"
kind = "broll"
weight = 2               # shown twice as long as step1

[[shot]]
name = "photo"
kind = "photo"

[[shot]]
name = "closing"
kind = "talk"
script = "End with the one thing to remember."
"""


def new(project, like=None):
    """Write a project file to edit, or a copy of another project's without its clips."""
    path = project / settings.FILE
    if path.exists():
        raise Problem(f"{path} already exists")
    text = NEW
    if like:
        read_shots(like)
        doc = tomlkit.parse((like / settings.FILE).read_text(encoding="utf-8-sig"))
        for shot in doc[settings.SHOTS]:
            shot.pop("clips", None)
        text = tomlkit.dumps(doc)
    project.mkdir(parents=True, exist_ok=True)
    save(path, text.encode())
    print(f"Wrote {path}. Open it and change the shots and what is said in them.")


def read_shots(project):
    """One dict per shot, in order: its clips as a list of files in raw, and everything else as text."""
    path = project / settings.FILE
    shots = settings.read(path).get(settings.SHOTS) if path.exists() else None
    if not shots:
        raise Problem(f"{path} is missing or has no [[shot]]. Run: shotpost new {project}")
    if not isinstance(shots, list) or not all(isinstance(shot, dict) for shot in shots):
        raise Problem(f"{path}: each shot has to start with [[shot]], with two brackets on each side")
    names = [str(shot.get("name") or "") for shot in shots]
    for name, shot in zip(names, shots):
        if not name:
            raise Problem(f"{path}: shot {names.index(name) + 1} needs a name")
        if names.count(name) > 1:
            raise Problem(f"{path}: two shots are called {name}")
        clips = shot.setdefault("clips", [])
        if not isinstance(clips, list) or not all(isinstance(clip, str) for clip in clips):
            raise Problem(f'{name}: clips has to look like ["one.mp4", "two.mp4"]')
        for key, value in shot.items():
            if key not in KEYS:
                raise Problem(f"{name}: {key} is not something a shot has. It can have {', '.join(KEYS)}")
            if key != "clips" and not isinstance(value, str | int | float):
                raise Problem(f"{name}: {key} has to be a number, or text in quotes")
    rows = [{key: value if key == "clips" else str(value) for key, value in shot.items()} for shot in shots]
    return check_kinds([{"kind": "", **row} for row in rows], "name", KINDS)


def write_clips(project, clips):
    """Save which clips each shot has, {shot: [file in raw]}, and leave the rest of the project file as it is."""
    path = project / settings.FILE
    doc = tomlkit.parse(path.read_text(encoding="utf-8-sig"))
    for shot in doc[settings.SHOTS]:
        files = tomlkit.array()
        files.extend(clips.get(str(shot["name"]), []))
        if files:
            shot["clips"] = files.multiline(len(files) > 2)
        else:
            shot.pop("clips", None)
    save(path, tomlkit.dumps(doc).encode())


def write_post(project, replace=False):
    """Write post.txt from the post_text setting and the scripts of the shots it names."""
    file, template = project / settings.FILE, settings.load(project).post_text
    if not template:
        raise Problem(
            f'set post_text in {file} first, such as post_text = "{{opening}} #cooking", '
            f"or write {project / 'post.txt'} yourself"
        )
    text = template
    for shot in read_shots(project):
        text = text.replace(f"{{{shot['name']}}}", shot.get("script") or "")
    path, text = project / "post.txt", text.strip() + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != text and not replace:
        raise Problem(
            f"{path} is different from what {file.name} gives, so it may have your changes and stays as it is. "
            "Add --replace to write it again"
        )
    save(path, text.encode())
    print(text)
