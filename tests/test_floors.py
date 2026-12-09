"""A record that may only fall, held on a made-up record: what `Floor` does with each flag, and how `Kept` reads and
writes its text."""
from __future__ import annotations

import pathlib

import pytest

from regression_linter.quality.floor_record import Answer, Finding, Floor, HandedBack, Keeping, Kept, Standing, Written


class Tally(Kept):
    """A made-up record: one number for each thing counted."""
    counts: dict[str, int]

    def dump(self, path: pathlib.Path) -> None:
        path.write_text(self.text(), encoding="utf-8")


NOW = Tally(counts={"long functions": 2, "copies": 1})
RISEN = Tally(counts={"long functions": 2, "copies": 2})
FALLEN = Tally(counts={"long functions": 2, "copies": 0})
ROSE = Standing(findings=((Finding.ROSE, "ROSE copies: 1 -> 2"),))
FELL = Standing(findings=((Finding.FELL, "FELL copies: 1 -> 0"),))
HELD = Standing(findings=())
INSTEAD = "take a copy out instead"


@pytest.fixture
def floor(tmp_path: pathlib.Path) -> Floor:
    return Floor(tmp_path / "record.json", "the record", INSTEAD)


def written(floor: Floor) -> str:
    return floor.path.read_text(encoding="utf-8")


def test_begin_writes_where_there_is_none_and_refuses_where_there_is_one(floor: Floor) -> None:
    assert not floor.standing()
    assert floor.begin(NOW) == 0
    assert floor.standing() and written(floor) == NOW.text()
    assert floor.begin(RISEN) == 1
    assert written(floor) == NOW.text()


def test_hold_refuses_a_rise_on_write(floor: Floor, capsys: pytest.CaptureFixture[str]) -> None:
    NOW.dump(floor.path)
    assert floor.hold(RISEN, ROSE, write=True) == 1
    assert written(floor) == NOW.text()
    said = capsys.readouterr().out
    assert said.startswith("REFUSED") and INSTEAD in said and "ROSE copies" in said


def test_hold_writes_a_fall(floor: Floor) -> None:
    NOW.dump(floor.path)
    assert floor.hold(FALLEN, FELL, write=True) == 0
    assert Tally.load(floor.path) == FALLEN


def test_a_fall_is_red_with_no_flag_and_a_held_tree_is_green(floor: Floor) -> None:
    NOW.dump(floor.path)
    assert floor.hold(FALLEN, FELL, write=False) == 1
    assert Tally.load(floor.path) == NOW
    assert floor.hold(NOW, HELD, write=False) == 0


def test_report_prints_and_judges_nothing(floor: Floor, capsys: pytest.CaptureFixture[str]) -> None:
    code = floor.answer(report=True, init=False, write=True, lines=["copies 2"], now=RISEN, standing=ROSE)
    assert code == 0 and capsys.readouterr().out == "copies 2\n"
    assert not floor.path.exists()


def test_with_no_record_only_init_makes_one(floor: Floor) -> None:
    assert floor.answer(report=False, init=False, write=True, lines=[], now=NOW, standing=None) == 1
    assert not floor.path.exists()
    assert floor.answer(report=False, init=True, write=False, lines=[], now=NOW, standing=None) == 0
    assert Tally.load(floor.path) == NOW


def test_text_is_one_text_in_any_key_order() -> None:
    one, other = Tally(counts={"a": 1, "b": 2}), Tally(counts={"b": 2, "a": 1})
    assert one.text() == other.text()
    assert one.text().endswith("}\n") and not one.text().endswith("\n\n")


def test_load_reads_back_what_dump_wrote(tmp_path: pathlib.Path) -> None:
    path = tmp_path / "record.json"
    NOW.dump(path)
    assert Tally.load(path) == NOW


def test_an_answer_prints_what_it_said_and_returns_its_code(capsys: pytest.CaptureFixture[str]) -> None:
    answer = Answer(code=1, said="ROSE copies: 1 -> 2", writes=(Written(path="floors/record.json", text="{}\n"),))
    assert answer.shown() == 1 and capsys.readouterr().out == "ROSE copies: 1 -> 2\n"
    assert answer.writes[0].path == "floors/record.json" and Answer(code=0, said="").writes == ()


class Handed(Kept):
    """A made-up record of the package: it has no writer of its own."""
    counts: dict[str, int]


HANDED = Handed(counts={"long functions": 2})
KEEPING = Keeping(record="floors/record.json", lock_in="python -m tools.floor --write", instead=INSTEAD,
                  fallen="fell: {command}")


def test_answered_hands_the_record_back_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    floor = Floor.kept(tmp_path, KEEPING)
    begun = floor.answered(report=False, init=True, write=False, lines=[], now=HANDED, standing=None)
    assert begun.code == 0 and begun.writes == (Written(path=KEEPING.record, text=HANDED.text()),)
    assert not floor.standing(), "the floor wrote nothing"
    fell = floor.held(HANDED, FELL, write=True)
    assert fell.code == 0 and fell.writes == begun.writes and "FELL copies" in fell.said
    rose = floor.held(HANDED, ROSE, write=True)
    assert rose.code == 1 and rose.writes == () and rose.said.startswith("REFUSED") and INSTEAD in rose.said
    held = floor.answered(report=False, init=False, write=False, lines=[], now=HANDED, standing=FELL)
    assert held.code == 1 and held.writes == ()
    said = floor.answered(report=True, init=False, write=True, lines=["copies 2", "sites 1"], now=HANDED, standing=ROSE)
    assert said == Answer(code=0, said="copies 2\nsites 1")


def test_a_record_of_the_package_refuses_to_write_itself(tmp_path: pathlib.Path) -> None:
    with pytest.raises(HandedBack, match="handed back"):
        HANDED.dump(tmp_path / "record.json")
    assert not (tmp_path / "record.json").exists()


def test_the_flags_are_one_at_a_time() -> None:
    parser = Floor.parser("a count", "print what was counted")
    assert parser.parse_args(["--write"]).write
    with pytest.raises(SystemExit):
        parser.parse_args(["--write", "--init"])
