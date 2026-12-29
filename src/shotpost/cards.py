"""Text cards that lie over the picture."""

import subprocess

from .errors import Problem

# All of these are for a 1080p video, and grow with it.
SIZES = 72, 58, 34  # the heading, the text under it and any small print
TOP = {False: 170, True: 80}  # by whether the video is horizontal
CAPTION_SIZE, CAPTION_EDGE = 72, 6
CAPTION_BOTTOM = {False: 667, True: 90}  # as in the Kdenlive project; the apps cover the bottom of a vertical video
WIDEST = 5 / 6  # of the width of the video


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


def check_color(color, where, name="card_color"):
    from PIL import ImageColor

    try:
        ImageColor.getrgb(color)
    except ValueError:
        raise Problem(f'{where}: {name} "{color}" should be a color such as #C2410C')


def wrap(draw, text, face, widest):
    lines = []
    for given in text.strip().split("\n"):  # a line break in the text always ends a line
        lines.append("")
        for word in given.split():
            trial = f"{lines[-1]} {word}".strip()
            if draw.textlength(trial, font=face) > widest and lines[-1]:
                lines.append(word)
            else:
                lines[-1] = trial
    return lines


def caption(path, text, fmt, language="en"):
    """Write a caption as a picture just large enough for it. Returns where its top left corner goes in the video."""
    from PIL import Image, ImageDraw

    face, edge = font(round(CAPTION_SIZE * fmt.scale), language), round(CAPTION_EDGE * fmt.scale)
    lines = wrap(ImageDraw.Draw(Image.new("RGBA", (1, 1))), text, face, WIDEST * fmt.width)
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
    return (fmt.width - size[0]) // 2, fmt.height - round(CAPTION_BOTTOM[fmt.horizontal] * fmt.scale) - size[1]


def card(path, text, color, background, fmt, top=None, larger=1, text_color=""):
    """Write a transparent picture with text from `top` down. " | " in text ends the heading and each part after it.
    The text is white with a black outline, or plain text_color if one is given."""
    from PIL import Image, ImageDraw

    img, scale = Image.new("RGBA", (fmt.width, fmt.height), (0, 0, 0, 0)), fmt.scale
    draw, middle, y = ImageDraw.Draw(img), fmt.width / 2, (top or TOP[fmt.horizontal]) * scale
    edge = 0 if text_color else round(3 * scale)
    for n, part in enumerate(part.strip() for part in text.split("|")):
        size = round(SIZES[min(n, len(SIZES) - 1)] * larger * scale)
        face, step = font(size), int(size * 1.3)
        lines = wrap(draw, part, face, WIDEST * fmt.width)
        half = max(draw.textlength(line, font=face) for line in lines) / 2 + 30 * scale
        draw.rounded_rectangle(
            (middle - half, y - 14 * scale, middle + half, y + step * len(lines) + 8 * scale),
            18 * scale,
            fill=background if n else color,
        )
        for line in lines:
            draw.text(
                (middle, y),
                line,
                font=face,
                fill=text_color or "white",
                anchor="ma",
                stroke_width=edge,
                stroke_fill="black",
            )
            y += step
        y += 40 * scale
    img.save(path)
