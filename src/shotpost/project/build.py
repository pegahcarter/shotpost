"""Builds a project: fits every clip, times the captions and writes a Kdenlive file."""

import concurrent.futures
import dataclasses
import hashlib
import json
import pathlib

from .. import cache, settings
from ..beats import beat_times, snap
from ..cache import Kept, fitted, heard
from ..captions import caption_lines, spread, write_srt
from ..cards import SIZES, card, check_color
from ..errors import Problem
from ..files import need_files
from ..kdenlive import write_project
from ..media import duration, ffmpeg
from ..shotlist import check_edits, number
from .folder import read_shots
from .timeline import music_track, plan, voice_room, voice_track
from .versions import next_version, replacing

TIMELINE = "timeline.json"  # in a build folder: what plays when, for project/render.py


@dataclasses.dataclass
class Placed:
    """A finished file on the timeline, in frames."""

    file: pathlib.Path
    start: int
    frames: int
    item: dict


def check(project, rows, options):
    """Stop at whatever would fail partway through a build, before any clip is made."""
    clips = [project / "raw" / file for r in rows for file in r["clips"]]
    if not clips:
        raise Problem("run shotpost import first")
    need_files(clips + [pathlib.Path(f) for f in (options.music, options.opening_sound) if f])
    check_edits(rows, "name")
    for r in rows:
        if r["kind"] == "voice" and r.get("seconds"):
            print(f"NOTE {r['name']}: seconds has no effect on a voiceover, it lasts as long as the speech")
        for name in ("card_color", "card_text_color"):
            if color := r.get(name) or getattr(options, name):
                check_color(color, r["name"], name)
        if number(r, "card_size", options.card_size, r["name"]) < 1:
            raise Problem(f"{r['name']}: card_size has to be 1 or more")
        if number(r, "card_top", options.card_top, r["name"]) < 0:
            raise Problem(f"{r['name']}: card_top can't be less than 0")
        if number(r, "card_seconds", 1, r["name"]) <= 0:
            raise Problem(f"{r['name']}: card_seconds has to be more than 0")
        if number(r, "card_fade", options.card_fade, r["name"]) < 0:
            raise Problem(f"{r['name']}: card_fade can't be less than 0")
        if r["kind"] != "broll" and len(r["clips"]) > 1:
            raise Problem(f"{r['name']}: a {r['kind']} shot has one clip, and this one has {len(r['clips'])}")
    voices = [r for r in rows if r["kind"] == "voice"]
    recorded = [r["name"] for r in voices if r["clips"]]
    for r in voices:
        if not r["clips"]:
            print(f"WARNING no clip for {r['name']}; leaving it out")
        elif r["name"] != recorded[0]:
            print(f"WARNING only one voiceover is used, {recorded[0]}; leaving out {r['name']}")


def fit_clips(project, items, folder, kept, options):
    """Finish every clip, several at once, and place them one after the other."""
    outs = [folder / f"{n:02d}_{item['name']}.mp4" for n, item in enumerate(items, 1)]
    video, at = [], 0
    with concurrent.futures.ThreadPoolExecutor(options.clips_at_once) as pool:
        jobs = [
            pool.submit(fitted, kept, project / item["file"], item, out, options.format)
            for item, out in zip(items, outs)
        ]
        try:
            for job, item, out in zip(jobs, items, outs):
                speed, note = job.result()
                frames = round(duration(out) * options.fps)
                print(f"{out.name}: {frames / options.fps:.1f}s at {speed:.2f}x {note}", flush=True)
                video.append(Placed(out, at, frames, item))
                at += frames
        finally:
            pool.shutdown(cancel_futures=True)
    return video


def place_voice(project, rows, folder, fps):
    """The finished voiceover, not yet placed, or None."""
    row = next((r for r in rows if r["kind"] == "voice" and r["clips"]), None)
    if not row:
        return None
    out, file = folder / "voiceover.wav", f"raw/{row['clips'][0]}"
    seconds = voice_track(project / file, out)
    return Placed(out, 0, int(seconds * fps), dict(row, file=file, length=seconds))


def captions(project, spoken, kept, options):
    """Caption lines for everything that is said, in seconds of the video."""
    lines = []
    for clip in spoken:
        item, start = clip.item, clip.start / options.fps
        talk = item["kind"] == "talk"
        how = [options.fps, item["seconds"], item.get("uncut") or "", item.get("remove") or ""] if talk else []
        script = item.get("script") or ""
        words = heard(kept, clip.file, project / item["file"], script, options, *how)
        lines += [(s + start, e + start, text) for s, e, text in caption_lines(words, script, item["name"])]
    return lines


