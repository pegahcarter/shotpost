"""Text cards that lie over the picture."""

import subprocess

from .errors import Problem
from .media import H, W

SIZES = 72, 58, 34  # the heading, the text under it and any small print
TOP, WIDEST = 170, 900


def font(size):
    from PIL import ImageFont

    try:
        path = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"], capture_output=True, text=True).stdout
    except FileNotFoundError:  # no fontconfig, as on most Macs and on Windows
        path = ""
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


def check_color(color, where):
    from PIL import ImageColor

    try:
        ImageColor.getrgb(color)
    except ValueError:
        raise Problem(f'{where}: card_color "{color}" should be a color such as #C2410C')


def wrap(draw, text, face):
    lines = [""]
    for word in text.split():
        trial = f"{lines[-1]} {word}".strip()
        if draw.textlength(trial, font=face) > WIDEST and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = trial
    return lines


def card(path, text, color, background):
    """Write a transparent picture with text in the top third. " | " in text ends the heading and each part after it."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw, middle, y = ImageDraw.Draw(img), W / 2, TOP
    for n, part in enumerate(part.strip() for part in text.split("|")):
        size = SIZES[min(n, len(SIZES) - 1)]
        face, step = font(size), int(size * 1.3)
        lines = wrap(draw, part, face)
        half = max(draw.textlength(line, font=face) for line in lines) / 2 + 30
        draw.rounded_rectangle(
            (middle - half, y - 14, middle + half, y + step * len(lines) + 8), 18, fill=background if n else color
        )
        for line in lines:
            draw.text((middle, y), line, font=face, fill="white", anchor="ma", stroke_width=3, stroke_fill="black")
            y += step
        y += 40
    img.save(path)
