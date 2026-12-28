---
name: shotpost
description: Use when someone wants phone clips turned into a finished short video, vertical or horizontal, wide clips made vertical, pauses cut, captions added, cuts put on the beat of a song, or a finished video posted to YouTube, Instagram, Facebook, TikTok, LinkedIn, Bluesky or Mastodon.
---

# Edit and post short videos with shotpost

shotpost is a command line tool. Check that it is there with `shotpost --version`; if not, follow the Install section of its [README](https://github.com/pegahcarter/shotpost#install). `shotpost setup` says what this computer still lacks.

## Make a video

1. Ask what the video is about and where the clips are, unless you know. Look at the clips before you plan: `ffmpeg -i CLIP -vf fps=1/3,scale=320:-2,tile=4x3 -frames:v 1 sheet.png` gives you one picture of each.
2. `shotpost new PROJECT`, or `--like OTHER` to reuse the shots and settings of an earlier one.
3. Edit `PROJECT/shotpost.toml`: one `[[shot]]` per shot, in order, with the settings above them. A song goes in `music`, with `on_beat = 2` to cut on its beats. `orientation` is vertical unless it is set to horizontal, which suits normal YouTube videos. `resolution` and `fps` go up to 4K at 60, which is worth it only if the clips were filmed that way: check them with `ffprobe`. Everything is explained in [docs/editing.md](https://github.com/pegahcarter/shotpost/blob/main/docs/editing.md). Use the person's own words as the script.
4. `shotpost import PROJECT CLIPS --shot NAME`, once for each shot. With `--shot` it asks nothing. A `broll` shot takes several clips, the others take one.
5. `shotpost render PROJECT` builds the clips and writes `PROJECT/PROJECT.mp4`.
6. Read the output. Deal with every line that starts with `CHECK`, `WARNING` or `NOTE`, or has `TOO LONG` or `short:` in it. Change `shotpost.toml` and render again; clips that didn't change are kept.
7. Look at stills of the finished clips in `PROJECT/build`, above all where a wide clip was cropped. If hands or food are cut off, set `crop` for that shot.
8. Read `PROJECT/build/captions.srt` for mistakes, and correct them in the `script` of the shot. Then ask the person to watch the video and read every caption. If they want to change something by hand, they can open `PROJECT/PROJECT.kdenlive` and export from there.

Never change or delete the original clips, and never leave a clip out without saying so.

## Other steps

- Footage in a cloud folder: `shotpost make PROJECT` downloads what is new, imports it, renders and uploads the video, if `cloud_folder` is set and rclone is connected. When it can't tell which shot a clip is, it stops and names the file: look at it, import it with `--shot`, and run `make` again. The person runs `rclone config`, because it asks for a sign-in.
- A cover: `shotpost cover PROJECT` writes a sheet of frames. Pick one where the face or the food is sharp and leaves room for the title, set `cover_at` and `cover_title`, run it again, and look at the result.
- Wide clips or photos to vertical: `shotpost vertical CLIPS --out FOLDER`
- Clips cut to set lengths without a project: `shotpost fit plan.csv --total SECONDS`

## Post it

Posting is public and often can't be undone, so the person decides.

1. `shotpost text PROJECT` writes `PROJECT/post.SITE.txt` for each site, from the words said in the video. These are rough: rewrite each one so that it reads well and suits its site, only with facts from the video and in the person's own voice. Keep the first line as the title, keep the site's length, and pick hashtags people would search for.
2. Show the person the text, the video and the sites, and ask for a clear yes to exactly those.
3. `shotpost post PROJECT --to SITE,SITE` shows everything once more and waits for the word `post`. Let the person type it. Type it for them only after they said yes to that text, that video and those sites.
4. If it says that a video may already be up, ask the person to look at the account. Don't delete the line in `posted.json` yourself.

`shotpost setup SITE` asks for passwords and secrets. The person runs it, in their own terminal. Never ask them to give you those in the chat.
