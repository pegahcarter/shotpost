"""Makes a cover picture from a frame of the video and a title."""

import dataclasses
import json
import math
import pathlib
import tempfile

from .. import settings
from ..cards import SIZES, card, font
from ..errors import Problem
from ..media import ffmpeg
from .build import TIMELINE
from .folder import read_shots
from .render import current

CHOICES, ACROSS = 12, 4  # frames on the sheet to choose from
SHORT = 1080  # a cover's short side, whatever the size of the video, because covers are shown small
TITLE_TOP = {False: 330, True: 120}  # in a vertical one, inside the 3:4 middle that Instagram shows on a profile


def frame(folder, video, seconds, fmt, out):
    """Write, in the size of a cover, the frame that plays at a moment of the video, without its card and captions."""
    at = round(seconds * fmt.fps)
    clip, start = next(((clip, start) for clip, start, frames in video if start <= at < start + frames), (None, 0))
    if not clip:
        raise Problem(
            f"cover_at {seconds:g} is not in the video. Its clips end at {sum(v[2] for v in video) / fmt.fps:.1f}s"
        )
    # half a frame early, so that rounding can't give the next one
    size = f"scale={fmt.width}:{fmt.height}"
    ffmpeg(
        "-ss", max((at - start - 0.5) / fmt.fps, 0), "-i", folder / clip, "-frames:v", 1, "-vf", size, "-update", 1, out
    )


def choices(folder, video, fmt, out):
    """Write a sheet of frames spread over the video, each with its time."""
    from PIL import Image, ImageDraw

    total = sum(frames for *_, frames in video) / fmt.fps
    small = fmt.width // 4, fmt.height // 4
    sheet = Image.new("RGB", (small[0] * ACROSS, small[1] * math.ceil(CHOICES / ACROSS)))
    with tempfile.TemporaryDirectory() as tmp:
        for n in range(CHOICES):
            at, picture = int((n + 0.5) * total / CHOICES * 10) / 10, pathlib.Path(tmp) / f"{n}.png"
            frame(folder, video, at, fmt, picture)
            with Image.open(picture) as img:
                corner = n % ACROSS * small[0], n // ACROSS * small[1]
                sheet.paste(img.convert("RGB").resize(small), corner)
            where = corner[0] + 14, corner[1] + 10
            ImageDraw.Draw(sheet).text(
                where, f"{at:g}", font=font(40), fill="white", stroke_width=4, stroke_fill="black"
            )
    sheet.save(out, quality=88)


def cover(project):
    """Write cover.jpg, or a sheet of frames to choose from while cover_at is not set. Returns the file."""
    from PIL import Image

    options = settings.load(project)
    fmt = dataclasses.replace(options.format, short=SHORT)
    _, folder = current(project)
    video = json.loads((folder / TIMELINE).read_text("utf-8"))["tracks"]["Video"]
    if options.cover_at < 0:
        out = project / "cover_choices.jpg"
        choices(folder, video, fmt, out)
        print(
            f"Wrote {out}. Pick a frame, set cover_at in {project / settings.FILE} to its number, and run this again."
        )
        return out
    first = next((shot["card"] for shot in read_shots(project) if shot.get("card")), "")
    title, out = options.cover_title or first, project / "cover.jpg"
    with tempfile.TemporaryDirectory() as tmp:
        picture, text = pathlib.Path(tmp) / "frame.png", pathlib.Path(tmp) / "title.png"
        frame(folder, video, options.cover_at, fmt, picture)
        with Image.open(picture) as img:
            made = img.convert("RGBA")
        if title:
            card(
                text,
                title,
                options.card_color,
                options.card_background,
                fmt,
                top=TITLE_TOP[fmt.horizontal],
                larger=1.35 * options.card_size / SIZES[0],
                text_color=options.card_text_color,
            )
            with Image.open(text) as img:
                made.alpha_composite(img)
        made.convert("RGB").save(out, quality=93)
    print(f"Wrote {out}" + ("" if title else ", without a title: set cover_title to add one"))
    return out
