"""The shotpost command."""

import argparse
import datetime
import pathlib
import sys

from . import __version__
from .errors import one_line
from .files import file_path
from .media import RATES, RESOLUTIONS, Format

# each command imports what it needs when it runs, so that --help is quick and works without the optional packages


def new(args):
    from .project.folder import new

    new(args.project, args.like)


def import_clips(args):
    from .project.importing import import_clips

    import_clips(args.project, args.clips, args.shot, args.replace, args.auto)


def build(args):
    from .project.build import build

    build(args.project)


def render(args):
    from .project.render import render

    render(args.project, args.out)


def make(args):
    from .project.cloud import make

    make(args.project)


def cover(args):
    from .project.cover import cover

    cover(args.project)


def text(args):
    from .posting.drafts import write_drafts
    from .posting.send import chosen
    from .posting.sites import SITES

    write_drafts(args.project, chosen(args.to.split(",") if args.to else SITES), args.replace)


def fit(args):
    from .montage import montage

    montage(
        args.plan,
        args.out,
        Format(RESOLUTIONS[args.resolution], args.fps, args.horizontal),
        args.total,
        args.music,
        args.on_beat,
    )


def vertical(args):
    from .crop import make_vertical

    make_vertical(args.clips, args.crop, args.out, Format(RESOLUTIONS[args.resolution], args.fps))


def sites(args):
    from .posting import accounts
    from .posting.sites import SITES

    for name, site in SITES.items():
        print(f"{name:10} {'signed in ' if accounts.saved(name) else 'not set up'}  {site.about}")


def setup(args):
    if not args.site:
        from .ready import get_ready

        return get_ready()
    from .posting.send import chosen

    [site] = chosen([args.site])
    site.setup()
    print(f"{site.name} is set up.")


def post(args):
    from .posting.send import send
    from .project.render import rendered

    send(args.project, args.video or rendered(args.project), args.to.split(","), args.privacy, args.at)


def later(text):
    """A time still to come, with its time zone."""
    try:
        at = datetime.datetime.fromisoformat(text)
    except ValueError:
        at = None
    if not at or not at.tzinfo:
        raise argparse.ArgumentTypeError(f"{text} should look like 2027-01-07T17:00:00-08:00")
    if at <= datetime.datetime.now(datetime.UTC):
        raise argparse.ArgumentTypeError(f"{text} is in the past")
    return at.isoformat()


def parser():
    ap = argparse.ArgumentParser(prog="shotpost", description="Turn phone clips into finished short videos.")
    ap.add_argument("--version", action="version", version=__version__)
    commands = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, run, about):
        p = commands.add_parser(name, help=about, description=about)
        p.set_defaults(run=run)
        return p

    def video_format(p, about_fps):
        p.add_argument("--resolution", choices=RESOLUTIONS, default="1080p", help="1080p if left out")
        p.add_argument("--fps", type=int, choices=RATES, default=30, help=f"{about_fps}; 30 if left out")

    p = command("new", new, "start a project: write the file with its shots and settings")
    p.add_argument("project", type=file_path)
    p.add_argument("--like", type=file_path, metavar="PROJECT", help="copy the shots and settings of this project")

    p = command("import", import_clips, "add clips, photos, folders or zip files to a project")
    p.add_argument("project", type=file_path)
    p.add_argument("clips", nargs="+", type=file_path)
    p.add_argument("--shot", help="the shot these clips are for; without it, you are asked about each clip")
    p.add_argument("--auto", action="store_true", help="ask only about clips whose words or folder don't say the shot")
    p.add_argument("--replace", action="store_true", help="forget the clips imported before")

    p = command("build", build, "fit the clips, add captions, cards and music, and write a Kdenlive project")
    p.add_argument("project", type=file_path)

    p = command("render", render, "make the finished video, and build first if anything changed")
    p.add_argument("project", type=file_path)
    p.add_argument("--out", type=file_path, metavar="VIDEO", help="PROJECT.mp4 in the project if left out")

    p = command("make", make, "import new footage from the cloud folder, make the video, and upload it")
    p.add_argument("project", type=file_path)

    p = command("cover", cover, "make a cover picture from a frame of the video and a title")
    p.add_argument("project", type=file_path)

    p = command("text", text, "draft the text and hashtags for each site from what is said in the video")
    p.add_argument("project", type=file_path)
    p.add_argument("--to", metavar="SITE,SITE", help="only for these sites")
    p.add_argument("--replace", action="store_true", help="also write the ones again that you changed")

    p = command("fit", fit, "fit the clips of a plan.csv to set lengths and join them, without a project")
    p.add_argument("plan", type=file_path, metavar="plan.csv")
    p.add_argument(
        "--total", type=float, metavar="SECONDS", help='what rows with the seconds "fill" add up to with the others'
    )
    p.add_argument(
        "--music", type=file_path, metavar="SONG", help="cut on the main beats of this song and play it in the preview"
    )
    p.add_argument("--on-beat", type=int, default=2, metavar="N", help="with --music: cut on every Nth beat (2)")
    video_format(p, "frames a second")
    p.add_argument("--horizontal", action="store_true", help="16:9 instead of 9:16")
    p.add_argument("--out", type=pathlib.Path, default=pathlib.Path("fitted"), metavar="FOLDER")

    p = command("vertical", vertical, "make vertical copies of wide clips and of photos")
    p.add_argument("clips", nargs="+", type=file_path)
    p.add_argument("--crop", default="", help="a fixed crop, 0 (left) to 100 (right), instead of following the person")
    video_format(p, "frames a second of photos, clips keep their own")
    p.add_argument("--out", type=pathlib.Path, default=pathlib.Path("vertical"), metavar="FOLDER")

    command("sites", sites, "list the sites you can post to")

    p = command("setup", setup, "get this computer ready, or sign in to a site")
    p.add_argument("site", nargs="?", help="see shotpost sites; without it, check and download what editing needs")

    p = command("post", post, "post a finished video, after you confirm")
    p.add_argument("project", type=file_path)
    p.add_argument("video", type=file_path, nargs="?", help="the one that render made if left out")
    p.add_argument("--to", required=True, metavar="SITE,SITE", help="see shotpost sites")
    p.add_argument("--privacy", choices=["public", "unlisted", "private"], default="public", help="YouTube only")
    p.add_argument("--at", type=later, metavar="TIME", help="YouTube only: when the video goes public")
    return ap


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows would stop at an emoji when the output goes to another program
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args()
    one_line(lambda: args.run(args))
