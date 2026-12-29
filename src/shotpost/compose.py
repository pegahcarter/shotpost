"""Makes the finished video out of fitted clips, pictures that lie over them, captions and sound."""

import concurrent.futures
import dataclasses
import hashlib
import pathlib
import tempfile

from .cards import caption
from .media import Format, concat_list, ffmpeg

# Every part is encoded the same way and gets the same color tags, so that the parts can be joined without encoding again.
ENCODE = [
    *("-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"),
    *("-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"),
]
TAGS = "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709"


@dataclasses.dataclass
class Part:
    """One clip of the finished video. said is [(text of a caption, first frame, frame after the last)], counted from the
    start of the clip. over is the same with a picture, followed by (first frame of the whole card, its frames, the
    frames it fades out over). clip is None for a black picture."""

    fmt: Format
    clip: pathlib.Path | None
    frames: int
    over: list
    said: list

    def made_from(self):
        """Everything the part depends on."""
        files = [self.clip, *(picture for picture, *_ in self.over)]
        marks = [hashlib.sha256(f.read_bytes()).hexdigest() if f else "" for f in files]
        return (
            dataclasses.astuple(self.fmt),
            marks,
            self.frames,
            [when for _, *when in self.over],
            self.said,
            pathlib.Path(__file__).read_text("utf-8"),
        )


def within(pieces, start, frames):
    """The pieces, [(what, start, end)] in frames of the video, that show between start and start + frames."""
    cut = [(what, max(a - start, 0), min(b - start, frames)) for what, a, b in pieces]
    return [(what, a, b) for what, a, b in cut if a < b]


def parts(video, cards, captions, total, fmt, fades):
    """The Parts of a video. video and cards are [(file, start, frames)], captions [(start, end, text)] in seconds,
    fades {name of a card's picture: frames it fades out over}.
    If the sound goes on after the last clip, a black part follows."""
    over = [((file, start, frames, fades.get(file.name, 0)), start, start + frames) for file, start, frames in cards]
    said = [(text, round(start * fmt.fps), round(end * fmt.fps)) for start, end, text in captions]
    end = max((start + frames for _, start, frames in video), default=0)
    clips = [*video, (None, end, total - end)] if total > end else video
    return [
        Part(
            fmt,
            file,
            frames,
            [
                (card, a, b, (start - at, length, fade))
                for (card, start, length, fade), a, b in within(over, at, frames)
            ],
            within(said, at, frames),
        )
        for file, at, frames in clips
    ]


def make_part(part, language, out):
    """Write one part, without sound."""
    fmt = part.fmt
    with tempfile.TemporaryDirectory() as tmp:
        black = ["-f", "lavfi", "-i", f"color=black:s={fmt.width}x{fmt.height}:r={fmt.fps}"]
        clip = ["-i", part.clip] if part.clip else black
        inputs, graph, last = clip, f"[0:v]{TAGS}[v0]", "[v0]"
        layers = [(picture, 0, 0, a, b, card) for picture, a, b, card in part.over]
        for n, (text, a, b) in enumerate(part.said):
            picture = pathlib.Path(tmp) / f"{n}.png"
            layers.append((picture, *caption(picture, text, fmt, language), a, b, None))
        for n, (picture, x, y, a, b, card) in enumerate(layers, 1):
            layer = f"[{n}:v]"
            if (
                card and card[2]
            ):  # a card that fades is made into a clip as long as the whole card, and this part of it cut out
                first, length, fade = card
                inputs = [*inputs, "-loop", 1, "-framerate", fmt.fps, "-t", length / fmt.fps, "-i", picture]
                graph += (
                    f";{layer}format=rgba,fade=t=out:s={length - fade}:n={fade}:alpha=1,"
                    f"trim=start_frame={a - first},setpts=PTS-STARTPTS+{a}/{fmt.fps}/TB[c{n}]"
                )
                layer = f"[c{n}]"
            else:
                inputs = [*inputs, "-i", picture]
            graph += f";{last}{layer}overlay={x}:{y}:enable='between(n,{a},{b - 1})'[v{n}]"
            last = f"[v{n}]"
        encode = [*ENCODE, "-video_track_timescale", fmt.fps * 1000]
        ffmpeg(*inputs, "-filter_complex", graph, "-map", last, "-an", "-frames:v", part.frames, *encode, out)


def mix(sounds, frames, fps, out):
    """Write the sounds, [(file, start, frames)], over each other, as long as the video."""
    inputs, graph, samples = [], "", 48000 // fps  # of sound in a frame
    for n, (file, start, length) in enumerate(sounds):
        inputs += ["-i", file]
        graph += (
            f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=end_sample={length * samples},"
            f"adelay={start * samples}S:all=1[s{n}];"
        )
    if sounds:
        graph += "".join(f"[s{n}]" for n in range(len(sounds)))
        graph += f"amix=inputs={len(sounds)}:duration=longest:normalize=0,alimiter=limit=0.95:level=false,apad[a]"
    else:
        graph = "anullsrc=r=48000:cl=stereo[a]"
    encode = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    ffmpeg(*inputs, "-filter_complex", graph, "-map", "[a]", "-t", frames / fps, *encode, out)


def compose(made, sounds, frames, fps, kept, at_once, language, out):
    """Write the finished video from its Parts and its sounds. Parts that kept has from an earlier run are not made
    again. Returns how many were made."""
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".render-") as tmp:
        folder = pathlib.Path(tmp)
        with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
            sound = pool.submit(mix, sounds, frames, fps, folder / "sound.m4a")
            jobs = [
                pool.submit(
                    kept.get, lambda clip, part=part: make_part(part, language, clip), part.made_from(), language
                )
                for part in made
            ]
            done = [job.result() for job in jobs]
            sound.result()
        listing = concat_list([clip for _, clip, _ in done], folder / "list.txt")
        video = folder / "video.mp4"
        ffmpeg(
            *("-f", "concat", "-safe", "0", "-i", listing, "-i", folder / "sound.m4a", "-map", "0:v", "-map", "1:a"),
            *("-c", "copy", "-movflags", "+faststart", video),
        )
        video.replace(out)
    return sum(not old for *_, old in done)
