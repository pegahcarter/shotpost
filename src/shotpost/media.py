"""What ffmpeg and ffprobe say about a file, and the format every finished clip has."""

import json
import subprocess

from .errors import Problem
from .system import how_to_install

FPS, W, H = 30, 1080, 1920
VIDEO = {".mov", ".mp4", ".m4v"}
PHOTO = {".heic", ".heif", ".jpg", ".jpeg", ".png"}
SOUND = {".m4a", ".wav", ".mp3"}
PHOTO_SECONDS = 3  # how long a photo is shown when nothing else is set


def run(*cmd, **options):
    try:
        done = subprocess.run([str(c) for c in cmd], capture_output=True, encoding="utf-8", errors="replace", **options)
    except FileNotFoundError:
        program = "ffmpeg" if cmd[0] == "ffprobe" else cmd[0]
        raise Problem(f"{program} is not installed; {how_to_install(program)}")
    if done.returncode:
        raise Problem(done.stderr[-2000:])
    return done


def ffmpeg(*args, **options):
    return run("ffmpeg", "-y", "-v", "error", *args, **options)


def ffprobe(path, *args):
    """What ffprobe says about path, as JSON."""
    return json.loads(run("ffprobe", "-v", "error", *args, "-of", "json", path).stdout)


def concat_list(files, path):
    """Write the list of files that ffmpeg's concat reads. Returns path."""
    names = [str(file.absolute()).replace("'", r"'\''") for file in files]
    path.write_text("".join(f"file '{name}'\n" for name in names), "utf-8")
    return path


def is_photo(path):
    return path.suffix.lower() in PHOTO


def duration(path):
    return float(ffprobe(path, "-show_entries", "format=duration")["format"]["duration"])


def has_sound(path):
    return bool(ffprobe(path, "-select_streams", "a", "-show_entries", "stream=index")["streams"])


def need_sound(path):
    """Stop if path has no sound, before ffmpeg does with a message that doesn't say so."""
    if not has_sound(path):
        raise Problem(f"{path} has no sound, so it can't be used for speech; use it as broll instead")


def shape(path):
    """(width, height) as played, which for iPhone clips differs from the stored size."""
    streams = ffprobe(path, "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_side_data=rotation")[
        "streams"
    ]
    if not streams:
        raise Problem(f"{path} has no video")
    v = streams[0]
    turned = any(round(d.get("rotation", 0)) % 180 for d in v.get("side_data_list", []))
    return (v["height"], v["width"]) if turned else (v["width"], v["height"])


def too_wide(path):
    """Whether path has to be cropped at the sides. A few pixels over 9:16, as some phones record, don't count."""
    w, h = shape(path)
    return w * H > h * W * 1.02
