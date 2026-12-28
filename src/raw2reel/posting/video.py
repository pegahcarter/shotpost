"""The copy of a video that most sites take."""

from ..media import ffmpeg, ffprobe

MOST_BITS = 20_000_000  # a second


def prepare(video, out):
    """Write an MP4 with H.264 and AAC, its index at the front and no edit list. Copied if the video is that already."""
    info = ffprobe(video, "-show_entries", "stream=codec_name:format=bit_rate")
    fine = {s.get("codec_name") for s in info["streams"]} <= {"h264", "aac"} and int(
        info["format"].get("bit_rate", 0)
    ) < MOST_BITS
    encode = (
        ["-c", "copy"]
        if fine
        else [
            "-c:v",
            "libx264",
            "-crf",
            "19",
            "-maxrate",
            "20M",
            "-bufsize",
            "40M",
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
