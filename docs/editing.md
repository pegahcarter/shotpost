# Editing

A project is a folder. `shotpost new eggs` makes one with a `shots.csv`, and `shotpost new toast --like eggs` starts from the shots and settings of another.

## The shot list

Each row of `shots.csv` is a shot, in the order of the video. Only `shot` and `kind` are needed.

| Column | For | What it does |
| --- | --- | --- |
| `shot` | all | A name of your choice |
| `kind` | all | `talk` (someone speaks on camera), `broll` (shown without its sound), `voice` (a voiceover) or `photo` |
| `script` | talk, voice | What is meant to be said. Captions use its spelling, and `import` uses it to guess the shot |
| `seconds` | talk, broll, photo | A set length. Blank: speech lasts as long as it is, broll shares the length of the voiceover, a photo lasts 3 seconds |
| `weight` | broll | How big its share is, 1 if blank |
| `crop` | talk, broll, photo | A fixed crop for a wide clip, from 0 (left edge) to 100 (right edge). Blank follows the person |
| `uncut` | talk | Leaves pauses alone in this many seconds from the start of the clip |
| `remove` | talk | Parts to leave out, in seconds of the original clip, such as `2-6.6`. Separate several with spaces. `2..6.6` means the same, for spreadsheets that turn `2-6` into a date |
| `max_speed` | broll | The fastest the clip may play. 1 is normal speed, blank is 4 |
| `from` | broll | Where the kept part starts, in seconds of the original clip. Blank trims both ends |
| `card` | talk, broll, photo | Text over the picture: `Heading \| text under it \| small print` |
| `card_color` | same | The color behind the heading, such as `#C2410C` |
| `card_seconds` | same | How long the card stays. Blank is the whole shot |

A build stops at a value that can't work, and prints a `NOTE` for a setting that does nothing on that kind of shot.

## Importing

`shotpost import eggs FOLDER` goes through the clips, suggests a shot for each by comparing what is said with the scripts, and copies them into `eggs/raw`. `--shot NAME` gives all the clips to one shot without asking. Imports add up, and clips that are already there are skipped. A broll shot keeps every clip; any other shot keeps the last one. `--replace` starts over. Your originals are never changed.

## Building

`shotpost build eggs` writes `eggs.kdenlive`, its captions and a `build` folder with the finished clips. It works on three clips at a time and keeps finished ones in `cache`, so the next build redoes only what changed. If you saved changes to the project in Kdenlive, it stays as it is, and the next build is `eggs-2.kdenlive`. You can move the project folder: the Kdenlive project finds its clips beside itself.

**Speech.** A pause is a part under -35 dB in which a voice detector hears no one, so quiet words stay in. Pauses over 0.9 seconds are shortened to about half a second, and all speech gets the same loudness. A clip that is too long for its `seconds` is sped up at most 1.15 times. Words are never cut.

**Wide clips.** A clip wider than 9:16 is cropped around the person's head and hands. The crop holds still for small movements, eases over for bigger ones, and jumps at a cut. With nobody in view it takes the middle and says so. The first use downloads a 9 MB model from Google and checks it. On a Linux computer without a desktop, run `sudo apt install libegl1 libgles2` first.

**Captions.** The first use downloads a speech model. If what was said is close to the script, the captions use the script's words. If not, they use what was heard, and the build prints a `CHECK` line. Read every caption before you export.

**Music.** `--music SONG` turns the song down under speech. `--on-beat` ends shots on the first and third beat of each bar, `--on-beat 4` only on the first, and `--on-beat 1` on any. This assumes four beats to a bar. A song shorter than the video starts again from the beginning, and so do its beats. `--opening SOUND` plays a short sound at the start.

## Settings

Put a `shotpost.toml` in the project, or in the folder above it to share it between projects.

```toml
language = "en"               # of the speech
speech_model = "small.en"     # "small" for other languages
card_color = "#C2410C"
card_background = "#1F2A44"
clips_at_once = 3
post_text = """
{opening}

{closing}

#cooking #eggs
"""
```

`{opening}` stands for the script of the shot with that name. `shotpost text eggs` fills them in and writes `post.txt`.

## Clips without a project

`shotpost fit plan.csv` takes a file with the columns `file`, `seconds` and `kind`, and optionally `crop`, `uncut`, `remove`, `max_speed` and `from`. `fill` in the `seconds` column shares out what the other rows leave of `--total`. It writes the clips and a joined `preview.mp4`.

`shotpost vertical CLIPS` only makes wide clips and photos vertical. The rest of each clip stays the same.
