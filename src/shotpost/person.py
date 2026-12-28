"""Finds the person in a clip and the crop that follows them."""

import contextlib
import hashlib
import itertools
import os
import re
import subprocess
import sys
import threading
import urllib.request

from .errors import Problem, missing
from .files import CACHE, save
from .media import ffmpeg, shape

SAMPLE_FPS, SAMPLE_W = 5, 640  # frames the person finder looks at
SLACK = 0.10  # the crop stays still for drifts up to this share of its width, if head and hands stay in
POSE_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/"
    "float16/1/pose_landmarker_full.task"
)
POSE_SHA256 = "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1"
_stderr = dict(lock=threading.Lock(), hiding=0, saved=None)


def pose_model():
    f = CACHE / "pose_landmarker_full.task"
    if not f.exists() or hashlib.sha256(f.read_bytes()).hexdigest() != POSE_SHA256:
        try:
            data = urllib.request.urlopen(POSE_URL, timeout=60).read()
        except OSError as e:
            raise Problem(f"could not download the pose model ({e}); try again online, or set a fixed crop")
        if hashlib.sha256(data).hexdigest() != POSE_SHA256:
            raise Problem("the downloaded pose model is not the expected file")
        f.parent.mkdir(parents=True, exist_ok=True)
        save(f, data)
    return f


@contextlib.contextmanager
def quiet():
    """Hide the hundreds of log lines mediapipe's C++ code writes to stderr. That is one stream for the whole
    process, so with several clips at once the first to start hides it and the last to finish brings it back."""
    with _stderr["lock"]:
        if not _stderr["hiding"]:
            sys.stderr.flush()
            _stderr["saved"], null = os.dup(2), os.open(os.devnull, os.O_WRONLY)
            os.dup2(null, 2)
            os.close(null)
        _stderr["hiding"] += 1
    try:
        yield
    finally:
        with _stderr["lock"]:
            _stderr["hiding"] -= 1
            if not _stderr["hiding"]:
                os.dup2(_stderr["saved"], 2)
                os.close(_stderr["saved"])


def subject(points, half):
    """(lowest, best, highest) place to center a crop that reaches half to each side.

    Between lowest and highest the head and hands stay in view, or the head alone if they are too far apart.
    """

    def xs(*spots):
        return [min(max(x, 0), 1) for x in spots]

    head = xs(*(points[i].x for i in (0, 7, 8)))
    # one forearm past each wrist, to include what the hand is holding or pouring into
    hands = [
        x
        for e, w in ((points[13], points[15]), (points[14], points[16]))
        if w.visibility >= 0.5
        for x in xs(w.x, 2 * w.x - e.x)
    ]
    everything = head + hands + xs(points[11].x, points[12].x)
    best = (min(everything) + max(everything)) / 2
    for group in (head + hands, head):
        low, high = max(group) - half * 0.9, min(group) + half * 0.9
        if low <= high:
            return low, min(max(best, low), high), high
        best = (min(group) + max(group)) / 2
    return best, best, best


def pose_finder():
    try:
        from mediapipe.tasks.python import BaseOptions, vision
    except ImportError:
        raise missing("Following a person (or set a fixed crop)", "person")
    options = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(pose_model())), running_mode=vision.RunningMode.VIDEO
    )
    with quiet():
        try:
            return vision.PoseLandmarker.create_from_options(options)
        except OSError as e:  # mediapipe loads these system libraries even though it runs on the processor
            failed = e
    raise Problem(f"mediapipe could not start ({failed}). On Debian or Ubuntu run: sudo apt install libegl1 libgles2")


def sightings(path, half):
    """([second], [(lowest, best, highest)], number of frames looked at) for the frames that show a person.
    half is half the crop's width as a share of the picture's."""
    finder, times, found, count = pose_finder(), [], [], 0
    import mediapipe as mp  # after pose_finder, which says so when it is not installed
    import numpy as np

    w, h = shape(path)
    sw, sh = SAMPLE_W, round(SAMPLE_W * h / w)
    reader = subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-an",
            "-vf",
            f"fps={SAMPLE_FPS},scale={sw}:{sh}",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ],
        stdout=subprocess.PIPE,
    )
    with quiet(), finder:
        while len(raw := reader.stdout.read(sw * sh * 3)) == sw * sh * 3:
            frame = np.frombuffer(raw, np.uint8).reshape(sh, sw, 3).copy()
            poses = finder.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=frame), count * 1000 // SAMPLE_FPS
            ).pose_landmarks
            if poses:
                times.append(count / SAMPLE_FPS)
                found.append(subject(poses[0], half))
            count += 1
    if reader.wait():
        raise Problem(f"could not read {path}")
    return times, found, count


def cuts(path):
    """The seconds at which the picture jumps to another shot."""
    log = ffmpeg(
        "-i", path, "-an", "-vf", "scale=320:-2,select='gt(scene,0.4)',metadata=print:file=-", "-f", "null", "-"
    ).stdout
    return [float(x) for x in re.findall(r"pts_time:([\d.]+)", log)]


def steady(low, best, high, slack):
    """Crop centers that stay still while the person drifts less than slack, and ease over when they move more."""
    import numpy as np

    low, best, high = (
        np.array([np.median(x[max(i - 2, 0) : i + 3]) for i in range(len(x))]) for x in (low, best, high)
    )
    at, held = (best.min() + best.max()) / 2, []
    for lowest, highest in zip(np.maximum(low, best - slack), np.minimum(high, best + slack)):
        at = min(max(at, lowest), highest)
        held.append(at)
    window = np.hanning(9)
    return [float(x) for x in np.convolve(np.pad(held, 3, mode="edge"), window[1:-1] / window.sum(), "valid")]


def follow(path, fmt):
    """[(second, crop center as a share of the width)] at SAMPLE_FPS, or [] with nobody in view."""
    w, h = shape(path)
    half = h * fmt.width / fmt.height / w / 2
    times, found, count = sightings(path, half)
    if not found:
        return []
    import numpy as np

    times, found, ticks, spots = np.array(times), np.array(found), np.arange(count) / SAMPLE_FPS, []
    for start, end in itertools.pairwise([0.0, *cuts(path), float("inf")]):
        shot, hits = ticks[(ticks >= start) & (ticks < end)], (times >= start) & (times < end)
        if not len(shot) or not hits.any():
            spots.append((start, 0.5))
            continue
        centers = steady(*(np.interp(shot, times[hits], column) for column in found[hits].T), SLACK * 2 * half)
        spots += [(start, centers[0]), *zip(map(float, shot), centers)]
        if end != float("inf"):
            spots.append((end - 0.001, centers[-1]))
    return spots
