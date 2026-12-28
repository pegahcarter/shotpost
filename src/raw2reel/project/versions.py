"""Puts a finished build in place without losing the last one or changes made to it in Kdenlive."""

import contextlib
import hashlib
import itertools
import shutil

RECORD = "written.sha256"  # in a build folder: the project file as the build left it


def captions_of(project_file):
    return project_file.with_name(project_file.name + ".srt")


def fingerprint(project_file):
    both = project_file, captions_of(project_file)
    return hashlib.sha256(b"".join(f.read_bytes() for f in both if f.exists())).hexdigest()


def beside(build, ending):
    return build.with_name(build.name + ending)


def next_version(project):
    """(Kdenlive file, folder of the clips it plays) for the next build: video.kdenlive and build, or video-2.kdenlive
    and build-2 if video.kdenlive isn't exactly as a build left it, and so on."""
    for n in itertools.count(1):
        tail = f"-{n}" if n > 1 else ""
        file, build = project / f"{project.resolve().name}{tail}.kdenlive", project / f"build{tail}"
        if beside(build, ".old").exists() and not build.exists():  # a build stopped between its two renames
            beside(build, ".old").rename(build)
        record = build / RECORD
        if not file.exists() or (record.exists() and record.read_text() == fingerprint(file)):
            return file, build
        print(f"{file.name} may have changes made in Kdenlive, so it and its clips in {build.name} stay as they are")


@contextlib.contextmanager
def replacing(file, build):
    """A new folder to build in, which takes the place of build at the end. If the build fails, the last one stays.
    The new folder has to get a project with file's name and its captions."""
    part, old = beside(build, ".part"), beside(build, ".old")
    for leftover in (part, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    part.mkdir()
    yield part
    if build.exists():
        build.rename(old)
    part.rename(build)
    (build / file.name).replace(file)
    shutil.copy2(build / "captions.srt", captions_of(file))
    (build / RECORD).write_text(fingerprint(file))
    if old.exists():
        shutil.rmtree(old)
