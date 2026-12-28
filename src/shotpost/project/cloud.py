"""Takes new footage from a cloud folder and puts the finished video in it, with rclone.

The folder has the footage in "raw" and gets the video in "finished".
"""

import json
import shutil

from .. import settings
from ..errors import Problem
from ..files import save
from ..media import run
from .importing import import_clips, usable
from .render import render

RECORD = "cloud.json"  # in the cache folder: the footage taken so far, and the video as it was uploaded


def rclone(*args):
    return run("rclone", *args).stdout


def listed(folder, *args):
    """What is in a cloud folder, {path: [size, time]}, or None if it can't be found."""
    try:
        found = json.loads(rclone("lsjson", "--files-only", *args, "--", folder))
    except Problem as e:
        if "directory not found" in str(e):
            return None
        raise
    return {file["Path"]: [file["Size"], file["ModTime"]] for file in found}


class Cloud:
    def __init__(self, project):
        self.project, self.name = project, project.resolve().name
        self.folder = settings.load(project).cloud_folder.replace("{project}", self.name).rstrip("/")
        if not self.folder:
            raise Problem(
                f"{project / settings.FILE} has no cloud_folder. It looks like "
                'cloud_folder = "gdrive:Videos/{project}", with the name you gave the account in: rclone config'
            )
        self.record = project / "cache" / RECORD
        noted = json.loads(self.record.read_text("utf-8")) if self.record.exists() else {}
        self.taken, self.uploaded = noted.get("taken", {}), noted.get("uploaded")

    def note(self):
        self.record.parent.mkdir(exist_ok=True)
        save(self.record, json.dumps({"taken": self.taken, "uploaded": self.uploaded}, indent=1).encode())

    def take(self):
        """Import the footage that wasn't taken before. An import that stops halfway starts again without
        downloading twice."""
        source, scratch = f"{self.folder}/raw", self.project / "cache" / "footage"
        there = listed(source, "--recursive")
        if there is None:
            raise Problem(
                f"rclone finds no folder {source}. Check the name with: rclone lsd {self.folder}. If the folder does "
                "exist, the account in rclone may only be allowed to see files that rclone made (the scope drive.file)"
            )
        new = {path: seen for path, seen in there.items() if usable(path) and self.taken.get(path) != seen}
        if not new:
            print(f"No new footage in {source}.")
            return
        print(f"Downloading {len(new)} files, {sum(size for size, _ in new.values()) / 1e6:.0f} MB, from {source}")
        scratch.mkdir(parents=True, exist_ok=True)
        wanted = scratch.with_name("footage.txt")
        wanted.write_text("".join(f"{path}\n" for path in new), "utf-8")
        rclone("copy", "--files-from-raw", wanted, "--", source, scratch)
        import_clips(self.project, [scratch / path for path in new], auto=True)
        self.taken |= new
        self.note()
        shutil.rmtree(scratch)
        wanted.unlink()

    def give(self, video):
        """Upload the video. It takes the place of the one uploaded before, and of no other."""
        folder, name = f"{self.folder}/finished", f"{self.name}.mp4"
        there = (listed(folder) or {}).get(name)
        if there and there != self.uploaded:
            raise Problem(
                f"{folder}/{name} is not the video that shotpost uploaded, so it stays. Rename it there and run this "
                f"again. The new video is {video}"
            )
        print(f"Uploading {video.stat().st_size / 1e6:.0f} MB to {folder}/{name}")
        rclone("copyto", "--", video, f"{folder}/{name}")
        self.uploaded = listed(folder)[name]
        self.note()


def make(project):
    """Take new footage from the cloud folder, make the video, and upload it. Returns its path."""
    cloud = Cloud(project)
    cloud.take()
    video = render(project)
    cloud.give(video)
    return video
