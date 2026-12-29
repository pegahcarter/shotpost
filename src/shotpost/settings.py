"""A project's settings, from the top of its shotpost.toml."""

import dataclasses
import pathlib
import tomllib

from .errors import Problem
from .media import RATES, RESOLUTIONS, Format

FILE = "shotpost.toml"
ORIENTATIONS = "vertical", "horizontal"
SHOTS = "shot"  # the part of the file that project/folder.py reads


@dataclasses.dataclass(frozen=True)
class Settings:
    orientation: str = "vertical"  # one of ORIENTATIONS
    resolution: str = "1080p"  # one of media.RESOLUTIONS
    fps: int = 30  # one of media.RATES
    music: str = ""  # a song, as a path from the file's own folder
    on_beat: int = 0  # end shots on every Nth beat of the song; 0 is off and 2 the main beats
    opening_sound: str = ""  # a short sound at the start, as a path from the file's own folder
    language: str = "en"  # of the speech, as a two-letter code
    speech_model: str = "small.en"  # a faster-whisper model; the ones that end in .en know only English
    card_color: str = "#C2410C"  # behind a card's heading, unless the shot has its own card_color
    card_background: str = "#1F2A44"  # behind the rest of a card
    card_text_color: str = ""  # of a card; white with a black outline if empty, and a color given has no outline
    card_size: int = 72  # of a card's heading in a 1080p video; the text under it grows with it
    card_top: int = 0  # where a card's text starts, in pixels of a 1080p video; 0 is near the top
    card_fade: float = 0.0  # seconds over which a card fades out at its end
    cover_at: float = -1.0  # the second of the video whose frame is the cover; below 0 means not chosen yet
    cover_title: str = ""  # as a card; the first card of the video if left out
    clips_at_once: int = 3
    cloud_folder: str = ""  # for "shotpost make", as rclone writes it; {project} stands for the project's name
    hashtags: str = ""  # come first in the drafts of the text for each site
    post_text: str = ""  # the drafts' layout; {name} stands for the script of the shot with that name

    @property
    def format(self):
        return Format(RESOLUTIONS[self.resolution], self.fps, self.orientation == "horizontal")


NOT_BUILT = (
    "cover_at",
    "cover_title",
    "clips_at_once",
    "cloud_folder",
    "hashtags",
    "post_text",
)  # don't change what a build makes
PATHS = "music", "opening_sound"
WANTED = {int: "a whole number", float: "a number", str: "text in quotes"}


def read(path):
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as e:
        raise Problem(f"{path}: {e}")


def given(path):
    """The settings in one file, checked. Paths in it become full ones."""
    known, found = {f.name: f.type for f in dataclasses.fields(Settings)}, read(path)
    found.pop(SHOTS, None)
    for name, value in found.items():
        if name not in known:
            raise Problem(f"{path}: {name} is not a setting. The settings are {', '.join(known)}")
        if known[name] is float and type(value) is int:
            found[name] = value = float(value)
        if type(value) is not known[name]:
            raise Problem(f"{path}: {name} has to be {WANTED[known[name]]}")
        if name in PATHS and value:
            found[name] = str(path.absolute().parent / pathlib.Path(value).expanduser())
    return found


def load(project):
    """The settings of a project. The file in the folder around it counts for every project there, and the project's own
    file goes before it."""
    settings, path = Settings(), project / FILE
    for path in (project.absolute().parent / FILE, project / FILE):
        if path.exists():
            settings = dataclasses.replace(settings, **given(path))
    for name, known in (("orientation", ORIENTATIONS), ("resolution", RESOLUTIONS), ("fps", RATES)):
        if getattr(settings, name) not in known:
            raise Problem(f"{path}: {name} has to be one of {', '.join(map(str, known))}")
    if settings.clips_at_once < 1:
        raise Problem(f"{path}: clips_at_once has to be 1 or more")
    if settings.card_size < 1:
        raise Problem(f"{path}: card_size has to be 1 or more")
    if settings.card_top < 0:
        raise Problem(f"{path}: card_top can't be less than 0")
    if settings.card_fade < 0:
        raise Problem(f"{path}: card_fade can't be less than 0")
    if settings.on_beat < 0:
        raise Problem(f"{path}: on_beat can't be less than 0")
    if settings.on_beat and not settings.music:
        raise Problem(f"{path}: on_beat needs music")
    if settings.speech_model.endswith(".en") and settings.language != "en":
        raise Problem(
            f'{path}: {settings.speech_model} knows only English. Set speech_model to "small" for other languages'
        )
    return settings
