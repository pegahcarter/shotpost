"""Writes a Kdenlive project, so a video can be finished by hand."""

import json
import pathlib
import uuid
from xml.sax.saxutils import escape

from .cards import CAPTION_BOTTOM

STILL_SECONDS = 1800  # how long a picture may be stretched to


def prop(name, value):
    return f'<property name="{name}">{escape(str(value))}</property>'


def props(**values):
    """Properties whose names are given with _ for : after "kdenlive"."""
    return "".join(prop(name.replace("kdenlive_", "kdenlive:", 1), value) for name, value in values.items())


class Bin:
    """The files of a project. Kdenlive wants one main copy of each, and one more for every time it is used."""

    def __init__(self, fps):
        self.still = STILL_SECONDS * fps
        self.files, self.chains = {}, []

    def use(self, file, frames, audio_only=None):
        """(id of a new copy of file, its entry in the bin). audio_only is None for the main copy."""
        key = file.as_posix()
        entry = self.files.setdefault(
            key,
            {
                "id": len(self.files) + 4,
                "uuid": f"{{{uuid.uuid4()}}}",
                "image": file.suffix == ".png",
                "frames": frames,
                "main": None,
            },
        )
        length = self.length(entry)
        inside = props(length=length, eof="pause", resource=key)
        if entry["image"]:
            inside += props(mlt_service="qimage", ttl=25, kdenlive_duration=length)
        else:
            inside += props(mlt_service="avformat-novalidate")
        if audio_only is not None:
            inside += prop("set.test_video" if audio_only else "set.test_audio", 1) + prop(
                "set.test_audio" if audio_only else "set.test_video", 0
            )
        inside += props(
            kdenlive_id=entry["id"],
            kdenlive_control_uuid=entry["uuid"],
            kdenlive_folderid=-1,
            kdenlive_clip_type=2 if entry["image"] else 0,
        )
        name = f"chain{len(self.chains)}"
        self.chains.append(f'<chain id="{name}" out="{length - 1}">{inside}</chain>')
        return name, entry

    def length(self, entry):
        return self.still if entry["image"] else entry["frames"]

    def main_copies(self):
        """Add the main copy of every file, and return the entries that put them in the bin."""
        for file, entry in self.files.items():
            entry["main"] = self.use(pathlib.Path(file), entry["frames"])[0]
        return "".join(
            f'<entry producer="{e["main"]}" in="0" out="{self.length(e) - 1}"/>' for e in self.files.values()
        )


def fade_out(frames, fade):
    """An effect on a clip that makes it see-through over its last `fade` frames."""
    inside = props(mlt_service="brightness", kdenlive_id="fade_to_black", level=1, alpha=f"0=1;{max(fade - 1, 1)}=0")
    return f'<filter in="{frames - fade}" out="{frames - 1}">{inside}</filter>'


def track(index, name, audio, clips, files, fades):
    entries, at = "", 0
    for file, start, frames in clips:
        if start > at:
            entries += f'<blank length="{start - at}"/>'
        copy, entry = files.use(file, frames, audio)
        inside = props(kdenlive_id=entry["id"])
        if fade := fades.get(file.name):
            inside += fade_out(frames, fade)
        entries += f'<entry producer="{copy}" in="0" out="{frames - 1}">{inside}</entry>'
        at = start + frames
    flag, hide = (props(kdenlive_audio_track=1), "video") if audio else ("", "audio")
    return (
        f'<playlist id="playlist{index}a">{flag}{entries}</playlist><playlist id="playlist{index}b">{flag}</playlist>'
        f'<tractor id="track{index}">{flag}'
        f"{props(kdenlive_track_name=name, kdenlive_trackheight=70, kdenlive_timeline_active=1)}"
        f'<track producer="playlist{index}a" hide="{hide}"/><track producer="playlist{index}b" hide="{hide}"/></tractor>'
    )


def groups(tracks):
    """Links between each clip's picture and its sound, so they move together."""
    where = {}
    for index, (_, _, clips) in enumerate(tracks):
        for file, start, _ in clips:
            where.setdefault((str(file), start), []).append(index)
    return json.dumps(
        [
            {"type": "AVSplit", "children": [{"type": "Leaf", "leaf": "clip", "data": f"{i}:{start}:-1"} for i in ids]}
            for (_, start), ids in where.items()
            if len(ids) == 2
        ]
    )


