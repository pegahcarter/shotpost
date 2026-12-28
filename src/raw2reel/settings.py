"""A project's settings, from raw2reel.toml."""

import dataclasses
import tomllib

from .errors import Problem

FILE = "raw2reel.toml"


@dataclasses.dataclass(frozen=True)
class Settings:
    language: str = "en"  # of the speech, as a two-letter code
    speech_model: str = "small.en"  # a faster-whisper model; the ones that end in .en know only English
    card_color: str = "#C2410C"  # behind a card's heading, unless the shot has its own card_color
    card_background: str = "#1F2A44"  # behind the rest of a card
    clips_at_once: int = 3
    post_text: str = ""  # {name} stands for the script of the shot with that name


def load(project):
    """The settings in the project's folder, or else in the folder it is in, so that several projects can share a file."""
    path = next((f for f in (project / FILE, project.absolute().parent / FILE) if f.exists()), None)
    if not path:
        return Settings()
    try:
        given = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise Problem(f"{path}: {e}")
    known = {f.name: f.type for f in dataclasses.fields(Settings)}
    for name, value in given.items():
        if name not in known:
            raise Problem(f"{path}: {name} is not a setting. The settings are {', '.join(known)}")
        if type(value) is not known[name]:
            raise Problem(f"{path}: {name} has to be {'a whole number' if known[name] is int else 'text in quotes'}")
    settings = Settings(**given)
    if settings.clips_at_once < 1:
        raise Problem(f"{path}: clips_at_once has to be 1 or more")
    if settings.speech_model.endswith(".en") and settings.language != "en":
        raise Problem(
            f'{path}: {settings.speech_model} knows only English. Set speech_model to "small" for other languages'
        )
    return settings
