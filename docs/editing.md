# Editing

A project is a folder with one file that you edit, `shotpost.toml`. `shotpost new eggs` makes one, and `shotpost new toast --like eggs` starts from the shots and settings of another.

```toml
music = "../song.mp3"
on_beat = 2

[[shot]]
name = "opening"
kind = "talk"
script = "You can freeze eggs."
card = "Freeze your eggs"
clips = ["01_opening_001.mov"]    # shotpost import writes this line

[[shot]]
name = "cracking"
kind = "broll"
seconds = 4
```

Settings for the whole video are at the top. After them, each `[[shot]]` is one shot, in the order of the video. Text goes in quotes and numbers don't.

## Shots

Only `name` and `kind` are needed.

| Name | For | What it does |
| --- | --- | --- |
| `name` | all | A name of your choice |
| `kind` | all | `"talk"` (someone speaks on camera), `"broll"` (shown without its sound), `"voice"` (a voiceover) or `"photo"` |
| `script` | talk, voice | What is meant to be said. Captions use its spelling, and `import` uses it to guess the shot |
| `clips` | all | The files in the project's `raw` folder. `import` fills this in. A broll shot can have several, any other shot has one |
| `seconds` | talk, broll, photo | A set length. Without it, speech lasts as long as it is, broll shares the length of the voiceover, and a photo lasts 3 seconds |
| `weight` | broll | How big its share is, 1 if left out |
| `crop` | talk, broll, photo | A fixed crop for a wide clip, from 0 (left edge) to 100 (right edge). Without it, the crop follows the person |
| `uncut` | talk | Leaves pauses alone in this many seconds from the start of the clip |
| `remove` | talk | Parts to leave out, in seconds of the original clip, such as `"2-6.6"`. Separate several with spaces |
| `max_speed` | broll | The fastest the clip may play. 1 is normal speed, and 4 is used if left out |
| `from` | broll | Where the kept part starts, in seconds of the original clip. Without it, both ends are trimmed |
| `card` | talk, broll, photo | Text over the picture: `"Heading \| text under it \| small print"` |
| `card_color` | same | The color behind the heading, such as `"#C2410C"` |
| `card_seconds` | same | How long the card stays. Without it, the whole shot |

A build stops at a value that can't work, and prints a `NOTE` for a setting that does nothing on that kind of shot.

## Settings

```toml
music = "song.mp3"            # found from the folder that this file is in
on_beat = 2                   # end shots on the main beats of the song
opening_sound = "tap.wav"     # a short sound at the start
language = "en"               # of the speech
speech_model = "small.en"     # "small" for other languages
card_color = "#C2410C"
card_background = "#1F2A44"
cover_at = 12.5               # see Cover
cover_title = "Freeze your eggs"
clips_at_once = 3
post_text = """
{opening}

{closing}

#cooking #eggs
"""
```

`{opening}` stands for the script of the shot with that name. `shotpost text eggs` fills them in and writes `post.txt`.

To use the same settings in several projects, put them in a `shotpost.toml` in the folder that holds the projects. A setting in a project's own file goes before it.

## Importing

`shotpost import eggs FOLDER` goes through the clips, suggests a shot for each by comparing what is said with the scripts, and copies them into `eggs/raw`. `--shot NAME` gives all the clips to one shot without asking. Each one is noted in `shotpost.toml`, and the rest of that file stays as you wrote it. Imports add up, and clips that are already there are skipped. A broll shot keeps every clip; any other shot keeps the last one. `--replace` starts over. Your originals are never changed.

## Building

`shotpost build eggs` prepares the clips, and `shotpost render` runs it when needed. It writes `eggs.kdenlive`, its captions and a `build` folder with the finished clips. It works on three clips at a time and keeps finished ones in `cache`, so the next build redoes only what changed. If you saved changes to the project in Kdenlive, it stays as it is, and the next build is `eggs-2.kdenlive`. You can move the project folder: the Kdenlive project finds its clips beside itself.

**Speech.** A pause is a part under -35 dB in which a voice detector hears no one, so quiet words stay in. Pauses over 0.9 seconds are shortened to about half a second, and all speech gets the same loudness. A clip that is too long for its `seconds` is sped up at most 1.15 times. Words are never cut.

**Wide clips.** A clip wider than 9:16 is cropped around the person's head and hands. The crop holds still for small movements, eases over for bigger ones, and jumps at a cut. With nobody in view it takes the middle and says so. The first use downloads a 9 MB model from Google and checks it. On a Linux computer without a desktop, run `sudo apt install libegl1 libgles2` first.

**Captions.** The first use downloads a speech model. If what was said is close to the script, the captions use the script's words. If not, they use what was heard, and the build prints a `CHECK` line. Read every caption before you post.

**Music.** The song in `music` is turned down under speech. `on_beat = 2` ends shots on the first and third beat of each bar, `4` only on the first, and `1` on any. This assumes four beats to a bar. A song shorter than the video starts again from the beginning, and so do its beats.

## Rendering

`shotpost render eggs` makes the finished video, `eggs/eggs.mp4`, without Kdenlive. It builds first if a shot, a clip or a setting changed since the last build. Then it puts the cards and captions on the clips, mixes the sound and joins everything. Clips that look the same as last time are not made again, so a changed caption takes seconds.

The captions are bold and in about the same place as in Kdenlive. To correct one, change the `script` of its shot.

If you saved changes in Kdenlive, render stops, because it would leave them out. Export the video from Kdenlive instead. It also never replaces an `eggs.mp4` that it didn't make; `--out FILE` writes somewhere else.

## Cover

`shotpost cover eggs` first writes `cover_choices.jpg`, a sheet of 12 frames with their times in seconds. Put the time you like in `cover_at` and run it again. It then writes `cover.jpg` from that frame, without the captions, and with `cover_title` over it. Without a `cover_title` it uses the first card of the video. The title sits in the part that Instagram shows on a profile.

`cover_at` can be any time in the video, also one between those on the sheet. Posting doesn't send the cover, so add it in the app of each site.

## Clips without a project

`shotpost fit plan.csv` takes a file with the columns `file`, `seconds` and `kind`, and optionally `crop`, `uncut`, `remove`, `max_speed` and `from`. `fill` in the `seconds` column shares out what the other rows leave of `--total`. It writes the clips and a joined `preview.mp4`.

`shotpost vertical CLIPS` only makes wide clips and photos vertical. The rest of each clip stays the same.
