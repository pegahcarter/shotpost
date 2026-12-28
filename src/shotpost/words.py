"""The words said in a clip, from a speech model that runs on the processor."""

import difflib
import re
import threading

from .errors import Problem, missing

_models, _loading = {}, threading.Lock()


def speech_model(name):
    """The loaded model, shared by every thread that asks for it."""
    with _loading:
        if name not in _models:
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                raise missing("Turning speech into text", "speech")
            try:
                _models[name] = WhisperModel(name, device="cpu", compute_type="int8")
            except Exception as e:  # the download fails in many ways, each with its own kind of error
                reason = (str(e).strip() or type(e).__name__).splitlines()[0]
                raise Problem(f"could not get the speech model {name} ({reason}). Check its name, or try again online")
        return _models[name]


def transcribe(path, hint="", model="small.en", language="en"):
    """[(start, end, word)] for the speech in path. hint is text the speaker was meant to say."""
    segments, _ = speech_model(model).transcribe(
        str(path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        initial_prompt=hint or None,
        condition_on_previous_text=False,
    )
    return [(w.start, w.end, w.word.strip()) for s in segments for w in s.words]


def on_sound(words, quiet):
    """Move word times off the quiet parts: Whisper often starts the first word after a pause too early."""
    fixed = []
    for start, end, word in words:
        for q0, q1 in quiet:
            if q0 < end and q1 > start:
                if q1 < end - 0.05:
                    start = max(start, q1)
                elif q0 > start + 0.05:
                    end = q0
        fixed.append((start, end, word))
    return fixed


def norm(text):
    """The words of text in lower case and without punctuation, to compare what was said with what was written."""
    return re.sub(r"[^\w ]", "", text.lower().replace("%", " percent")).split()


def likeness(a, b):
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()
