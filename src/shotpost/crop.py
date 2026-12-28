"""Clips in the shape of the video, from photos and from clips that are wider."""

import io
import itertools
import pathlib
import tempfile

from . import person
from .errors import Problem, missing
from .media import PHOTO, PHOTO_SECONDS, VIDEO, ffmpeg, is_photo, shape, too_tall, too_wide
from .shotlist import place

MOVES_PER_SECOND = 60
BLUR = 40  # pixels in a 1080p video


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


def still(path, seconds, crop, out, fmt):
    """Write a photo as a silent clip that fills the frame, or whole over a blurred copy of itself if it is too tall."""
    from PIL import Image, ImageFilter, ImageOps

    share, frames = place(path, crop), round(seconds * fmt.fps)
    size, middle = (fmt.width, fmt.height), (0.5 if share is None else share, 0.5)
    photo = open_photo(path)
    img = ImageOps.fit(photo, size, Image.Resampling.LANCZOS, centering=middle)
    if too_tall(photo.size, fmt):
        whole = ImageOps.contain(photo, size, Image.Resampling.LANCZOS)
        img = img.filter(ImageFilter.GaussianBlur(BLUR * fmt.scale))
        img.paste(whole, ((size[0] - whole.width) // 2, 0))
    with tempfile.TemporaryDirectory() as tmp:
        frame = pathlib.Path(tmp) / "photo.png"
        img.save(frame)
        ffmpeg(
            "-loop",
            "1",
            "-framerate",
            fmt.fps,
            "-i",
            frame,
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-frames:v",
            frames,
            "-t",
            frames / fmt.fps,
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


def narrow(path, crop, out, fmt):
    """Write a copy of a wider clip in the shape of fmt, with its length, frame rate and sound kept. Returns a note."""
    (w, h), width, height = shape(path), fmt.width, fmt.height
    wide = max(round(w * height / h / 2) * 2, width)

    def left(share):
        return min(max(round(share * wide - width / 2), 0), wide - width)

    share, note, commands = place(path, crop), "", ""
    if share is not None:
        first = round((wide - width) * share)
    else:
        spots = person.follow(path, fmt)
        if not spots:
            note, spots = "nobody in view, cropped to the middle; set crop to move it", [(0.0, 0.5)]
        first, commands = left(spots[0][1]), moves(spots, left)
    with tempfile.TemporaryDirectory() as tmp:
        video = f"scale={wide}:{height}:flags=lanczos,"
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
            f"{video}crop={width}:{height}:{first}:0,setsar=1",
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


def make_vertical(sources, crop, folder, fmt):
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
        if not is_photo(path) and not too_wide(path, fmt):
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
            still(path, PHOTO_SECONDS, crop, out, fmt)
            note = f"photo, {PHOTO_SECONDS}s"
        else:
            note = narrow(path, crop, out, fmt) or "done"
        print(f"{out}: {note}", flush=True)
