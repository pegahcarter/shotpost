"""Copies a shoot's files into a project and notes which shot each one is."""

import filecmp
import pathlib
import re
import shutil
import subprocess
import tempfile
import zipfile

from .. import crop, settings, words
from ..errors import Problem
from ..media import PHOTO, PHOTO_SECONDS, SOUND, VIDEO, ffprobe, is_photo
from .folder import read_shots, write_clips

MEDIA = VIDEO | PHOTO | SOUND
HDR = "arib-std-b67", "smpte2084"
SURE = 0.6  # how alike the script and the words in a clip have to be to suggest that shot


def usable(name):
    return pathlib.PurePath(name).suffix.lower() in MEDIA | {".zip"}


def gather(sources, scratch):
    """The files in sources that can be used. Zip files are unpacked in scratch."""
    for i, src in enumerate(sources):
        if src.suffix.lower() == ".zip":
            dest = scratch / str(i)
            with zipfile.ZipFile(src) as z:
                z.extractall(dest)
            src = dest
        if not src.exists():
            raise Problem(f"{src} does not exist")
        for p in [src] if src.is_file() else sorted(src.rglob("*")):
            if not p.is_file() or p.name.startswith("."):
                continue
            if p.suffix.lower() in MEDIA:
                yield p
            else:
                print(f"NOT USED {p.name}: only {', '.join(sorted(MEDIA))} files are read")


def probe(path):
    if is_photo(path):
        return {"format": {"duration": PHOTO_SECONDS}, "streams": []}
    return ffprobe(path, "-show_entries", "format=duration:format_tags=creation_time:stream=codec_type,color_transfer")


def play(path, scratch):
    if is_photo(path):
        path, photo = scratch / "photo.mp4", path
        crop.still(photo, PHOTO_SECONDS, "", path)
    subprocess.run(["ffplay", "-v", "error", "-autoexit", "-x", "360", "-y", "640", str(path)])


def guess(path, rows, heard):
    """The number of the shot that path most likely is, or 0."""
    if is_photo(path):
        return next((i for i, r in enumerate(rows, 1) if r["kind"] == "photo"), 0)
    scored = [(words.likeness(heard, r["script"]), i) for i, r in enumerate(rows, 1) if r.get("script") and heard]
    score, best = max(scored, default=(0, 0))
    return best if score >= SURE else 0


def free(path, row, clips):
    """Whether row can take path without a question. A second take can't: only the person knows which one is best."""
    return fits(path, row) and (row["kind"] == "broll" or not clips.get(row["name"]))


def fits(path, row):
    return not is_photo(path) or row["kind"] in ("photo", "broll")


def ask(path, rows, likely, scratch):
    """The row the person picks for path, or None to skip it."""
    menu = "\n".join(f"  {i}. {r['name']} ({r['kind']})" for i, r in enumerate(rows, 1))
    hint = f", Enter = {rows[likely - 1]['name']}" if likely else ""
    while True:
        try:
            answer = input(f"  shot number (p = play, s = skip, ? = list{hint}): ").strip().lower() or str(likely or "")
        except EOFError:
            raise Problem(
                f"Nobody is here to say which shot {path} is. Run: shotpost import PROJECT {path} --shot NAME"
            )
        if answer == "?":
            print(menu)
        elif answer == "p":
            play(path, scratch)
        elif answer == "s":
            return None
        elif answer.isdigit() and 1 <= int(answer) <= len(rows):
            if fits(path, rows[int(answer) - 1]):
                return rows[int(answer) - 1]
            print("  a photo can only be a photo or broll shot")


def chosen(rows, shot, clips):
    """The row named shot, if every clip can be used for it."""
    row = next((r for r in rows if r["name"] == shot), None)
    if not row:
        raise Problem(f"{shot} is not in {settings.FILE}. The shots are {', '.join(r['name'] for r in rows)}")
    if len(clips) > 1 and row["kind"] != "broll":
        raise Problem(f"{shot} takes one clip, because it is a {row['kind']} shot, and there are {len(clips)}")
    for path in clips:
        if not fits(path, row):
            raise Problem(f"{path.name} is a photo, which can only be a photo or broll shot")
    return row


def add(project, path, rows, row, clips):
    """Copy path into the project as a clip of row, and note it in clips, {shot: [file in raw]}."""
    raw = project / "raw"
    number = max((int(m[1]) for m in (re.search(r"_(\d+)$", p.stem) for p in raw.iterdir()) if m), default=0) + 1
    name = f"{rows.index(row) + 1:02d}_{row['name']}_{number:03d}{path.suffix.lower()}"
    shutil.copy2(path, raw / name)
    kept = clips.get(row["name"], [])
    if row["kind"] != "broll":  # one clip per shot, the last one picked; broll shots keep every clip
        for old in kept:
            print(f"  takes the place of {old}, which stays in {raw} but is no longer used")
        kept = []
    clips[row["name"]] = [*kept, name]
    write_clips(project, clips)  # after every answer, so stopping halfway keeps the ones given


def import_clips(project, sources, shot=None, replace=False, auto=False):
    """Add clips to the project. Asks which shot each one is, unless shot names the one for all of them. With auto it
    asks only about the clips whose folder and words don't say it."""
    rows, options = read_shots(project), settings.load(project)
    raw = project / "raw"
    raw.mkdir(exist_ok=True)
    clips = {} if replace else {r["name"]: r["clips"] for r in rows if r["clips"]}
    with tempfile.TemporaryDirectory() as tmp:
        scratch = pathlib.Path(tmp)
        found = [(probe(p), p) for p in gather(sources, scratch)]
        found.sort(key=lambda c: (is_photo(c[1]), c[0]["format"].get("tags", {}).get("creation_time", ""), c[1].name))
        if not found:
            raise Problem("no video, audio or photo files found")
        row = chosen(rows, shot, [path for _, path in found]) if shot else None
        for n, (meta, path) in enumerate(found, 1):
            print(f"\n[{n}/{len(found)}] {path.name}, {float(meta['format']['duration']):.1f}s")
            known = [
                name
                for name, files in clips.items()
                if any((raw / f).exists() and filecmp.cmp(path, raw / f, shallow=False) for f in files)
            ]
            if known:
                print(f"  already imported as {known[0]}")
                continue
            if any(s.get("color_transfer") in HDR for s in meta["streams"]):
                print("  WARNING this clip is HDR and will look washed out; turn HDR video off on the phone")
            if not shot:
                row = next((r for r in rows if auto and r["name"] == path.parent.name and free(path, r, clips)), None)
            if not row:
                sound = any(s["codec_type"] == "audio" for s in meta["streams"])
                heard = (
                    " ".join(w for *_, w in words.transcribe(path, "", options.speech_model, options.language))
                    if sound
                    else ""
                )
                if heard:
                    print(f'  heard: "{heard[:90]}"')
                likely = guess(path, rows, heard)
                if auto and heard and likely and free(path, rows[likely - 1], clips):
                    row = rows[likely - 1]
                else:
                    row = ask(path, rows, likely, scratch)
            if row:
                print(f"  used for {row['name']}")
                add(project, path, rows, row, clips)
    lacking = [r["name"] for r in rows if r["kind"] != "photo" and not clips.get(r["name"])]
    print(
        f"\n{sum(map(len, clips.values()))} clips in this project, kept in {raw}."
        + (f" No clip for: {', '.join(lacking)}" if lacking else "")
    )
