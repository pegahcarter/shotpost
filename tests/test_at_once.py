"""Several clips worked on at once, in threads."""

import concurrent.futures
import os
import sys
import threading
import time
import types

from shotpost import cache, files, fit, media, person, words


def at_once(work, jobs):
    with concurrent.futures.ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(work, jobs))


def picture_and_sound(clip):
    return media.run("ffmpeg", "-v", "error", "-i", str(clip), "-f", "streamhash", "-").stdout


def test_clips_come_out_the_same_as_one_at_a_time(tmp_path, make_clip):
    speech = "sine=300:d=4,volume=4*between(t\\,0\\,1)+4*between(t\\,2.5\\,4):eval=frame"
    make_clip(tmp_path / "talk.mp4", 4, "red", speech)
    make_clip(tmp_path / "cook.mp4", 4, "blue")
    make_clip(tmp_path / "wide.mp4", 3, "green", size="320x180")
    jobs = [("talk", 2, "talk", {}), ("cook", 1, "broll", {"from": "1"}), ("wide", 1, "broll", {"crop": "20"})] * 2

    def make(n, folder):
        name, seconds, kind, edits = jobs[n]
        out = folder / f"{n}.mp4"
        return fit.fit(tmp_path / f"{name}.mp4", seconds, kind, out, edits, media.Format(1080, 30)), picture_and_sound(
            out
        )

    for name in ("one", "many"):
        (tmp_path / name).mkdir()
    one = [make(n, tmp_path / "one") for n in range(3)]
    assert at_once(lambda n: make(n, tmp_path / "many"), range(6)) == one * 2


def test_log_lines_stay_hidden_until_the_last_clip_is_done(capfd):
    first_done, second_in = threading.Event(), threading.Event()

    def first():
        with person.quiet():
            second_in.wait(5)
            os.write(2, b"hidden 1\n")
        first_done.set()

    def second():
        with person.quiet():
            second_in.set()
            first_done.wait(5)
            os.write(2, b"hidden 2\n")

    at_once(lambda f: f(), [first, second])
    os.write(2, b"shown\n")
    assert capfd.readouterr().err == "shown\n"


def test_a_clip_asked_for_twice_is_made_once(tmp_path):
    kept, made = cache.Kept(tmp_path / "cache"), []

    def make(clip):
        made.append(clip)
        time.sleep(0.1)
        clip.write_text("clip")
        return "note"

    answers = at_once(lambda key: kept.get(make, key), ["a", "a", "a", "b"])
    assert len(made) == 2
    assert [a[0] for a in answers] == ["note"] * 4
    kept.drop_unused()
    assert len(list((tmp_path / "cache").iterdir())) == 4


def test_the_speech_model_is_loaded_once(monkeypatch):
    loaded = []

    class Model:
        def __init__(self, *_, **__):
            loaded.append(1)
            time.sleep(0.1)

        def transcribe(self, path, **_):
            return [types.SimpleNamespace(words=[types.SimpleNamespace(start=0, end=1, word=path)])], None

    monkeypatch.setattr(words, "_models", {})
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    assert at_once(words.transcribe, ["a", "b", "c"]) == [[(0, 1, "a")], [(0, 1, "b")], [(0, 1, "c")]]
    assert len(loaded) == 1


def test_a_file_saved_by_several_writers_is_whole(tmp_path):
    path, texts = tmp_path / "f", [bytes([65 + n]) * 200_000 for n in range(8)]
    at_once(lambda text: files.save(path, text), texts)
    assert path.read_bytes() in texts
    assert list(tmp_path.iterdir()) == [path]
