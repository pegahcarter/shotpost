"""What ffmpeg and ffprobe say about a file, and the formats a finished video can have."""

import dataclasses
import json
import subprocess

from .errors import Problem
from .system import how_to_install

RESOLUTIONS = {"720p": 720, "1080p": 1080, "1440p": 1440, "4k": 2160}  # the pixels of the short side
RATES = 24, 25, 30, 50, 60  # frames a second; each divides 48000, so a frame is a whole number of sound samples
VIDEO = {".mov", ".mp4", ".m4v"}
PHOTO = {".heic", ".heif", ".jpg", ".jpeg", ".png"}
SOUND = {".m4a", ".wav", ".mp3"}
PHOTO_SECONDS = 3  # how long a photo is shown when nothing else is set


@dataclasses.dataclass(frozen=True)
class Format:
    """The size and frame rate of a video, which is 9:16, or 16:9 if it is horizontal."""

    short: int
    fps: int
    horizontal: bool = False

    @property
    def width(self):
        return self.short * 16 // 9 if self.horizontal else self.short

    @property
    def height(self):
        return self.short if self.horizontal else self.short * 16 // 9

    @property
    def scale(self):
        """How much larger than in a 1080p video everything is that is drawn on the picture."""
        return self.short / 1080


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


def too_wide(path, fmt):
    """Whether path has to be cropped at the sides. A few pixels over 9:16, as some phones record, don't count."""
    w, h = shape(path)
    return w * fmt.height > h * fmt.width * 1.02


def too_tall(size, fmt):
    """Whether filling the format would cut off so much of a (width, height) that it is better shown whole."""
    w, h = size
    return h * fmt.width > w * fmt.height * 1.34
