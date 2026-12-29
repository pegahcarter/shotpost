"""Drafts of the text for each site, from the words said in the video. They are made by counting words, without a
language model, so they are a start to edit."""

import collections
import hashlib
import json
import re

from .. import settings
from ..errors import Problem
from ..files import save
from ..project.build import TIMELINE
from ..project.folder import read_shots
from ..project.render import current
from .send import without_notes

TEMPLATE = "{title}\n\n{text}\n\n{hashtags}"
LONGEST_TITLE = 100  # what YouTube shows
RECORD = "drafts.json"  # in the cache folder: the drafts as they were written, to see which ones were edited
COMMON = set(
    """about above across actually after again against all almost alone along already also although always and another any
    anyone anything are around ask away back bad because been before behind being below best better between big both
    bring but call came can cannot come could day did does doing done down during each either else end enough even ever
    every everyone everything far feel few find first for found from full gave get gets getting give goes going good got
    great had half has have having hear here hers high him his hold how into isn its itself just keep kind knew know
    last later least less let like little long look lot low made make makes many may maybe mean might mine more most
    much must near need never new next nice nobody not nothing now off often old once one only onto open other our out
    over own part people place put quite ready really right said same saw say see seem set several she should show side
    since small some someone something still stop such sure take tell than that the their them then there these they
    thing things think this those though three through time today together too took top try turn two under until use used
    using very want was way well went were what when where which while who whole whose why will with within without won
    work would year yes yet you your yours""".split()
)


def sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def topics(text, headings=""):
    """The words and pairs of words that text is most about, best first. Words that are also in headings count double."""
    words = re.findall(r"[a-z]+(?:'[a-z]+)?|[.!?,]", text.lower())
    useful = [word if len(word) > 2 and "'" not in word and word not in COMMON else "" for word in words]
    counts, shown = collections.Counter(filter(None, useful)), set(re.findall(r"[a-z]+", headings.lower()))
    pairs = collections.Counter(a + b for a, b in zip(useful, useful[1:]) if a and b)
    scores = {word: count * (2 if word in shown else 1) for word, count in counts.items()}
    scores |= {pair: count * 2 for pair, count in pairs.items() if count > 1}
    # a word that is said once and not shown says little about the video
    return [word for word, score in sorted(scores.items(), key=lambda s: -s[1]) if score > 1]


def hashtags(own, found, most):
    """Up to `most` hashtags: your own first, then the found words."""
    tags = [*re.findall(r"#\w+", own), *(f"#{word}" for word in found)]
    return list({tag.lower(): tag for tag in reversed(tags)}.values())[::-1][:most]


def fitted(template, said, tags, site):
    """The template filled in for one site, with fewer sentences and then fewer hashtags if it takes less text."""
    title, rest = said[0], said[1:]
    for kept, tagged in [(n, len(tags)) for n in range(len(rest), -1, -1)] + [(0, n) for n in range(len(tags), -1, -1)]:
        filled = template.replace("{title}", title).replace("{text}", " ".join(rest[:kept]))
        text = re.sub(r"\n{3,}", "\n\n", filled.replace("{hashtags}", " ".join(tags[:tagged]))).strip()
        problems = site.limits.problems(without_notes(text), site.limits.shortest, 0, (9, 16))
        if not problems:
            return text, []
    return text, problems


def spoken(project, shots):
    """What is said in the video, or what the scripts say while there are no clips."""
    if any(shot["clips"] for shot in shots):
        timeline = json.loads((current(project)[1] / TIMELINE).read_text("utf-8"))
        return " ".join(text for *_, text in timeline["captions"])
    return " ".join(shot["script"] for shot in shots if shot.get("script"))


def write_drafts(project, sites, replace=False):
    """Write post.SITE.txt for each site. A file that you wrote or changed is kept unless replace."""
    shots, options = read_shots(project), settings.load(project)
    cards = " ".join(shot.get("card") or "" for shot in shots)
    heading = options.cover_title or next((shot["card"] for shot in shots if shot.get("card")), "")
    heading = " ".join(heading.split())  # a card's line breaks are for the picture only
    words = spoken(project, shots)
    said = sentences(words) or [heading.split("|")[0].strip() or project.resolve().name]
    if len(said[0]) > LONGEST_TITLE and heading:
        said = [heading.split("|")[0].strip(), *said]
    template = options.post_text or TEMPLATE
    for shot in shots:
        template = template.replace(f"{{{shot['name']}}}", shot.get("script") or "")
    if unknown := set(re.findall(r"{(\w+)}", template)) - {"title", "text", "hashtags"}:
        raise Problem(f"post_text has {{{min(unknown)}}}, which is not the name of a shot, title, text or hashtags")
    found = topics(words, f"{cards} {options.cover_title}") if options.language == "en" else []
    record = project / "cache" / RECORD
    record.parent.mkdir(exist_ok=True)
    written = json.loads(record.read_text("utf-8")) if record.exists() else {}
    for site in sites:
        text, problems = fitted(template, said, hashtags(options.hashtags, found, site.hashtags), site)
        path, data = project / f"post.{site.name}.txt", f"{text}\n".encode()
        if path.exists() and not replace and hashlib.sha256(path.read_bytes()).hexdigest() != written.get(path.name):
            print(f"\n{path.name}: kept, because it has your changes. Add --replace to write it again")
            continue
        save(path, data)
        written[path.name] = hashlib.sha256(data).hexdigest()
        print(f"\n{path.name}:\n{text}")
        for problem in problems:
            print(f"CHECK {path.name}: {site.name} {problem}; shorten it")
    save(record, json.dumps(written, indent=1).encode())
    if (project / "post.txt").exists():
        print("\nNOTE these go before post.txt, which is now used only for sites without a file of their own")
    print("\nEdit these files before you post.")
