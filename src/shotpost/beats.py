"""The beats of a song, and clip lengths that end on them."""

import pathlib
import tempfile

from .errors import missing
from .fit import MAX_TALK
from .media import duration, ffmpeg, is_photo
from .shotlist import number
from .sound import speech

MAX_DRIFT = 0.04  # seconds a song's beats may wander from a steady tempo and still be put on a grid


def beat_times(song):
    """(the song's beats in seconds, how long the song is). They start on the first beat of a bar, and four beats to a bar
    are assumed.
    A beat tracker alone can sit on the off-beats, or slip onto them partway, so the beats are laid on one steady grid
    and the bar is placed where the bass hits and the chords change. A song whose tempo drifts keeps the tracked beats."""
    try:
        import librosa
        import numpy as np
    except ImportError:
        raise missing("Cutting on the beat", "beats")
    with tempfile.TemporaryDirectory() as tmp:  # ffmpeg reads every format, librosa only some
        wav = pathlib.Path(tmp) / "song.wav"
        ffmpeg("-i", song, "-map", "0:a:0", wav)
        y, sr = librosa.load(wav)
    length = len(y) / sr
    _, tracked = librosa.beat.beat_track(y=y, sr=sr, units="time")
    if len(tracked) < 16 or len(y) < 20 * sr:  # too little to measure a steady tempo in
        return [float(b) for b in tracked], length
    hop = 128
    bands = np.log1p(20 * np.abs(librosa.stft(y, n_fft=512, hop_length=hop)))
    rises = np.maximum(0, np.diff(bands, axis=1, prepend=bands[:, :1]))
    hits, bass = rises.sum(0), rises[1:4].sum(0)
    at = np.arange(len(hits)) * hop / sr

    # Half beats are the steadiest pulse. Their phase in 8-second windows gives the exact tempo and shows any drift.
    half = float(np.median(np.diff(tracked))) / 2
    middles = np.arange(4, at[-1] - 4, 4)
    for _ in range(3):
        turns = np.exp(-2j * np.pi * at / half)
        phases = np.unwrap(
            [np.angle(np.sum(((hits - hits[w].mean()) * turns)[w])) for w in (np.abs(at - m) < 4 for m in middles)]
        )
        slope, first = np.polyfit(middles, phases, 1)
        drift = np.abs(phases - slope * middles - first).max() / (2 * np.pi) * half
        if drift > MAX_DRIFT:
            return [float(b) for b in tracked], length
        half = 1 / (1 / half + slope / (2 * np.pi))
    turns = np.exp(-2j * np.pi * at / half)
    start = -np.angle(np.sum((hits - hits.mean()) * turns)) / (2 * np.pi) * half % half
    grid = np.arange(start, at[-1], half)

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr)

    def chords(a, b):
        a, b = (int(max(t, 0) * sr / 512) for t in (a, b))
        c = chroma[:, a : max(b, a + 1)].mean(1)
        return c / (np.linalg.norm(c) + 1e-9)

    changes = np.array([1 - chords(g - 2 * half, g) @ chords(g, g + 2 * half) for g in grid[2:-2]])
    thumps = np.array([bass[np.abs(at - g) < 0.03].max() for g in grid[2:-2]])

    def share(v):
        means = np.array([v[k::8].mean() for k in range(8)])
        return means / (means.sum() + 1e-9)

    bar = (int(np.argmax(share(changes) + share(thumps))) + 2) % 8
    return [float(b) for b in grid[bar::2]], length


def repeated(beats, length, until):
    """The beats of a song that starts over whenever it ends, to at least `until` seconds and a whole song more."""
    return [b + n * length for n in range(int(until / length) + 2) for b in beats]


def snap(rows, base, song, every, fps):
    """Set each row's seconds so that its end falls on the beat nearest the planned end. song is what beat_times returns,
    and it starts over when the video is longer.
    Clips without speech use every Nth beat, counted from the first beat of a bar. Speech uses any beat, so its length
    changes as little as possible. A broll clip is not made longer than its footage while a beat fits inside it."""
    beats, length = song
    planned, start = 0.0, 0
    for r in rows:
        planned += float(r["seconds"])
        path, shortest, longest = base / r["file"], 0.5, float("inf")
        if r["kind"] == "talk":
            planned = start / fps + float(r["seconds"])
            shortest = sum(e - s for s, e in speech(path, r.get("uncut"), r.get("remove"))) / MAX_TALK
        elif r["kind"] == "broll" and not is_photo(path):
            longest = duration(path) - number(r, "from", 0)
        on = beats if r["kind"] == "talk" else beats[::every]
        frames = [round(b * fps) for b in repeated(on, length, max(planned, start / fps + shortest))]
        usable = [f for f in frames if f - start >= shortest * fps]
        usable = [f for f in usable if f - start <= longest * fps] or usable[:1]
        if usable:
            end = min(usable, key=lambda f: abs(f - planned * fps))
        else:
            end = start + round(float(r["seconds"]) * fps)
            print(f"{r['file']}: no beat found in the song, cut not snapped")
        r["seconds"], start = (end - start) / fps, end