def make_cards(video, folder, options, fades):
    """[(picture, start, frames)] for the shots that have a card. A shot of several clips has one card over all of them.
    fades gets {picture's name: frames it fades out over} for the cards that fade."""
    spans = {}
    for clip in video:
        first, length = spans.get(clip.item["name"], (clip, 0))
        spans[clip.item["name"]] = first, length + clip.frames
    made = []
    for clip, frames in spans.values():
        if clip.item.get("card"):
            out = folder / f"card_{clip.file.stem}.png"
            color = clip.item.get("card_color") or options.card_color
            card(
                out,
                clip.item["card"],
                color,
                options.card_background,
                options.format,
                top=number(clip.item, "card_top", options.card_top),
                larger=number(clip.item, "card_size", options.card_size) / SIZES[0],
                text_color=clip.item.get("card_text_color") or options.card_text_color,
            )
            seconds = number(clip.item, "card_seconds", 0)
            shown = min(frames, max(round(seconds * options.fps), 1)) if seconds else frames
            if fade := round(number(clip.item, "card_fade", options.card_fade) * options.fps):
                fades[out.name] = min(fade, shown)
            made.append((out, clip.start, shown))
    return made


def made_from(project, rows, options):
    """What a build depends on, to tell whether it is still up to date."""
    used = {name: value for name, value in dataclasses.asdict(options).items() if name not in settings.NOT_BUILT}
    files = [project / "raw" / file for r in rows for file in r["clips"]]
    files += [pathlib.Path(f) for f in (options.music, options.opening_sound) if f]
    marks = [[f.name, f.stat().st_size, f.stat().st_mtime_ns] for f in files if f.exists()]
    code = [f.read_text("utf-8") for f in sorted(pathlib.Path(cache.__file__).parent.rglob("*.py"))]
    return hashlib.sha256(json.dumps([rows, used, marks, code], sort_keys=True).encode()).hexdigest()


def build(project):
    """Fit the clips of a project and write its Kdenlive file. Returns (that file, the folder of its clips)."""
    rows, options = read_shots(project), settings.load(project)
    check(project, rows, options)
    file, final = next_version(project)
    with replacing(file, final) as folder:
        now, kept = made_from(project, rows, options), Kept(project / "cache")
        voice = place_voice(project, rows, folder, options.fps)
        items = plan(project, rows, voice.item["length"] if voice else 0.0)
        if not items:
            raise Problem("no clips to build from")
        if options.on_beat:
            snap(items, project, beat_times(options.music), options.on_beat, options.fps)
        if voice and voice.item["length"] > voice_room(items) and any(i["kind"] == "talk" for i in items):
            print(
                f"CHECK the voiceover is {voice.item['length']:.1f}s but has only {voice_room(items):.1f}s before the next "
                "talking clip, so two voices will overlap; give the broll shots more seconds"
            )

        video = fit_clips(project, items, folder, kept, options)
        talks = [clip for clip in video if clip.item["kind"] == "talk"]
        if voice:
            voice.start = next((clip.start for clip in video if clip.item["kind"] == "broll"), 0)
        spoken = [*talks, voice] if voice else talks
        lines = spread(captions(project, spoken, kept, options))
        total = max(clip.start + clip.frames for clip in [*video, *spoken])

        tracks, fades = [], {}
        if options.music:
            song = folder / "music.wav"
            music_track(options.music, [(clip.file, clip.start) for clip in spoken], total, options.fps, song)
            tracks.append(("Music", True, [(song, 0, total)]))
        if options.opening_sound:
            sound = folder / "opening.wav"
            ffmpeg("-i", options.opening_sound, "-ar", "48000", "-ac", "2", sound)
            tracks.append(("Opening sound", True, [(sound, 0, max(int(duration(sound) * options.fps), 1))]))
        tracks += [
            ("Voiceover", True, on_track([voice] if voice else [])),
            ("Voice", True, on_track(talks)),
            ("Video", False, on_track(video)),
            ("Cards", False, make_cards(video, folder, options, fades)),
        ]
        write_srt(folder / "captions.srt", lines)
        played = {name: [(f.name, *when) for f, *when in clips] for name, _, clips in tracks}
        timeline = {"made_from": now, "frames": total, "tracks": played, "fades": fades, "captions": lines}
        (folder / TIMELINE).write_text(json.dumps(timeline, indent=1), "utf-8")
        inside = pathlib.Path(final.name)
        write_project(
            folder / file.name,
            [(name, audio, [(inside / f.name, *when) for f, *when in clips]) for name, audio, clips in tracks],
            inside / "captions.srt",
            options.format,
            fades,
        )
    kept.drop_unused()
    print(
        f"\nTotal {total / options.fps:.1f}s\nNext: shotpost render {project}, or open {file} in Kdenlive to change it by hand."
    )
    return file, final


def on_track(clips):
    return [(clip.file, clip.start, clip.frames) for clip in clips]
