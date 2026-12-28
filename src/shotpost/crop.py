"""Vertical clips from photos and from clips wider than 9:16."""

import io
import itertools
import pathlib
import tempfile

from . import person
from .errors import Problem, missing
from .media import FPS, PHOTO, PHOTO_SECONDS, VIDEO, H, W, ffmpeg, is_photo, shape, too_wide
from .shotlist import place

MOVES_PER_SECOND = 60


def open_photo(path):
    """The photo upright, in the sRGB colors that video uses."""
    from PIL import Image, ImageCms, ImageOps

    if path.suffix.lower() in (".heic", ".heif"):
        try:
            import pillow_heif
        except ImportError:
            raise missing("Reading an iPhone photo", "photos")
        pillow_heif.register_heif_opener()
    with Image.open(path) as img:
        icc = img.info.get("icc_profile")
        img = ImageOps.exif_transpose(img).convert("RGB")
    if icc:  # iPhone photos are Display P3
        img = ImageCms.profileToProfile(img, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
    return img


def still(path, seconds, crop, out):
    """Write a photo as a silent vertical clip, cropped to fill the frame."""
    from PIL import Image, ImageOps

    share, frames = place(path, crop), round(seconds * FPS)
    img = ImageOps.fit(
        open_photo(path), (W, H), Image.Resampling.LANCZOS, centering=(0.5 if share is None else share, 0.5)
    )
    with tempfile.TemporaryDirectory() as tmp:
        frame = pathlib.Path(tmp) / "photo.png"
        img.save(frame)
        ffmpeg(
            "-loop",
            "1",
            "-framerate",
            FPS,
            "-i",
            frame,
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-frames:v",
            frames,
            "-t",
            frames / FPS,
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,setsar=1",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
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


def moves(spots, left):
    """ffmpeg commands that move the crop along spots, as follow() gives them. left(share) is the crop's left edge."""
    lines, last = "", left(spots[0][1])
    for (t0, a), (t1, b) in itertools.pairwise(spots):
        steps = max(round((t1 - t0) * MOVES_PER_SECOND), 1)
        for i in range(1, steps + 1):
            x = left(a + (b - a) * i / steps)
            if x != last:
                lines += f"{t0 + (t1 - t0) * i / steps:.4f} crop x {x};\n"
                last = x
    return lines


def upright(path, crop, out):
    """Write a 9:16 copy of a wider clip with its length and sound kept. Returns a note."""
    w, h = shape(path)
    wide = max(round(w * H / h / 2) * 2, W)

    def left(share):
        return min(max(round(share * wide - W / 2), 0), wide - W)

    share, note, commands = place(path, crop), "", ""
    if share is not None:
        first = round((wide - W) * share)
    else:
        spots = person.follow(path)
        if not spots:
            note, spots = "nobody in view, cropped to the middle; set crop to move it", [(0.0, 0.5)]
        first, commands = left(spots[0][1]), moves(spots, left)
    with tempfile.TemporaryDirectory() as tmp:
        video = f"scale={wide}:{H}:flags=lanczos,"
        if commands:
            (pathlib.Path(tmp) / "moves.txt").write_text(commands, "utf-8")
            video += "sendcmd=f=moves.txt,"
        ffmpeg(
            "-i",
            path.resolve(),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            f"{video}crop={W}:{H}:{first}:0,setsar=1",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            out.resolve(),
            cwd=tmp,
        )
    return note


def make_vertical(sources, crop, folder):
    """Write a vertical copy of every wide clip and photo in sources, which are files and folders."""
    clips = [
        p
        for s in sources
        for p in (sorted(s.iterdir()) if s.is_dir() else [s])
        if not s.is_dir() or p.suffix.lower() in VIDEO | PHOTO
    ]
    folder.mkdir(parents=True, exist_ok=True)
    made = set()
    for path in clips:
        if not path.exists():
            raise Problem(f"{path} does not exist")
        if not is_photo(path) and not too_wide(path):
            print(f"{path.name}: already 9:16 or narrower, skipped")
            continue
        # a Live Photo is a picture and a video with the same name
        stem = f"{path.stem}{'_photo' if is_photo(path) else ''}"
        # clips from different folders can share a name too; casefold because Mac and Windows disks ignore case
        names = (stem if n == 1 else f"{stem}_{n}" for n in itertools.count(1))
        out = folder / f"{next(n for n in names if n.casefold() not in made)}.mp4"
        if out.resolve() == path.resolve():
            raise Problem(f"{path} would be overwritten; choose another --out")
        made.add(out.stem.casefold())
        if is_photo(path):
            still(path, PHOTO_SECONDS, crop, out)
            note = f"photo, {PHOTO_SECONDS}s"
        else:
            note = upright(path, crop, out) or "done"
        print(f"{out}: {note}", flush=True)
