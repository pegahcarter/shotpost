"""Fits the clips of a plan.csv and joins them, without a project."""

from .beats import beat_times, snap
from .errors import Problem
from .files import need_files, read_csv
from .fit import fit
from .media import FPS, duration, ffmpeg
from .shotlist import check_edits, check_kinds


def share_rest(rows, total):
    """Give the rows whose seconds are "fill" what the others leave of total."""
    fills = [r for r in rows if r["seconds"] == "fill"]
    if not fills:
        return
    if total is None:
        raise Problem('"fill" rows need --total')
    left = total - sum(float(r["seconds"]) for r in rows if r["seconds"] != "fill")
    if left <= 0:
        raise Problem("fixed rows already use the whole --total")
    frames = round(left * FPS)
    for i, r in enumerate(fills):
        r["seconds"] = (frames // len(fills) + (i < frames % len(fills))) / FPS


def join(clips, music, out):
    """Write the clips one after the other to out, with the song under them if there is one.
    A song shorter than the clips starts over."""
    listing = out.with_name("list.txt")
    listing.write_text("".join("file '{}'\n".format(str(p.absolute()).replace("'", r"'\''")) for p in clips))
    ffmpeg("-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", out)
    if music:
        mixed = out.with_name("mixed.mp4")
        ffmpeg(
            "-i",
            out,
            "-stream_loop",
            "-1",
            "-i",
            music,
            "-filter_complex",
            "[1:a]volume=0.25[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
            "-map",
            "0:v",
            "-map",
            "[a]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            mixed,
        )
        mixed.replace(out)


def montage(plan, folder, total=None, music=None, on_beat=2):
    """Fit every clip of plan, a CSV file, into folder and join them there as preview.mp4."""
    rows = check_kinds(read_csv(plan), "file", ("talk", "broll", "photo"))
    check_edits(rows, "file")
    need_files([plan.parent / r["file"] for r in rows] + ([music] if music else []))
    share_rest(rows, total)
    if music:
        snap(rows, plan.parent, beat_times(music), on_beat)
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for n, r in enumerate(rows, 1):
        src = plan.parent / r["file"]
        out = folder / f"{n:02d}_{src.stem}.mp4"
        speed, note = fit(src, float(r["seconds"]), r["kind"], out, r)
        made.append(out)
        print(f"{out.name}: {duration(out):.2f}s at {speed:.2f}x {note}", flush=True)
    preview = folder / "preview.mp4"
    join(made, music, preview)
    print(f"{preview.name}: {duration(preview):.2f}s")
