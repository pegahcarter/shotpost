"""The files of a project folder: shots.csv, takes.csv and post.txt."""

import shutil

from .. import settings
from ..errors import Problem
from ..files import read_csv, save, write_csv
from ..shotlist import EDITS, check_kinds

KINDS = "talk", "broll", "voice", "photo"
COLUMNS = "shot", "kind", "weight", "script", "seconds", *EDITS, "card", "card_color", "card_seconds"
NOTES = "---"  # in post.txt: what follows this line is for you and is never posted
SHOTS = [
    dict(shot="opening", kind="talk", script="Say in one line what the video is about.", card="Your title"),
    dict(shot="voiceover", kind="voice", script="What you say over the clips that follow."),
    dict(shot="step1", kind="broll", weight=1),
    dict(shot="step2", kind="broll", weight=1),
    dict(shot="step3", kind="broll", weight=2),
    dict(shot="photo", kind="photo"),
    dict(shot="closing", kind="talk", script="End with the one thing to remember."),
]


def new(project, like=None):
    """Write a shot list to edit, or a copy of another project's."""
    path = project / "shots.csv"
    if path.exists():
        raise Problem(f"{path} already exists")
    if like:
        read_shots(like)
    project.mkdir(parents=True, exist_ok=True)
    if like:
        shutil.copy2(like / path.name, path)
        if (like / settings.FILE).exists():
            shutil.copy2(like / settings.FILE, project / settings.FILE)
    else:
        write_csv(path, COLUMNS, [[shot.get(column, "") for column in COLUMNS] for shot in SHOTS])
    print(f"Wrote {path}. Open it and change the shots and what is said in them.")


def read_shots(project):
    path = project / "shots.csv"
    if not path.exists():
        raise Problem(f"{path} is missing. Run: raw2reel new {project}")
    return check_kinds(read_csv(path), "shot", KINDS)


def read_takes(project):
    """[(shot, file in raw)] from the imports so far."""
    path = project / "takes.csv"
    return [(t["shot"], t["file"]) for t in read_csv(path)] if path.exists() else []


def write_takes(project, takes):
    write_csv(project / "takes.csv", ["shot", "file"], takes)


def write_post(project, replace=False):
    """Write post.txt from the post_text setting and the scripts of the shots it names."""
    template = settings.load(project).post_text
    if not template:
        raise Problem(
            f'set post_text in {project / settings.FILE} first, such as post_text = "{{opening}} #cooking", '
            f"or write {project / 'post.txt'} yourself"
        )
    text = template
    for shot in read_shots(project):
        text = text.replace(f"{{{shot['shot']}}}", shot.get("script") or "")
    path, text = project / "post.txt", text.strip() + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != text and not replace:
        raise Problem(
            f"{path} is different from what shots.csv gives, so it may have your changes and stays as it is. "
            "Add --replace to write it again"
        )
    save(path, text.encode())
    print(text)