def sequence(name, tracks, total, captions, fmt):
    """The timeline: every track, how they are mixed, and the captions."""
    inside = props(kdenlive_uuid=name, kdenlive_clipname="Sequence 1")
    inside += "".join(
        prop(f"kdenlive:sequenceproperties.{key}", value)
        for key, value in (("hasAudio", 1), ("hasVideo", 1), ("tracksCount", len(tracks)), ("groups", groups(tracks)))
    )
    inside += props(
        kdenlive_producer_type=17, kdenlive_duration=total, kdenlive_id=3, kdenlive_clip_type=0, kdenlive_folderid=2
    )
    inside += '<track producer="black_track"/>' + "".join(f'<track producer="track{i}"/>' for i in range(len(tracks)))
    for i, (_, audio, _) in enumerate(tracks, 1):
        mix = props(mlt_service="mix", sum=1) if audio else props(mlt_service="qtblend")
        inside += (
            f'<transition id="transition{i}">{props(a_track=0, b_track=i)}{mix}'
            f"{props(always_active=1, internal_added=237)}</transition>"
        )
    unit = 288 * fmt.scale / fmt.height  # subtitle sizes count in 288ths of the picture's height
    style = f"Fontsize={87 * unit:.0f},MarginV={CAPTION_BOTTOM[fmt.horizontal] * unit:.0f},Outline={10 * unit:.1f}"
    inside += (
        f'<filter id="subtitles">{props(mlt_service="avfilter.subtitles", internal_added=237)}'
        f"{prop('av.filename', captions.as_posix())}"
        f"{prop('av.force_style', style)}</filter>"
    )
    return f'<tractor id="{name}" in="0" out="{total - 1}">{inside}</tractor>'


def write_project(path, tracks, captions, fmt, fades):
    """Write a Kdenlive project in the Format fmt. tracks: [(name, is_audio, [(file, start_frame, frames)])], bottom first.
    fades is {name of a file: frames it fades out over}.
    The files, captions included, are named from the folder that the project will be in, so that folder can be moved:
    Kdenlive and MLT look for relative names beside the project."""
    # Without a profile property, Kdenlive takes the size and rate from <profile>, also one it has no preset for
    name, files = f"{{{uuid.uuid4()}}}", Bin(fmt.fps)
    body = "".join(track(index, *t, files, fades) for index, t in enumerate(tracks))
    copies = files.main_copies()
    total = max(start + frames for _, _, clips in tracks for _, start, frames in clips)
    main = "".join(
        prop(f"kdenlive:docproperties.{key}", value)
        for key, value in (
            ("version", "1.1"),
            ("uuid", name),
            ("activetimeline", name),
            ("opensequences", name),
        )
    )
    main += props(xml_retain=1) + f'<entry producer="{name}" in="0" out="{total - 1}"/>{copies}'
    black = props(length=total, resource="black", mlt_service="color", kdenlive_playlistid="black_track")
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<mlt LC_NUMERIC="C" producer="main_bin" version="7.22.0">'
        f'<profile description="{fmt.width} x {fmt.height} {fmt.fps} fps" width="{fmt.width}" height="{fmt.height}" progressive="1" sample_aspect_num="1" '
        f'sample_aspect_den="1" display_aspect_num="{16 if fmt.horizontal else 9}" display_aspect_den="{9 if fmt.horizontal else 16}" frame_rate_num="{fmt.fps}" frame_rate_den="1" '
        'colorspace="709"/>'
        f'<producer id="black_track" in="0" out="{total - 1}">{black}{prop("set.test_audio", 0)}</producer>'
        f'{"".join(files.chains)}{body}{sequence(name, tracks, total, captions, fmt)}<playlist id="main_bin">{main}</playlist>'
        f'<tractor id="project" in="0" out="{total - 1}">{props(kdenlive_projectTractor=1)}'
        f'<track producer="{name}" in="0" out="{total - 1}"/></tractor></mlt>\n',
        encoding="utf-8",
    )
    return total
