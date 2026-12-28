"""Reading and writing files, and where raw2reel keeps its own."""

import csv
import io
import pathlib
import uuid

from .errors import Problem

CACHE = pathlib.Path.home() / ".cache" / "raw2reel"
CONFIG = pathlib.Path.home() / ".config" / "raw2reel"


def file_path(text):
    """A path from the command line, in full: ffmpeg would read a name such as 12:30.mp4 as a web address."""
    return pathlib.Path(text).absolute()


def need_files(paths):
    for path in paths:
        if not path.is_file():
            raise Problem(f"{path} does not exist")


def save(path, data):
    """Write data to path in one step, so nobody reads half a file, also when several writers save it at once."""
    part = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
    try:
        part.write_bytes(data)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def read_csv(path):
    """The rows of a CSV file, also when a spreadsheet saved it with a byte order mark."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, skipinitialspace=True))


def write_csv(path, header, rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    save(path, out.getvalue().encode())
