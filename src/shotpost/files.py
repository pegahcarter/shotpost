"""Reading and writing files, and where shotpost keeps its own."""

import csv
import pathlib
import time
import uuid

from .errors import Problem

CACHE = pathlib.Path.home() / ".cache" / "shotpost"
CONFIG = pathlib.Path.home() / ".config" / "shotpost"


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
        for wait in (0.01, 0.05, 0.2, 1, None):  # Windows refuses while another writer or a virus scanner has path open
            try:
                part.replace(path)
                break
            except PermissionError:
                if wait is None:
                    raise
                time.sleep(wait)
    finally:
        part.unlink(missing_ok=True)


def read_csv(path):
    """The rows of a CSV file, also when a spreadsheet saved it with a byte order mark."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, skipinitialspace=True))
