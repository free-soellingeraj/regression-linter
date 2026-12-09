"""The counts' base, on a made-up pair of closed sets: a number a later version names is kept as `Unnamed`, a count
the repository does not name is refused, and two readings differ number by number, the neutral ones never worse."""
from __future__ import annotations

from collections.abc import Iterator
from enum import StrEnum
from typing import ClassVar

import pytest
from pydantic import ValidationError

from regression_linter.config import RepoPath
from regression_linter.quality.counts import Count, Moved, Reading, Tally, Unnamed


class Name(StrEnum):
    """A made-up repository's counts."""
    SHAPE = "shape"
    COPIES = "copies"


class Number(StrEnum):
    """A made-up repository's numbers."""
    LONG_FUNCTIONS = "functions over a page"
    COPIED_LINES = "copied lines"
    SITES = "sites"


class Shape(Count[dict[str, float]]):
    """A made-up count: its record is one total for each number."""
    name: ClassVar[Name] = Name.SHAPE
    record: ClassVar[RepoPath] = RepoPath("floors/shape.json")
    numbers: ClassVar[tuple[Number, ...]] = (Number.LONG_FUNCTIONS, Number.COPIED_LINES, Number.SITES)
    neutral: ClassVar[frozenset[Number]] = frozenset({Number.SITES})

    def made(self) -> dict[str, float]:
        return {number.value: 1.0 for number in self.numbers}

    def parsed(self, text: str) -> dict[str, float]:
        return {line.split("=")[0]: float(line.split("=")[1]) for line in text.splitlines()}

    def tallies(self, record: dict[str, float]) -> Iterator[Tally[Number]]:
        for words, total in reversed(record.items()):
            yield Tally(number=Number(words), total=total)


A, B = RepoPath("a.py"), RepoPath("b.py")


def reading(a: float, b: float) -> Reading[Name, Number]:
    files = [(A, a), (B, b)]
    tallies = [Tally.of_files(number, files) for number in Shape.numbers]
    return Reading(count=Name.SHAPE, tallies=tuple(tallies))


def test_a_number_a_later_version_names_is_kept_unnamed() -> None:
    text = ('{"count": "shape", "tallies": [{"number": "copied lines", "total": 3},'
            ' {"number": "lines in a file", "total": 9}]}')
    read = Reading[Name, Number].model_validate_json(text)
    assert [tally.number for tally in read.named] == [Number.COPIED_LINES]
    assert read.unnamed == (Unnamed(number="lines in a file", total=9),)
    assert read.of(Number.COPIED_LINES) is not None and read.of(Number.LONG_FUNCTIONS) is None


def test_a_count_the_repository_does_not_name_is_refused() -> None:
    with pytest.raises(ValidationError):
        Reading[Name, Number].model_validate_json('{"count": "sizes", "tallies": []}')


def test_a_reading_comes_back_from_its_text() -> None:
    made = reading(2, 5)
    assert Reading[Name, Number].model_validate_json(made.model_dump_json()) == made


def test_two_readings_differ_number_by_number_and_in_the_files_touched() -> None:
    moved = {each.number: each for each in Shape().differ(reading(2, 5), reading(1, 7), frozenset({A}))}
    assert moved[Number.LONG_FUNCTIONS] == Moved(number=Number.LONG_FUNCTIONS, before=7, after=8, touched_before=2,
                                                 touched_after=1)
    assert moved[Number.LONG_FUNCTIONS].worse and moved[Number.LONG_FUNCTIONS].moved
    assert moved[Number.SITES].neutral and not moved[Number.SITES].worse


def test_a_number_one_reading_lacks_is_not_compared() -> None:
    before = Reading(count=Name.SHAPE, tallies=(Tally(number=Number.SITES, total=1),))
    assert [each.number for each in Shape().differ(before, reading(1, 1), frozenset())] == [Number.SITES]


def test_a_reading_holds_the_numbers_in_the_count_s_order() -> None:
    held = Shape().held("copied lines=4\nsites=2\nfunctions over a page=1")
    assert held.count is Name.SHAPE and [tally.number for tally in held.tallies] == list(Shape.numbers)
    assert Shape().read().of(Number.SITES) == Tally(number=Number.SITES, total=1)


def test_a_tally_of_paths_counts_each_thing_by_its_file() -> None:
    tally = Tally.of_paths(Number.SITES, [A, B, A])
    assert tally.total == 3 and tally.files == {A: 2, B: 1}
    assert tally.within(frozenset({A})) == 2 and Tally(number=Number.SITES, total=3).within(frozenset({A})) is None
