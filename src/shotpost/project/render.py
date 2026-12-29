"""Makes a project's finished video, without Kdenlive."""

import json

from .. import settings
from ..cache import Kept
from ..compose import compose, parts
from ..errors import Problem
from .build import TIMELINE, build, made_from
from .folder import read_shots
from .versions import next_version

RECORD = "video.json"  # in cache/rendered: the size and time of the video that render wrote


def mark(video):
    info = video.stat()
    return [video.name, info.st_size, info.st_mtime_ns]


def rendered(project):
    """The project's finished video, if it is still as render wrote it."""
    record = project / "cache" / "rendered" / RECORD
    noted = json.loads(record.read_text("utf-8")) if record.exists() else [""]
    video = project / noted[0]
    if not video.is_file() or mark(video) != noted:
        raise Problem(f"{project} has no video that render made. Run: shotpost render {project}, or name the video")
    return video


def current(project):
    """(Kdenlive file, its build folder) made from the project as it is now. Builds first if anything changed."""
    file, folder = next_version(project)
    if not folder.exists() and folder.name != "build":
        raise Problem(
            "The last build may have changes made in Kdenlive, and render would leave them out. Export the video from "
            f"Kdenlive, or run: shotpost build {project}, which starts {file.name} without those changes"
        )
    timeline = folder / TIMELINE
    now = made_from(project, read_shots(project), settings.load(project))
    if not timeline.exists() or json.loads(timeline.read_text("utf-8"))["made_from"] != now:
        file, folder = build(project)
    return file, folder


def render(project, out=None):
    """Write the finished video, by default PROJECT.mp4 in the project. Returns its path."""
    file, folder = current(project)
    options, timeline = settings.load(project), json.loads((folder / TIMELINE).read_text("utf-8"))
    kept = Kept(project / "cache" / "rendered")
    record = kept.folder / RECORD
    if not out:
        out = file.with_suffix(".mp4")
        if out.exists() and (not record.exists() or json.loads(record.read_text("utf-8")) != mark(out)):
            raise Problem(
                f"{out} is not a video that render made, so it stays. Move it, or name another file with --out"
            )
    tracks = {
        name: [(folder / clip, start, frames) for clip, start, frames in clips]
        for name, clips in timeline["tracks"].items()
    }
    made = parts(
        tracks.pop("Video"),
        tracks.pop("Cards"),
        timeline["captions"],
        timeline["frames"],
        options.format,
        timeline["fades"],
    )
    sounds = [clip for track in tracks.values() for clip in track]
    fresh = compose(made, sounds, timeline["frames"], options.fps, kept, options.clips_at_once, options.language, out)
    kept.drop_unused()
    if out == file.with_suffix(".mp4"):
        record.write_text(json.dumps(mark(out)), "utf-8")
    print(f"\nWrote {out}: {timeline['frames'] / options.fps:.1f}s, {fresh} of {len(made)} clips were new or changed.")
    print("Watch it and read every caption before you post it.")
    return out
