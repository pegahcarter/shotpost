import re

import pytest

from shotpost.errors import Problem
from shotpost.posting import drafts
from shotpost.posting.sites import SITES

SAID = (
    "Can you freeze eggs? Yes, and they keep for a year. Crack the eggs first, because whole eggs burst in the freezer. "
    "Beat them with a pinch of salt. Then pour the eggs into a freezer bag, press out the air and freeze it flat. "
    "Write the date on the freezer bag."
)
ALL = [site() for site in SITES.values()]


@pytest.fixture
def write(project):
    def write(replace=False, sites=ALL, script=SAID, **settings):
        project.shots(dict(name="opening", kind="talk", script=script, card="Freeze your eggs"), **settings)
        drafts.write_drafts(project.path, sites, replace)
        return {p.name.split(".")[1]: p.read_text() for p in project.path.glob("post.*.txt")}

    return write


def test_every_site_gets_a_text_it_takes(write):
    made = write(script=f"{SAID} " * 60)
    assert set(made) == set(SITES)
    for site in ALL:
        assert not site.limits.problems(made[site.name].strip(), 60, 0, (9, 16))
        assert made[site.name].startswith("Can you freeze eggs?\n")
        assert 1 <= len(re.findall(r"#\w+", made[site.name])) <= site.hashtags
    assert len(made["bluesky"]) <= 300 < len(made["instagram"])


def test_hashtags_are_your_own_and_then_what_the_video_is_about(write):
    tags = re.findall(r"#\w+", write(hashtags="#Cooking #kitchen")["instagram"])
    assert tags[:2] == ["#Cooking", "#kitchen"]
    assert set(tags[2:]) <= {"#eggs", "#freeze", "#freezer", "#freezerbag", "#bag"} and len(tags) == 5


def test_your_own_layout_is_kept(write, capsys):
    made = write(post_text="{opening}\n\nNot advice.", script="Hello there.")
    assert made["youtube"] == "Hello there.\n\nNot advice.\n"
    write(True, post_text="x" * 400)
    assert "CHECK post.bluesky.txt: bluesky takes 300 characters" in capsys.readouterr().out


def test_notes_in_the_layout_are_kept_but_not_counted(write):
    notes = f"---\n{'Ask Sam first. ' * 30}"
    made = write(post_text=f"{{title}}\n\n{{text}}\n\n{notes}")["bluesky"]
    assert "Beat them with a pinch of salt." in made and made.endswith("Ask Sam first.\n")


def test_a_name_that_is_no_shot_is_an_error(write):
    with pytest.raises(Problem, match="{dish}, which is not the name of a shot"):
        write(post_text="{title} {dish}")


def test_a_changed_draft_is_kept_until_you_ask(write, project):
    write()
    (project.path / "post.youtube.txt").write_text("mine")
    made = write(script="Something else.")
    assert made["youtube"] == "mine" and made["bluesky"].startswith("Something else.")
    assert write(True, script="Something else.")["youtube"].startswith("Something else.")


def test_only_the_sites_you_name(write):
    assert set(write(sites=[SITES["bluesky"]()])) == {"bluesky"}


def test_no_words_at_all_still_gives_a_title(write):
    assert write(script="")["youtube"].startswith("Freeze your eggs")


def test_a_line_break_in_a_card_stays_out_of_the_title(project):
    project.shots(dict(name="opening", kind="talk", card="Freeze\nyour eggs"))
    drafts.write_drafts(project.path, ALL)
    assert (project.path / "post.youtube.txt").read_text().startswith("Freeze your eggs")
