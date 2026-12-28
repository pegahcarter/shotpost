"""Loudness, pauses and speech in a recording."""

import functools
import re
import subprocess

from .errors import Problem, missing
from .media import RATES, duration, need_sound, run
from .shotlist import removed

SILENCE_DB, MIN_PAUSE, PAD = -35, 0.9, 0.24  # PAD is the quiet kept on each side of a cut
SHORTEST = 1 / min(RATES)  # seconds of a clip that are worth keeping: a frame at the slowest rate
HEARD = 0.1  # seconds of speech in a quiet part that stop it from being cut
TARGET_LUFS = -16


def gain(path):
    """The dB that bring a voice recording to TARGET_LUFS."""
    log = run(
        "ffmpeg", "-hide_banner", "-i", str(path), "-vn", "-af", "highpass=f=80,ebur128", "-f", "null", "-"
    ).stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    return min(TARGET_LUFS - float(found[-1]), 30) if found and float(found[-1]) > -60 else 0.0


def level(path):
    """Audio filter that brings a voice recording to TARGET_LUFS."""
    return f"highpass=f=80,volume={gain(path):.1f}dB,alimiter=limit=0.89:level=false"


def pauses(path, shortest, db=SILENCE_DB):
    """(start, end) of every stretch quieter than db for at least `shortest` seconds."""
    log = run(
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(path),
        "-vn",
        "-af",
        f"silencedetect=n={db}dB:d={shortest}",
        "-f",
        "null",
        "-",
    ).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    return list(zip(starts, ends + [duration(path)] * (len(starts) - len(ends))))


@functools.lru_cache
def voiced(path, changed):
    """(start, end) of the speech in path, found by a voice detector, so quiet speech counts too.
    changed is the file's modification time, which keeps a rewritten file from getting the old answer."""
    try:
        import numpy as np
        from faster_whisper.vad import VadOptions, get_speech_timestamps
    except ImportError:
        raise missing("Cutting pauses", "speech")
    rate = 16000
    # evened out first, so that a loud bang doesn't hide quiet words
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            "-af",
            "highpass=f=80,dynaudnorm=f=250:g=15:m=60",
            "-ac",
            "1",
            "-ar",
            str(rate),
            "-f",
            "f32le",
            "-",
        ],
        capture_output=True,
    )
    if raw.returncode:
        raise Problem(raw.stderr.decode(errors="replace")[-2000:])
    found = get_speech_timestamps(
        np.frombuffer(raw.stdout, np.float32), VadOptions(speech_pad_ms=0, min_silence_duration_ms=100)
    )
    return [(f["start"] / rate, f["end"] / rate) for f in found]


def without_speech(quiet_parts, spoken):
    """The quiet parts with any speech inside them taken out, as long as MIN_PAUSE or longer.
    Under HEARD seconds of overlap is the soft edge of a word that PAD already keeps."""
    parts = quiet_parts
    for a, b in spoken:
        parts = [
            piece for s, e in parts for piece in (((s, a), (b, e)) if min(b, e) - max(a, s) >= HEARD else ((s, e),))
        ]
    return [(s, e) for s, e in parts if e - s >= MIN_PAUSE]


def speech(path, uncut="", remove=""):
    """(start, end) spans to keep: everything except the `remove` parts and pauses longer than MIN_PAUSE
    that start after `uncut` seconds."""
    need_sound(path)
    end, quiet_parts = duration(path), pauses(path, MIN_PAUSE)
    if quiet_parts:
        quiet_parts = without_speech(quiet_parts, voiced(path, path.stat().st_mtime_ns))
    spans, at = [], 0.0
    for s, e in quiet_parts:
        if s < float(uncut or 0):
            continue
        if s + PAD > at + PAD:
            spans.append((at, min(s + PAD, end)))
        at = max(e - PAD, 0)
    # a pause can stop just short of the end: audio is often shorter than video
    if not quiet_parts or end - quiet_parts[-1][1] > 0.1:
        spans.append((at, end))
    spans = spans or [(0.0, end)]
    for r0, r1 in removed(remove):
        spans = [part for s, e in spans for part in ((s, min(e, r0)), (max(s, r1), e)) if part[1] - part[0] > SHORTEST]
    if not spans:
        raise Problem(f'{path.name}: remove "{remove}" leaves nothing')
    return spans
