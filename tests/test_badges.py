"""The README's badges: one for each language the package reads, and none for a language it does not.

A badge only states: nothing behind it is measured. So each is held here to `Language`, the set the readers are kept
by, and a language is given a badge by being a member there and in no other way.
"""
from __future__ import annotations

import pathlib
import re
from typing import NamedTuple

from regression_linter.readers.languages import Language

README = pathlib.Path(__file__).resolve().parents[1] / "README.md"
#: A badge as the README writes one: the image's words for a reader who cannot see it, the name drawn on it, its
#: colour, its logo by the icon set's name for it, and the section it leads to.
BADGE = re.compile(r"\[!\[(?P<said>[^\]]+)\]\(https://img\.shields\.io/badge/(?P<drawn>[^-?)]+)-(?P<colour>[0-9A-F]{6})"
                   r"\?logo=(?P<logo>[a-z0-9]+)&logoColor=white\)\]\(#(?P<section>[a-z-]+)\)")
#: Any image drawn by the badge service, whatever its form.
DRAWN = "https://img.shields.io/"


class Badge(NamedTuple):
    """One badge of the README."""
    said: str
    drawn: str
    logo: str
    section: str


def badges(text: str) -> list[Badge]:
    """Every badge a text holds, in its order."""
    return [Badge(said=found["said"], drawn=found["drawn"], logo=found["logo"], section=found["section"])
            for found in BADGE.finditer(text)]


def test_each_language_read_has_one_badge_and_no_other_language_has() -> None:
    found = badges(README.read_text(encoding="utf-8"))
    # The icon set names each language as `Language` does, so a badge's logo is its language.
    assert sorted(badge.logo for badge in found) == sorted(language.value for language in Language)
    for language in Language:
        (badge,) = [each for each in found if each.logo == language.value]
        assert badge.drawn.lower() == language.value
        assert badge.said == badge.drawn


def test_no_badge_is_written_in_a_form_this_test_does_not_read() -> None:
    text = README.read_text(encoding="utf-8")
    assert text.count(DRAWN) == len(badges(text))


def test_each_badge_leads_to_the_section_that_says_what_is_read_in_the_language() -> None:
    text = README.read_text(encoding="utf-8")
    sections = {heading.removeprefix("## ").lower().replace(" ", "-") for heading in text.splitlines()
                if heading.startswith("## ")}
    assert {badge.section for badge in badges(text)} == {"languages"}
    assert "languages" in sections


def test_the_badges_stand_between_the_title_and_the_first_paragraph() -> None:
    lines = README.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("# ")
    assert [bool(BADGE.fullmatch(line)) for line in lines[2:2 + len(Language)]] == [True] * len(Language)
    assert lines[2 + len(Language)] == ""


def test_a_badge_for_a_language_that_is_not_read_is_found() -> None:
    planted = "[![Cobol](https://img.shields.io/badge/Cobol-000000?logo=cobol&logoColor=white)](#languages)"
    assert [badge.logo for badge in badges(planted)] == ["cobol"]
    assert "cobol" not in {language.value for language in Language}
