from raw2reel import media, sound
from raw2reel.project import timeline


def test_music_without_any_speech(project, make_clip):
    make_clip(project.raw / "a.mp4")
    song = make_clip(project.path / "song.mp4", 4, sound="sine=440:d=4,volume=4")
    project.takes(("onions", "a.mp4"))
    project.shots(dict(shot="onions", kind="broll", seconds=1.5))
    project.build(music=song)
    music = project.path / "build" / "music.wav"
    assert abs(media.duration(music) - 1.5) < 0.01
    assert not sound.pauses(music, 0.5)


def test_music_still_drops_under_speech(tmp_path, make_clip):
    song = make_clip(tmp_path / "song.mp4", 6, sound="sine=440:d=6,volume=4")
    voice = make_clip(tmp_path / "voice.mp4", 2, sound="sine=300:d=2,volume=4")
    timeline.music_track(song, [(voice, 60)], 180, tmp_path / "music.wav")
    assert sound.pauses(tmp_path / "music.wav", 0.5, -40)[0][0] < 2.3


def test_music_stays_up_without_speech(tmp_path, make_clip):
    song = make_clip(tmp_path / "song.mp4", 6, sound="sine=440:d=6,volume=4")
    timeline.music_track(song, [], 180, tmp_path / "music.wav")
    assert not [p for p in sound.pauses(tmp_path / "music.wav", 0.5, -40) if p[0] < 4]
