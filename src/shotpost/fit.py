"""Makes a clip the length its shot needs."""

import pathlib
import tempfile

from . import crop
from .media import duration, ffmpeg, is_photo, shape, too_tall, too_wide
from .shotlist import number, removed
from .sound import level, speech

MAX_TALK, MAX_BROLL = 1.15, 4.0  # the fastest a clip is played


def fit(path, seconds, kind, out, edits, fmt):
    """Write path to out in the Format fmt, `seconds` long. edits holds the row's EDITS values. Returns (speed, note).

    talk keeps its sound, loses its pauses and is sped up at most MAX_TALK; words are never cut, so it can run long.
    broll loses its sound, is sped up at most max_speed or MAX_BROLL, and is then trimmed.
    """
    if is_photo(path):
        crop.still(path, seconds, edits.get("crop"), out, fmt)
        return 1.0, ""
    if too_wide(path, fmt):
        with tempfile.TemporaryDirectory() as tmp:
            narrow = pathlib.Path(tmp) / "narrow.mp4"
            cropped = crop.narrow(path, edits.get("crop"), narrow, fmt)
            speed, note = fit(narrow, seconds, kind, out, {**edits, "crop": ""}, fmt)
        return speed, "; ".join(n for n in (note, cropped) if n)
    make = fit_talk if kind == "talk" else fit_broll
    inputs, graph, audio, frames, speed, notes = make(path, round(seconds * fmt.fps), edits, fmt)
    if edits.get("crop"):
        notes.insert(0, "crop has no effect, the clip is not wider than the video")
    if too_tall(shape(path), fmt):
        notes.append("taller than the video, so shown whole over a blurred copy of itself")
    ffmpeg(
        *inputs,
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        audio,
        "-frames:v",
        frames,
        "-t",
        frames / fmt.fps,
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-ac",
        "2",
        out,
    )
    return speed, "; ".join(notes)


def filled(path, frames, fmt):
    """Filters that make the picture fill the format, and keep showing the last frame if the clip ends early.
    A clip that is too tall is shown whole, over a blurred copy of itself."""
    size, small = f"{fmt.width}:{fmt.height}", f"{fmt.width // 16 * 2}:{fmt.height // 16 * 2}"
    fill = f"scale={size}:force_original_aspect_ratio=increase,crop={size}"
    if too_tall(shape(path), fmt):
        fill = (  # blurred while small, which looks the same and is much quicker
            f"split[front][back];[back]scale={small}:force_original_aspect_ratio=increase,crop={small},boxblur=5:2,"
            f"scale={size}[blurred];[front]scale=-2:{fmt.height}[whole];[blurred][whole]overlay=(W-w)/2:0"
        )
    return f"{fill},setsar=1,fps={fmt.fps},tpad=stop_mode=clone:stop_duration={frames / fmt.fps}"


def fit_talk(path, frames, edits, fmt):
    """(ffmpeg inputs, filters, sound, frames, speed, notes) for a talking clip."""
    exact = frames / fmt.fps
    spans = speech(path, edits.get("uncut"), edits.get("remove"))
    kept = sum(e - s for s, e in spans)
    notes = [
        f"remove {s:g}-{e:g} has no effect, the clip ends at {duration(path):.1f}s"
        for s, e in removed(edits.get("remove"))
        if s >= duration(path)
    ]
    speed = min(max(kept / exact, 1.0), MAX_TALK)
    if kept / speed > exact + 0.05:
        frames = round(kept / speed * fmt.fps)
        notes.append(f"TOO LONG by {frames / fmt.fps - exact:.1f}s; no words cut, so raise its seconds or retake")
    elif kept < exact - 0.5:
        notes.append(f"short: {exact - kept:.1f}s of held last frame; lower its seconds")
    parts = "".join(
        f"[0:v]trim={s}:{e},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS[a{i}];"
        for i, (s, e) in enumerate(spans)
    )
    joined = "".join(f"[v{i}][a{i}]" for i in range(len(spans)))
    graph = (
        f"{parts}{joined}concat=n={len(spans)}:v=1:a=1[cv][ca];[cv]setpts=PTS/{speed},{filled(path, frames, fmt)}[v];"
        f"[ca]atempo={speed},{level(path)},apad[a]"
    )
    return ["-i", path], graph, "[a]", frames, speed, notes


def fit_broll(path, frames, edits, fmt):
    """As fit_talk, for a clip without its sound."""
    exact, length, start = frames / fmt.fps, duration(path), number(edits, "from", 0)
    fastest = max(number(edits, "max_speed", MAX_BROLL), 1.0)
    speed = min(max((length - start) / exact, 1.0), fastest)
    spare = max(length - exact * speed, 0)
    skip, notes = min(start, spare) if edits.get("from") else spare / 2, []
    if skip < start - 0.05:
        notes.append(f"starts at {skip:.1f}s and not {start:g}s, because less than its {exact:.1f}s is left after that")
    if length < exact - 0.5:
        notes.append(f"short: {exact - length:.1f}s of held last frame; film longer or lower its seconds")
    graph = f"[0:v]setpts=(PTS-STARTPTS)/{speed},{filled(path, frames, fmt)}[v]"
    inputs = ["-ss", f"{skip:.3f}", "-i", path, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    return inputs, graph, "1:a", frames, speed, notes
