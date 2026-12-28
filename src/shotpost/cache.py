"""Finished clips and heard words, kept between builds."""

import collections
import hashlib
import inspect
import json
import pathlib
import shutil
import threading
from dataclasses import astuple

from . import crop, fit, media, person, shotlist, sound, words
from .captions import CAPTION_GAP
from .files import save

FITTING = (crop, fit, media, person, shotlist, sound)  # the modules that decide what a finished clip looks like


class Kept:
    """Finished clips and heard words from earlier runs, kept in folder, so only what changed is made again.
    Several threads can ask for clips at once; two that ask for the same clip get the one that the first makes."""

    def __init__(self, folder):
        self.folder, self.used = folder, set()
        self.lock, self.making = threading.Lock(), collections.defaultdict(threading.Lock)
        self.folder.mkdir(parents=True, exist_ok=True)

    def get(self, make, *inputs, makes_clip=True):
        """(what make(clip) returned, clip, was it there already). inputs are everything the result depends on.
        makes_clip is whether make writes a file to clip, which then has to be there too.
        The result is saved after the clip is finished, so a build stopped halfway does that clip again."""
        key = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()[:24]
        result, clip = self.folder / f"{key}.json", self.folder / f"{key}.mp4"
        with self.lock:
            self.used |= {result, clip}
            making = self.making[key]
        with making:
            old = result.exists() and (clip.exists() or not makes_clip)
            if not old:
                save(result, json.dumps(make(clip)).encode())
            return json.loads(result.read_text("utf-8")), clip, old

    def drop_unused(self):
        for path in self.folder.iterdir():
            if path.is_file() and path not in self.used:
                path.unlink()


def source(path):
    """What identifies a source clip and the code that fits it."""
    info = path.stat()
    return [path.name, info.st_size, info.st_mtime_ns, *(pathlib.Path(m.__file__).read_text("utf-8") for m in FITTING)]


def fitted(kept, path, item, out, fmt):
    """Write the item's finished clip to out. Returns its speed and notes."""
    how, edits = [item["seconds"], item["kind"]], {c: item.get(c) or "" for c in shotlist.EDITS}
    (speed, note), clip, old = kept.get(
        lambda clip: fit.fit(path, *how, clip, edits, fmt), source(path), how, edits, astuple(fmt)
    )
    shutil.copy2(clip, out)
    return speed, note + (" (unchanged, kept from the last build)" if old else "")


def heard(kept, path, raw, script, settings, *made_from):
    """[(start, end, word)] in path, the finished version of raw. The speech model's part is kept from the last build
    if the clip, the script and the model are the same. made_from is the other settings that path was made with."""
    model = settings.speech_model, settings.language
    found = kept.get(
        lambda _: words.transcribe(path, script, *model),
        source(raw),
        *made_from,
        script,
        *model,
        inspect.getsource(words.transcribe),
        makes_clip=False,
    )[0]
    return words.on_sound(found, sound.pauses(path, CAPTION_GAP / 2, sound.SILENCE_DB + sound.gain(raw)))
