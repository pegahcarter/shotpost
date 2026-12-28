import http.server
import importlib
import json
import subprocess
import threading

import fakes
import pytest
import tomlkit

from shotpost import files
from shotpost.posting import accounts, send, web
from shotpost.project import build, folder


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", *map(str, args)], check=True)


@pytest.fixture
def make_clip():
    """make_clip(path, seconds, color, sound, size): a small clip; sound is an ffmpeg audio source, or None for no sound."""

    def make(path, seconds=2, color="red", sound=None, size="180x320"):
        path.parent.mkdir(parents=True, exist_ok=True)
        audio = ["-f", "lavfi", "-i", sound, "-c:a", "aac"] if sound else []
        picture = ["-f", "lavfi", "-i", f"color={color}:s={size}:r=30"]
        encode = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
        ffmpeg(*picture, *audio, *encode, "-t", seconds, path)
        return path

    return make


class Project:
    def __init__(self, path):
        self.path, self.raw = path, path / "raw"
        self.raw.mkdir(parents=True)

    def shots(self, *rows, **settings):
        """Write the project file. Shots that were in it before keep their clips."""
        clips = self.clips() if (self.path / "shotpost.toml").exists() else {}
        shots = [{"clips": clips[row["name"]], **row} if row["name"] in clips else row for row in rows]
        (self.path / "shotpost.toml").write_text(tomlkit.dumps({**settings, "shot": shots}))

    def clips(self):
        """{shot: its files in raw}, for the shots that have any."""
        return {shot["name"]: shot["clips"] for shot in folder.read_shots(self.path) if shot["clips"]}

    def build(self):
        return build.build(self.path)


@pytest.fixture
def project(tmp_path):
    return Project(tmp_path / "ep01")


class Sites:
    """The stand-ins, by name, and a project with a video to post to them."""

    def __init__(self, path):
        self.path, self.fakes, self.video = path, {}, b"file as rendered " * 60_000
        (path / "post.txt").write_text("Title\n\n---\nnotes for me\n")
        (path / "v.mp4").write_bytes(self.video)

    def __getitem__(self, name):
        return self.fakes[name]

    def send(self, *names, **options):
        send.send(self.path, self.path / "v.mp4", names, **options)

    def record(self):
        return json.loads((self.path / "posted.json").read_text())


@pytest.fixture
def sites(tmp_path, monkeypatch):
    found = Sites(tmp_path)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(web, "WAITS", (0, 0, 0))
    monkeypatch.setattr(files, "CONFIG", tmp_path / "config")
    monkeypatch.setattr(send, "prepare", lambda video, out, widest: out.write_bytes(video.read_bytes()))
    monkeypatch.setattr(send, "duration", lambda _: 60)
    monkeypatch.setattr(send, "shape", lambda _: (1080, 1920))
    monkeypatch.setattr("shotpost.posting.sites.bluesky.shape", lambda _: (1080, 1920))
    monkeypatch.setattr("builtins.input", lambda _: "post")
    monkeypatch.setattr(web.time, "sleep", lambda _: None)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), fakes.handler(found.fakes))
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    root = f"http://127.0.0.1:{server.server_port}"
    for name, kind in fakes.FAKES.items():
        fake = found.fakes[name] = kind()
        fake.url = f"{root}/{name}"
        module = importlib.import_module(f"shotpost.posting.sites.{name}")
        for (where, constant), path in fake.patch(module).items():
            monkeypatch.setattr(where, constant, f"{fake.url}/{path}".replace(f"{name}/../", "").rstrip("/"))
        accounts.save(name, fake.account)
    yield found
    server.shutdown()
    server.server_close()
