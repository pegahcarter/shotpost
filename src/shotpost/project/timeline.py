"""Decides how long each clip lasts, and makes the voiceover and music that go with them."""

import itertools

from ..media import FPS, PHOTO_SECONDS, duration, ffmpeg
from ..sound import level, speech
from .folder import read_takes

BROLL_MIN = 1.5  # seconds per broll clip, at least


def plan(project, rows, voice_seconds):
    """One dict per clip in video order, with the seconds it should last. Talk lasts as long as its speech, and broll
    shares out the length of the voiceover by weight. Shots with their own seconds keep them."""
    takes = {}
    for shot, file in read_takes(project):
        takes.setdefault(shot, []).append(file)
    items = []
    for r in rows:
        if r["kind"] == "voice":
            continue
        files = takes.get(r["shot"], [])
        if not files and r["kind"] != "photo":
            print(f"WARNING no clip for {r['shot']}; leaving it out")
        for name in files:
            fixed = float(r["seconds"]) / len(files) if r.get("seconds") else None
            items.append(dict(r, file=f"raw/{name}", weight=float(r.get("weight") or 1) / len(files), fixed=fixed))
    free = [i for i in items if i["kind"] == "broll" and not i["fixed"]]
    total = sum(i["weight"] for i in free)
    # the shots without a length of their own cover what the others leave of the voiceover
    covered = sum(i["fixed"] for i in items if i["kind"] == "broll" and i["fixed"])
    share = max(voice_seconds + 0.5 - covered, BROLL_MIN * len(free))
    for i in items:
        if i["fixed"]:
            i["seconds"] = i["fixed"]
        elif i["kind"] == "broll":
            i["seconds"] = max(share * i["weight"] / total, BROLL_MIN)
        elif i["kind"] == "photo":
            i["seconds"] = PHOTO_SECONDS
        else:
            i["seconds"] = sum(e - s for s, e in speech(project / i["file"], i.get("uncut"), i.get("remove"))) + 0.2
    return items


def voice_room(items):
    """Seconds from the first broll clip, where the voiceover starts, to the next talking clip."""
    after = itertools.dropwhile(lambda i: i["kind"] != "broll", items)
    return sum(i["seconds"] for i in itertools.takewhile(lambda i: i["kind"] != "talk", after))


def voice_track(src, out):
    """Cut the pauses out of a voiceover and level it. Returns its length in seconds."""
    spans = speech(src)
    parts = "".join(f"[0:a]atrim={s}:{e},asetpts=PTS-STARTPTS[a{i}];" for i, (s, e) in enumerate(spans))
    joined = "".join(f"[a{i}]" for i in range(len(spans)))
    ffmpeg(
        "-i",
        src,
        "-filter_complex",
        f"{parts}{joined}concat=n={len(spans)}:v=0:a=1,{level(src)}[a]",
        "-map",
        "[a]",
        "-ar",
        "48000",
        "-ac",
        "2",
        out,
    )
    return duration(out)


def music_track(src, voices, frames, out):
    """Song repeated or trimmed to the length of the video, turned down wherever someone is speaking. voices, [(file, start frame)], may be empty."""
    inputs, delayed = ["-stream_loop", "-1", "-i", src], ""
    for i, (path, start) in enumerate(voices, 1):
        inputs += ["-i", path]
        delayed += f"[{i}:a]adelay={round(start * 1000 / FPS)}:all=1[d{i}];"
    n, seconds = len(voices), frames / FPS
    key = "".join(f"[d{i}]" for i in range(1, n + 1))
    duck = (
        (
            f"[m];{delayed}{key}amix=inputs={n}:duration=longest:normalize=0,apad[key];"
            "[m][key]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400"
        )
        if voices
        else ""
    )
    graph = f"[0:a]volume=-14dB{duck},atrim=0:{seconds},afade=t=out:st={max(seconds - 2, 0)}:d=2[a]"
    ffmpeg(*inputs, "-filter_complex", graph, "-map", "[a]", "-t", seconds, "-ar", "48000", "-ac", "2", out)
