"""Builds a project: fits every clip, times the captions and writes a Kdenlive file."""

import concurrent.futures
import dataclasses
import pathlib

from .. import settings
from ..beats import beat_times, snap
from ..cache import Kept, fitted, heard
from ..captions import caption_lines, write_srt
from ..cards import card, check_color
from ..errors import Problem
from ..files import need_files, write_csv
from ..kdenlive import write_project
from ..media import FPS, duration, ffmpeg
from ..shotlist import EDITS, check_edits, number
from .folder import read_shots, read_takes
from .timeline import music_track, plan, voice_room, voice_track
from .versions import next_version, replacing


@dataclasses.dataclass
class Placed:
    """A finished file on the timeline, in frames."""

    file: pathlib.Path
    start: int
    frames: int
    item: dict


def check(project, rows, music, on_beat, opening):
    """Stop at whatever would fail partway through a build, before any clip is made."""
    takes = read_takes(project)
    if not takes:
        raise Problem("run shotpost import first")
    if on_beat and not music:
        raise Problem("--on-beat needs --music")
    need_files([project / "raw" / file for _, file in takes] + [f for f in (music, opening) if f])
    check_edits(rows, "shot")
    for r in rows:
        if r["kind"] == "voice" and r.get("seconds"):
            print(f"NOTE {r['shot']}: seconds has no effect on a voiceover, it lasts as long as the speech")
        if r.get("card_color"):
            check_color(r["card_color"], r["shot"])
        if number(r, "card_seconds", 1, r["shot"]) <= 0:
            raise Problem(f"{r['shot']}: card_seconds has to be more than 0")
    for shot, file in takes:
        if shot not in {r["shot"] for r in rows}:
            print(f"WARNING {file} was imported for {shot}, which isn't in shots.csv; leaving it out")
    voices = [r["shot"] for r in rows if r["kind"] == "voice"]
    recorded = [shot for shot in voices if shot in dict(takes)]
    for shot in voices:
        if shot not in recorded:
            print(f"WARNING no clip for {shot}; leaving it out")
        elif shot != recorded[0]:
            print(f"WARNING only one voiceover is used, {recorded[0]}; leaving out {shot}")


def fit_clips(project, items, folder, kept, at_once):
    """Finish every clip, several at once, and place them one after the other."""
    outs = [folder / f"{n:02d}_{item['shot']}.mp4" for n, item in enumerate(items, 1)]
    video, at = [], 0
    with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
        jobs = [pool.submit(fitted, kept, project / item["file"], item, out) for item, out in zip(items, outs)]
        try:
            for job, item, out in zip(jobs, items, outs):
                speed, note = job.result()
                frames = round(duration(out) * FPS)
                print(f"{out.name}: {frames / FPS:.1f}s at {speed:.2f}x {note}", flush=True)
                video.append(Placed(out, at, frames, item))
                at += frames
        finally:
            pool.shutdown(cancel_futures=True)
    return video


def place_voice(project, rows, folder):
    """The finished voiceover, not yet placed, or None."""
    takes = dict(read_takes(project))
    row = next((r for r in rows if r["kind"] == "voice" and r["shot"] in takes), None)
    if not row:
        return None
    out = folder / "voiceover.wav"
    seconds = voice_track(project / "raw" / takes[row["shot"]], out)
    return Placed(out, 0, int(seconds * FPS), dict(row, file=f"raw/{takes[row['shot']]}", length=seconds))


def captions(project, spoken, kept, options):
    """Caption lines for everything that is said, in seconds of the video."""
    lines = []
    for clip in spoken:
        item, start = clip.item, clip.start / FPS
        how = [item["seconds"], item.get("uncut") or "", item.get("remove") or ""] if item["kind"] == "talk" else []
        script = item.get("script") or ""
        words = heard(kept, clip.file, project / item["file"], script, options, *how)
        lines += [(s + start, e + start, text) for s, e, text in caption_lines(words, script, item["shot"])]
    return lines


def make_cards(video, folder, options):
    """[(picture, start, frames)] for the shots that have a card. A shot of several clips has one card over all of them."""
    spans = {}
    for clip in video:
        first, length = spans.get(clip.item["shot"], (clip, 0))
        spans[clip.item["shot"]] = first, length + clip.frames
    made = []
    for clip, frames in spans.values():
        if clip.item.get("card"):
            out = folder / f"card_{clip.file.stem}.png"
            card(out, clip.item["card"], clip.item.get("card_color") or options.card_color, options.card_background)
            seconds = number(clip.item, "card_seconds", 0)
            made.append((out, clip.start, min(frames, max(round(seconds * FPS), 1)) if seconds else frames))
    return made


def build(project, music=None, on_beat=None, opening=None):
    """Build the project. music is a song, on_beat cuts on every Nth of its beats, opening is a sound for the start."""
    rows, options = read_shots(project), settings.load(project)
    check(project, rows, music, on_beat, opening)
    file, final = next_version(project)
    with replacing(file, final) as folder:
        kept = Kept(project)
        voice = place_voice(project, rows, folder)
        items = plan(project, rows, voice.item["length"] if voice else 0.0)
        if not items:
            raise Problem("no clips to build from")
        if on_beat:
            snap(items, project, beat_times(music), on_beat)
        if voice and voice.item["length"] > voice_room(items) and any(i["kind"] == "talk" for i in items):
            print(
                f"CHECK the voiceover is {voice.item['length']:.1f}s but has only {voice_room(items):.1f}s before the next "
                "talking clip, so two voices will overlap; give the broll shots more seconds"
            )
        write_csv(
            project / "plan.csv",
            ["file", "seconds", "kind", *EDITS],
            [[i["file"], round(i["seconds"], 2), i["kind"], *(i.get(c) or "" for c in EDITS)] for i in items],
        )

        video = fit_clips(project, items, folder, kept, options.clips_at_once)
        talks = [clip for clip in video if clip.item["kind"] == "talk"]
        if voice:
            voice.start = next((clip.start for clip in video if clip.item["kind"] == "broll"), 0)
        spoken = [*talks, voice] if voice else talks
        lines = captions(project, spoken, kept, options)
        total = max(clip.start + clip.frames for clip in [*video, *spoken])

        tracks = []
        if music:
            song = folder / "music.wav"
            music_track(music, [(clip.file, clip.start) for clip in spoken], total, song)
            tracks.append(("Music", True, [(song, 0, total)]))
        if opening:
            sound = folder / "opening.wav"
            ffmpeg("-i", opening, "-ar", "48000", "-ac", "2", sound)
            tracks.append(("Opening sound", True, [(sound, 0, max(int(duration(sound) * FPS), 1))]))
        tracks += [
            ("Voiceover", True, on_track([voice] if voice else [])),
            ("Voice", True, on_track(talks)),
            ("Video", False, on_track(video)),
            ("Cards", False, make_cards(video, folder, options)),
        ]
        write_srt(folder / "captions.srt", lines)
        # the project names the clips where they will be once the folder is in place
        write_project(
            folder / file.name,
            [(name, audio, [(final / f.name, *when) for f, *when in clips]) for name, audio, clips in tracks],
            final / "captions.srt",
        )
    kept.drop_unused()
    print(f"\nTotal {total / FPS:.1f}s\nOpen {file} in Kdenlive. Read every caption before exporting.")
    return file


def on_track(clips):
    return [(clip.file, clip.start, clip.frames) for clip in clips]
