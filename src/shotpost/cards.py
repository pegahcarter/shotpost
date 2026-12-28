"""Text cards that lie over the picture."""

import subprocess

from .errors import Problem
from .media import H, W

SIZES = 72, 58, 34  # the heading, the text under it and any small print
TOP, WIDEST = 170, 900
CAPTION_SIZE, CAPTION_EDGE, CAPTION_BOTTOM = 72, 6, 667  # about where the captions of the Kdenlive project are


def font(size, language="en"):
    """A bold font with the letters of the language."""
    from PIL import ImageFont

    try:
        match = ["fc-match", "-f", "%{file}", f"sans:bold:lang={language}"]
        names = [subprocess.run(match, capture_output=True, encoding="utf-8", errors="replace").stdout]
    except FileNotFoundError:  # no fontconfig, as on most Macs and on Windows
        names = []
    for name in [*names, "Arial Bold.ttf", "arialbd.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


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


def caption(path, text, language="en"):
    """Write a caption as a picture just large enough for it. Returns where its top left corner goes in the video."""
    from PIL import Image, ImageDraw

    face, edge = font(CAPTION_SIZE, language), CAPTION_EDGE
    lines = wrap(ImageDraw.Draw(Image.new("RGBA", (1, 1))), text, face)
    text = "\n".join(lines)
    left, top, right, bottom = ImageDraw.Draw(Image.new("RGBA", (1, 1))).multiline_textbbox(
        (0, 0), text, font=face, align="center", stroke_width=edge
    )
    size = int(right - left) + 2, int(bottom - top) + 2
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(img).multiline_text(
        (1 - left, 1 - top), text, font=face, align="center", fill="white", stroke_width=edge, stroke_fill="black"
    )
    img.save(path)
    return (W - size[0]) // 2, H - CAPTION_BOTTOM - size[1]


def card(path, text, color, background, top=TOP, larger=1):
    """Write a transparent picture with text from `top` down. " | " in text ends the heading and each part after it."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw, middle, y = ImageDraw.Draw(img), W / 2, top
    for n, part in enumerate(part.strip() for part in text.split("|")):
        size = round(SIZES[min(n, len(SIZES) - 1)] * larger)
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
