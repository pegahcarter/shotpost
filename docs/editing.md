# Editing

A project is the folder of one video, named as you like; here it is `my-video`. In it is one file that you edit, `shotpost.toml`. `shotpost new my-video` makes one, and `shotpost new next-video --like my-video` starts from the shots and settings of another.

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
| `card_text_color` | same | The color of the card's text, which then has no outline. Without it, white with a black outline |
| `card_size` | same | The size of the heading in a 1080p video, 72 if left out. The text under it grows with it |
| `card_top` | same | Where the card's text starts, in pixels of a 1080p video. Without it, or at 0, near the top |
| `card_seconds` | same | How long the card stays. Without it, the whole shot |
| `card_fade` | same | The seconds over which the card fades out at its end. Without it, or at 0, it goes at once |

A build stops at a value that can't work, and prints a `NOTE` for a setting that does nothing on that kind of shot.

A long line on a card wraps by itself. To choose where it breaks, put `\n` in the text, as in `card = "Freeze\nyour eggs"`.

## Settings

```toml
orientation = "vertical"      # or "horizontal", see Shape, size and frame rate
resolution = "1080p"          # "720p", "1080p", "1440p" or "4k"
fps = 30                      # 24, 25, 30, 50 or 60
music = "song.mp3"            # found from the folder that this file is in
on_beat = 2                   # end shots on the main beats of the song
opening_sound = "tap.wav"     # a short sound at the start
language = "en"               # of the speech
speech_model = "small.en"     # "small" for other languages
card_color = "#C2410C"
card_background = "#1F2A44"
card_text_color = "#FDE68A"   # white with a black outline if left out
card_size = 72
card_top = 0                  # 0 is near the top
card_fade = 0.5               # seconds; 0 if left out
cover_at = 12.5               # see Cover
cover_title = "Freeze your eggs"
clips_at_once = 3
hashtags = "#cooking"         # for the text drafts, see Posting
cloud_folder = "gdrive:Videos/{project}"   # see From a cloud folder
```

To use the same settings in several projects, put them in a `shotpost.toml` in the folder that holds the projects. A setting in a project's own file goes before it.

### Shape, size and frame rate

`orientation = "horizontal"` makes a 16:9 video, for example for YouTube, where a vertical one of up to 3 minutes becomes a Short. A tall clip or photo in it is shown whole, over a blurred copy of itself that fills the sides. The captions sit near the bottom, and in a vertical video higher up, because the apps cover the bottom of those.

`resolution` is the short side of the video: 720, 1080, 1440 or, for `"4k"`, 2160 pixels. A video never has more detail than its clips. For a vertical video, a clip filmed sideways in 1080p leaves a strip about 608 pixels wide, so film the way the video will be shown, and in 4K if you want a 4K video or room to crop. In the same way, `fps = 60` is smoother only if the clips were filmed at 60.

