"""The names given the same default in more than one place, on a made-up shop: each way a name is given a default,
what is the same default and what is not, what says nothing, and the metric the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from quality.structure_ratchet import Population, RepeatedDefaults, Source
from quality.table import Application, Structure
from regression_linter.data import build
from regression_linter.metrics import Better

ORDERS = '''"""Orders."""
import os
from argparse import ArgumentParser

from pydantic import BaseModel, Field


class Settings(BaseModel):
    """What the shop is told."""
    carrier: str = "post"
    days: int = Field(default=30, description="how long an order is kept")
    notes: list[str] = Field(default_factory=list)
    tags: tuple[str, ...] = ()
    code: str = Field(description="the shop's code")


def send(order, carrier="post", days=30, notes=None):
    return order, carrier, days, notes


def keep(order, *, days: int = 3 * 10, tags=()):
    return order, days, tags


def read(raw, args, http):
    carrier = raw.get("carrier", "post")
    days = getattr(args, "days", 30)
    region = os.environ.get("REGION", "eu")
    where = os.getenv("REGION", "eu")
    page = http.get("/orders", "post")
    return carrier, days, region, where, page


def command():
    parser = ArgumentParser()
    parser.add_argument("-c", "--carrier", default="post")
    parser.add_argument("--region", default="us")
    return parser
'''

#: Each name the module gives the same default in more than one place, and the lines it does so on.
REPEATED = {
    # the field, `send`'s parameter, the read by its key, the option
    "carrier": [10, 17, 26, 36],
    # the field's `default`, `send`'s parameter, `keep`'s (`3 * 10` works out to 30), `getattr`
    "days": [11, 17, 21, 27],
    # the two reads of the environment
    "REGION": [28, 29],
}


def population(*modules: tuple[str, str]) -> Population:
    application = Application(name=".", root=".")
    sources = [Source(path=path, text=text, application=application) for path, text in modules]
    return Population(sources=tuple(sources), structure=Structure(applications=(application,)))


def found(text: str) -> list[str]:
    return [f.detail for f in RepeatedDefaults().run(population(("shop/orders.py", text)))]


def test_each_way_a_name_is_given_a_default_is_read_and_each_place_is_one_finding() -> None:
    findings = RepeatedDefaults().run(population(("shop/orders.py", ORDERS)))
    lines: dict[str, list[int]] = {}
    for finding in findings:
        lines.setdefault(finding.detail.split(" = ")[0].strip("`"), []).append(finding.line)
    assert {name: sorted(at) for name, at in lines.items()} == REPEATED
    assert len(findings) == 10


def test_a_finding_says_the_name_the_default_and_where_else_it_is_given() -> None:
    said = found(ORDERS)
    assert "`REGION = 'eu'`: also declared at shop/orders.py:29" in said
    assert "`days = 3 * 10`: also declared at shop/orders.py:11, shop/orders.py:17, shop/orders.py:27" in said


def twice(default: str) -> str:
    """Two functions that give `kept` the same default."""
    return f"def one(kept={default}):\n    return kept\n\n\ndef two(kept={default}):\n    return kept\n"


def test_what_says_nothing_is_given_is_no_default() -> None:
    nothing = ("None", "...", "''", "b''", "()", "[]", "{}", "dict()", "frozenset()")
    for default in nothing:
        assert found(twice(default)) == []
    made = "@dataclass\nclass {name}:\n    rows: list = field(default_factory=list)\n\n\n"
    lists = "from dataclasses import dataclass, field\n\n\n" + made.format(name="One") + made.format(name="Two")
    assert found(lists) == []


def test_a_truth_value_and_a_number_are_defaults() -> None:
    for default in ("False", "True", "0", "1"):
        assert len(found(twice(default))) == 2


def test_two_places_that_name_one_constant_give_the_same_default_twice() -> None:
    text = "LEDGER = 'ledger.json'\n\n\n" + twice("LEDGER").replace("kept", "path")
    assert found(text) == ["`path = LEDGER`: also declared at shop/orders.py:8",
                           "`path = LEDGER`: also declared at shop/orders.py:4"]


def test_another_default_or_another_name_is_not_the_same() -> None:
    assert found("def one(days=30):\n    return days\n\n\ndef two(days=60):\n    return days\n") == []
    assert found("def one(days=30):\n    return days\n\n\ndef two(most=30):\n    return most\n") == []


def test_what_a_class_keeps_for_itself_a_lambda_and_a_call_that_hands_no_default_are_not_read() -> None:
    own = ("from typing import ClassVar\n\n\nclass One:\n    kind: ClassVar[str] = 'order'\n\n\n"
           "class Two:\n    kind: ClassVar[str] = 'order'\n")
    assert found(own) == []
    assert found("one = lambda row='a': row\ntwo = lambda row='a': row\n") == []
    column = "class {name}:\n    id: int = mapped_column(primary_key=True)\n\n\n"
    column = "from sqlalchemy.orm import mapped_column\n\n\n" + column.format(name="One") + column.format(name="Two")
    assert found(column) == []


def test_an_object_of_a_class_is_a_default() -> None:
    text = ("class Clock:\n    pass\n\n\nclass One:\n    clock: Clock = Clock()\n\n\n"
            "def two(clock=Clock()):\n    return clock\n")
    assert len(found(text)) == 2


def test_a_default_two_readings_find_is_given_once() -> None:
    assert found("class Options:\n    name: str = Option('--name', default='shop')\n") == []


def test_the_same_default_in_two_files_is_found_in_each(tmp_path: pathlib.Path) -> None:
    files = {"shop/base.py": "def of_commit(rev='HEAD'):\n    return rev\n",
             "shop/tree.py": "def history(path, rev='HEAD', count=5):\n    return path, rev, count\n"}
    held = population(*files.items())
    assert [f.describe() for f in RepeatedDefaults().run(held)] == [
        "shop/base.py:1 `rev = 'HEAD'`: also declared at shop/tree.py:1",
        "shop/tree.py:1 `rev = 'HEAD'`: also declared at shop/base.py:1"]
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    by_name = {each.name: each for each in build(tmp_path, "structure").metrics}
    repeated = by_name["structure.repeated_defaults"]
    assert (repeated.total, repeated.files) == (2, {"shop/base.py": 1, "shop/tree.py": 1})
    assert repeated.metric.better is Better.LOWER
    assert "one place" in repeated.metric.advice and "None" in repeated.metric.not_a_fix
