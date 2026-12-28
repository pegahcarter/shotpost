"""Captions: the words of a clip in short timed lines, and the file that holds them."""

import difflib

from .words import likeness, norm

CAPTION_MIN = 0.4  # seconds each caption is shown, at least
CAPTION_GAP = 0.4  # seconds of quiet that end a caption
CAPTION_WORDS = 4


def time_script(words, script):
    """The script's words with the times at which they were heard."""
    said = script.split()
    match = difflib.SequenceMatcher(
        None, [" ".join(norm(w)) for _, _, w in words], [" ".join(norm(w)) for w in said], autojunk=False
    )
    timed = []
    for _, a0, a1, b0, b1 in match.get_opcodes():
        if b0 == b1:
            continue
        if a1 - a0 == b1 - b0:
            timed += [(*words[a0 + k][:2], said[b0 + k]) for k in range(b1 - b0)]
            continue
        start = words[min(a0, len(words) - 1)][0]
        end = words[a1 - 1][1] if a1 > a0 else start
        step = (end - start) / (b1 - b0)
        timed += [(start + step * k, start + step * (k + 1), said[b0 + k]) for k in range(b1 - b0)]
    return timed


def group(words):
    """Lines of up to CAPTION_WORDS words, which also end at a pause and at the end of a sentence."""
    lines, line = [], []
    for word in words:
        if line and word[0] - line[-1][1] >= CAPTION_GAP:
            lines, line = [*lines, line], []
        line.append(word)
        if len(line) == CAPTION_WORDS or word[2].endswith((".", "?", "!")):
            lines, line = [*lines, line], []
    return [(line[0][0], line[-1][1], " ".join(w[2] for w in line)) for line in [*lines, line] if line]


def caption_lines(words, script, shot):
    """[(start, end, text)] for what was heard in a shot. The script's spelling is used if that is what was said."""
    if not words:
        print(f"CHECK {shot}: no speech found, so no captions")
        return []
    heard = " ".join(w for _, _, w in words)
    if not script:
        print(f'CHECK {shot}: unscripted, captions are what the speech model heard: "{heard}"')
    elif likeness(heard, script) < 0.8:
        print(
            f"CHECK {shot}: the speaker said something different from the script.\n  script: {script}\n  heard:  {heard}"
        )
    else:
        words = time_script(words, script)
    return group(words)


def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def spread(lines):
    """The (start, end, text) lines as they are shown: each for CAPTION_MIN seconds or more and none overlapping, so
    lines that start together are shown one after the other."""
    shown = []
    for start, end, text in sorted(lines, key=lambda line: line[0]):
        start = max(start, shown[-1][0] + CAPTION_MIN) if shown else start
        shown.append((start, max(end, start + CAPTION_MIN), text))
    ends = [min(end, later[0]) for (_, end, _), later in zip(shown, shown[1:])] + [end for _, end, _ in shown[-1:]]
    return [(start, end, text) for (start, _, text), end in zip(shown, ends)]


def write_srt(path, lines):
    """Write what spread() returns as a caption file."""
    blocks = [f"{n}\n{stamp(start)} --> {stamp(end)}\n{text}\n" for n, (start, end, text) in enumerate(lines, 1)]
    path.write_text("\n".join(blocks), "utf-8")
