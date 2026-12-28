"""The settings of one clip, from shotpost.toml or a row of plan.csv."""

import re

from .errors import Problem

# the optional settings and the kinds of clip they work on
EDITS = {
    "crop": ("talk", "broll", "photo"),
    "uncut": ("talk",),
    "remove": ("talk",),
    "max_speed": ("broll",),
    "from": ("broll",),
}


def check_kinds(rows, name, allowed):
    """Tidy each row's kind and stop at an unknown one, which would otherwise lose the clip or its sound.
    name is the column that names the row in the message."""
    for r in rows:
        kind = r["kind"] = (r["kind"] or "").strip().lower()
        if kind not in allowed:
            raise Problem(f'{r[name]}: kind is "{kind}", but it must be one of {", ".join(allowed)}')
    return rows


def check_edits(rows, name):
    """Stop at a setting that can't be read, before any clip is made, and report the ones that do nothing.
    name is as in check_kinds."""
    for r in rows:
        for column, kinds in EDITS.items():
            if r.get(column) and r["kind"] not in kinds:
                print(f"NOTE {r[name]}: {column} has no effect on a {r['kind']} clip")
        for column in ("uncut", "from"):
            if number(r, column, 0, r[name]) < 0:
                raise Problem(f"{r[name]}: {column} can't be less than 0")
        for column in ("seconds", "weight") if r["kind"] == "broll" else ("seconds",):
            if r.get(column) != "fill" and number(r, column, 1, r[name]) <= 0:
                raise Problem(f"{r[name]}: {column} has to be more than 0")
        if number(r, "max_speed", 1, r[name]) < 1:
            print(f"NOTE {r[name]}: max_speed below 1 has no effect, clips are never slowed down")
        place(r[name], r.get("crop"))
        removed(r.get("remove"), r[name])


def number(row, column, blank, where=""):
    """The number in a cell, or blank if the cell is empty. where names the row in the message."""
    try:
        return float(row.get(column) or blank)
    except ValueError:
        raise Problem(f'{where and where + ": "}{column} "{row[column]}" should be a number')


def place(where, crop):
    """A crop setting as a share from 0 to 1, or None when it is blank."""
    text = str(crop or "").strip()
    if not text:
        return None
    try:
        share = float(text) / 100
    except ValueError:
        share = -1
    if not 0 <= share <= 1:
        raise Problem(f'{where}: crop is "{crop}", but it must be blank or a number from 0 to 100')
    return share


def removed(text, where=""):
    """The (start, end) pairs in a remove cell. where names the row in the message."""
    second = r"(\d+\.?\d*|\.\d+)"
    pairs = [re.fullmatch(rf"{second}(?:-|\.\.){second}", part) for part in (text or "").split()]
    if not all(p and float(p[1]) < float(p[2]) for p in pairs):
        raise Problem(f'{where and where + ": "}remove "{text}" should look like 2-6.6 or 2..6.6, in seconds')
    return [(float(p[1]), float(p[2])) for p in pairs]
