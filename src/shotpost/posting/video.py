"""The copy of a video that most sites take."""

from ..media import ffmpeg, ffprobe, shape

MOST_BITS = 20_000_000  # a second, for a video 1080 wide; wider ones get more in proportion


def prepare(video, out, widest):
    """Write an MP4 with H.264 and AAC, its index at the front, no edit list, and a short side of at most `widest`
    pixels. Nothing is encoded again if the video is that already."""
    size, most = shape(video), MOST_BITS * widest // 1080
    smaller = min(widest / min(size), 1)
    info = ffprobe(video, "-show_entries", "stream=codec_name:format=bit_rate")
    playable = {s.get("codec_name") for s in info["streams"]} <= {"h264", "aac"}
    fine = playable and smaller == 1 and int(info["format"].get("bit_rate", 0)) < most
    encode = (
        ["-c", "copy"]
        if fine
        else [
            "-vf",
            f"scale={':'.join(str(round(side * smaller / 2) * 2) for side in size)}:flags=lanczos",
            "-c:v",
            "libx264",
            "-crf",
            "19",
            "-maxrate",
            most,
            "-bufsize",
            2 * most,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "48000",
        ]
    )
    ffmpeg("-i", video, *encode, "-movflags", "+faststart", "-use_editlist", "0", out)