4K at 60 takes several times as long to render as 1080p at 30, and its files are much larger. If the computer runs out of memory, lower `clips_at_once`. [Posting](posting.md#what-each-site-takes) says which size each site gets.

## Importing

`shotpost import my-video FOLDER` goes through the clips, suggests a shot for each by comparing what is said with the scripts, and copies them into `my-video/raw`. `--shot NAME` gives all the clips to one shot without asking. Each one is noted in `shotpost.toml`, and the rest of that file stays as you wrote it. Imports add up, and clips that are already there are skipped. A broll shot keeps every clip; any other shot keeps the last one. `--replace` starts over. With `--auto`, it asks only when it has to: a clip in a folder with the name of a shot goes to that shot, and so does a clip whose words match a script. It still asks about a second take of the same words. Your originals are never changed.

## Building

`shotpost build my-video` prepares the clips, and `shotpost render` runs it when needed. It writes `my-video.kdenlive`, its captions and a `build` folder with the finished clips. It works on three clips at a time and keeps finished ones in `cache`, so the next build redoes only what changed. If you saved changes to the project in Kdenlive, it stays as it is, and the next build is `my-video-2.kdenlive`. You can move the project folder: the Kdenlive project finds its clips beside itself.

**Speech.** A pause is a part under -35 dB in which a voice detector hears no one, so quiet words stay in. Pauses over 0.9 seconds are shortened to about half a second, and all speech gets the same loudness. A clip that is too long for its `seconds` is sped up at most 1.15 times. Words are never cut.

**Wide clips.** A clip wider than the video is cropped around the person's head and hands. The crop holds still for small movements, eases over for bigger ones, and jumps at a cut. With nobody in view it takes the middle and says so. The first use downloads a 9 MB model from Google and checks it. On a Linux computer without a desktop, run `sudo apt install libegl1 libgles2` first.

**Captions.** The first use downloads a speech model. If what was said is close to the script, the captions use the script's words. If not, they use what was heard, and the build prints a `CHECK` line. Read every caption before you post.

**Music.** The song in `music` is turned down under speech. `on_beat = 2` ends shots on the first and third beat of each bar, `4` only on the first, and `1` on any. This assumes four beats to a bar. A song shorter than the video starts again from the beginning, and so do its beats.

## Rendering

`shotpost render my-video` makes the finished video, `my-video/my-video.mp4`, without Kdenlive. It builds first if a shot, a clip or a setting changed since the last build. Then it puts the cards and captions on the clips, mixes the sound and joins everything. Clips that look the same as last time are not made again, so a changed caption takes seconds.

The captions are bold and in about the same place as in Kdenlive. To correct one, change the `script` of its shot.

If you saved changes in Kdenlive, render stops, because it would leave them out. Export the video from Kdenlive instead. It also never replaces a `my-video.mp4` that it didn't make; `--out FILE` writes somewhere else.

## From a cloud folder

`shotpost make my-video` does the whole round: it downloads new footage from Google Drive or another cloud, imports it as with `--auto`, renders, and uploads the finished video. It needs [rclone](https://rclone.org), which is free and works with Drive, Dropbox, OneDrive and many others.

1. Run `rclone config` once and connect your account under a name, such as `gdrive`. For Google Drive, choose the scope `drive`: with `drive.file`, rclone sees only files that it made itself, so not the ones your phone uploaded. [rclone's page on Drive](https://rclone.org/drive/) explains how to make the client ID that it asks for. If you have a connection with another scope, change it with `rclone config update gdrive scope drive`, which signs you in again. `rclone lsd gdrive:Videos` then lists the folders in `Videos`, and `rclone config reconnect gdrive:` renews a sign-in that expired.
2. In the cloud, give each video a folder with a folder `raw` in it, and put the footage there. Put the clips of a broll shot in a folder with the shot's name, such as `raw/cracking`, and you won't be asked about them.
3. Set `cloud_folder` to where that folder is, such as `"gdrive:Videos/my-video"`. `{project}` stands for the name of the project's folder, so that one line in a shared `shotpost.toml` works for every video. Like every setting, it goes above the first `[[shot]]`.

The video goes to `finished/my-video.mp4` beside `raw`. The next one takes its place, but a file there that shotpost didn't upload is never replaced. Nothing in `raw` is changed or deleted. Run `make` again after you add footage: it downloads only what is new. A clip that you skipped is not offered again; `shotpost import` can still add it.

## Cover

`shotpost cover my-video` first writes `cover_choices.jpg`, a sheet of 12 frames with their times in seconds. Put the time you like in `cover_at` and run it again. It then writes `cover.jpg` from that frame, without the captions, and with `cover_title` over it. Without a `cover_title` it uses the first card of the video. The title sits in the part that Instagram shows on a profile. A cover is 1080 x 1920, or 1920 x 1080 for a horizontal video, whatever its `resolution`.

`cover_at` can be any time in the video, also one between those on the sheet. Posting doesn't send the cover, so add it in the app of each site.

## Clips without a project

`shotpost fit plan.csv` takes a file with the columns `file`, `seconds` and `kind`, and optionally `crop`, `uncut`, `remove`, `max_speed` and `from`. `fill` in the `seconds` column shares out what the other rows leave of `--total`. It writes the clips and a joined `preview.mp4`. `--resolution` and `--fps` set their size and frame rate, and `--horizontal` makes them 16:9.

`shotpost vertical CLIPS` only makes wide clips and photos vertical, 1080 wide or as `--resolution` says. The rest of each clip stays the same.
