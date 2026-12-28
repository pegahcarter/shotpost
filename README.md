# shotpost

shotpost turns the clips on your phone into a finished short video. It makes each clip the length its shot needs, crops clips that are too wide around the person, cuts the pauses out of speech, writes captions, puts cuts on the beat of a song, and renders the finished video. It also writes a [Kdenlive](https://kdenlive.org) project, for changes by hand. Then it can post the result to seven sites.

Everything runs on your own computer, on the processor. There is no graphics card to buy, no subscription, and your clips leave it only when you post a video or use a cloud folder.

> **Early version.** Videos are vertical or horizontal, from 720p to 4K and from 24 to 60 frames a second. It is tested on Linux, macOS and Windows with made-up clips, and with real footage only on Linux. The sites are tested against stand-ins that follow each site's documentation, not yet against real accounts.

## Install

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which also brings the right Python. Then:

```
uv tool install --python 3.13 "shotpost[all]"
shotpost setup
```

`shotpost setup` checks that [ffmpeg](https://ffmpeg.org) is there and gives you the command that installs it if not. It downloads the speech and person models, about half a gigabyte, and gives Claude Code its skill. Run it again after an update.

It works on Linux, on Macs with Apple silicon, and on Windows.

`all` is large, because it brings the speech and person finders. You can take only what you use, such as `shotpost[speech,photos]`:

| Extra | What it adds |
| --- | --- |
| `speech` | Captions, and pauses cut out of speech |
| `person` | Crops that follow a person |
| `beats` | Cuts on the beat of a song |
| `photos` | iPhone photos (HEIC) |

Without extras you can fit and crop clips by hand settings, make text cards, and post.

## Make a video

Give each video a name of your own, in place of `my-video`. shotpost makes a folder with that name where you are, and keeps everything for the video in it.

```
shotpost new my-video                       # writes my-video/shotpost.toml: the shots and settings
shotpost import my-video ~/Downloads/shoot  # the folder with your clips; asks which shot each one is
shotpost render my-video                    # writes my-video/my-video.mp4
```

Watch the video and read its captions. When you change a shot, render again: only the clips that changed are made again.

`shotpost make my-video` also downloads the clips from Google Drive or another cloud folder first, and uploads the finished video to it. [Editing](https://github.com/pegahcarter/shotpost/blob/main/docs/editing.md#from-a-cloud-folder) has the setup.

To change something by hand, open `my-video/my-video.kdenlive` in Kdenlive and export the video from there.

`shotpost.toml` is the only file you edit. It has the shots in order, what is said in them, the song and every setting. [Editing](https://github.com/pegahcarter/shotpost/blob/main/docs/editing.md) explains them all.

## Post it

```
shotpost setup youtube
shotpost text my-video   # drafts the text and hashtags for each site
shotpost cover my-video  # makes a cover from a frame and a title
shotpost post my-video --to youtube,instagram,bluesky
```

Edit the drafts first. `post` checks every sign-in, the length of the text and the size of the video for all sites first, shows you what goes where, and posts only after you type `post`. A video is never sent twice to a site that has it.

| Site | What happens |
| --- | --- |
| YouTube | Public, unlisted, private or scheduled |
| Instagram | A public Reel, from a professional account |
| Facebook | A public Reel on a Page, vertical and up to 90 seconds |
| TikTok | A draft in your TikTok inbox, which you publish in the app |
| LinkedIn | A public post on your profile |
| Bluesky | A public post |
| Mastodon | A public post, on any server |

[Posting](https://github.com/pegahcarter/shotpost/blob/main/docs/posting.md) has the setup of each site, and why X, Threads and Pinterest are not in the list.

## Single steps

```
shotpost vertical ~/Downloads/clips     # vertical copies of wide clips and photos
shotpost fit plan.csv --total 30        # clips cut to set lengths and joined
```

## With an agent

`shotpost setup` puts a [skill](https://github.com/pegahcarter/shotpost/blob/main/src/shotpost/skill/SKILL.md) in `~/.claude/skills/shotpost`, which teaches Claude Code to edit with shotpost. For another agent that reads skills, copy that folder to where it looks for them.

## Work on it

```
uv sync --all-extras
uv run pytest
uv run ruff check && uv run ruff format --check
```

Each file does one thing: `fit.py` sets a clip's length, `crop.py` and `person.py` make it vertical, `sound.py` finds pauses, `words.py` and `captions.py` turn speech into captions, `beats.py` finds the beat, `compose.py` makes the finished video, `kdenlive.py` writes the project to edit by hand, `system.py` knows how to install what is missing, `project/` ties them together and `posting/` talks to the sites. A new site is one file in `posting/sites/`, a line in its `__init__.py`, and a stand-in in `tests/fakes.py`; the tests in `tests/test_sites.py` then cover it.

To release, set `version` in `pyproject.toml`, run `uv lock`, merge that, and publish a GitHub release with the tag `v` and the version. `release.yml` then puts it on PyPI.

A function that can't go on raises `shotpost.Problem`, with a message that says what to fix.

## License

[MIT](https://github.com/pegahcarter/shotpost/blob/main/LICENSE)
