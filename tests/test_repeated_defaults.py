"""The names given the same default in more than one place, on a made-up shop: each way a name is given a default,
what is the same default and what is not, what says nothing, and the metric the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.metrics import Better
from regression_linter.quality.structure_ratchet import DEFAULTS, Population, RepeatedDefaults, Source
from regression_linter.quality.table import Application, Structure
from regression_linter.readers.languages import Language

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


WEB = '''import { z } from "zod";

export interface Options {
  carrier?: string;
  default: string;
}

enum Carrier { Post = "post", Van = "van" }

export const schema = z.object({
  carrier: z.string().default("post"),
  notes: z.array(z.string()).default([]),
});

export const stored = new Schema({
  days: { type: Number, default: 30 },
});

export class Sender {
  private carrier: string = "post";
  readonly days = 30;
  static most = 30;
  seen: Map<string, number> = new Map();
  onSent = (order: Order) => { this.count += 1; };
  count = 0

  constructor(private readonly region = "eu") {}

  send(order: Order, carrier = "post", days: number = 30, notes?: string[]): void {
    const { region = "eu", retries = 3 } = order.options;
    const kept = order.days ?? 30;
    const where = process.env["REGION"] ?? "eu";
    const page = params.get("page") ?? "1";
    if (kept == 30) { this.count = 5; }
    for (let i = 0; i < 3; i++) { this.count = i; }
  }
}

export function keep(order: Order, { days = 30, tags = [] }: Options = {}): Order {
  return order;
}

yargs.option("page-size", { default: 50, type: "number" });
'''

#: Each default the TypeScript module gives a name, with its line, in the module's order.
WEB_GIVEN = [
    ("carrier", 11),                                    # a schema's field default
    ("days", 16),                                       # a `default` key, named by the property it is the value of
    ("carrier", 20), ("days", 21), ("count", 25),       # a class's properties; not `static`, an arrow, an empty Map
    ("region", 27),                                     # a parameter property
    ("carrier", 29), ("days", 29),                      # a method's parameters
    ("region", 30), ("retries", 30),                    # what a declaration takes apart
    ("days", 31), ("REGION", 32), ("page", 33),         # after `??`: a name, a subscript's key, a call's key
    ("days", 39),                                       # what a parameter takes apart; `tags = []` and `= {}` are empty
    ("page_size", 43),                                  # a `default` key, named by the text its call was handed
]

APP = '''import Foundation

struct Order: Codable {
    var carrier: String = "post"
    let days = 30
    var notes: [String] = []
    static let most = 30
    @Published private(set) var region = "eu"
    var total: Int { lines.count }
    var onSent: (Order) -> Void = { _ in }

    init(carrier: String = "post", note: String? = nil) {
        let local = 30
    }

    func send(to carrier: String = "post", _ days: Int = 30) -> Bool {
        let kept = order.days ?? 30
        let region = ProcessInfo.processInfo.environment["REGION"] ?? "eu"
        let saved = defaults.string(forKey: "carrier") ?? "post"
        let count = counts["post", default: 0]
        return true
    }
}

enum Carrier: String {
    case post = "post"
}
'''

#: Each default the Swift module gives a name, with its line, in the module's order.
APP_GIVEN = [
    ("carrier", 4), ("days", 5), ("region", 8),         # stored properties; not a static one, an empty one, a closure
    ("carrier", 12),                                    # an initializer's parameter; `nil` says nothing
    ("carrier", 16), ("days", 16),                      # a function's parameters, each by its own name, not its label
    ("days", 17), ("REGION", 18), ("carrier", 19),      # after `??`: a name, a subscript's key, a call's key
    ("post", 20),                                       # a dictionary read's `default:`
]


def given(path: str, text: str) -> list[tuple[str, int]]:
    source = Source(path=path, text=text, application=Application(name=".", root="."))
    return [(each.name, each.line) for each in DEFAULTS[source.language].given(source)]


def test_typescript_is_read_by_its_own_ways_of_giving_a_default() -> None:
    assert given("web/lib/orders.ts", WEB) == WEB_GIVEN


def test_swift_is_read_by_its_own_ways_of_giving_a_default() -> None:
    assert given("app/Order.swift", APP) == APP_GIVEN


#: Swift's two texts that C's rules do not end: one over several lines, one with extended delimiters.
HELP = '''struct Help {
    var usage = """
        func send(order: Order, days: Int = 30)
        let kept = days ?? 30
        """
    var pattern = #"carrier ?? "post""#
    var days = 30
}
'''


def test_a_swift_text_over_several_lines_or_with_extended_delimiters_is_one_default_and_holds_none() -> None:
    assert given("app/Help.swift", HELP) == [("usage", 2), ("pattern", 6), ("days", 7)]


def test_a_text_is_the_same_default_however_swift_delimits_it() -> None:
    held = population(("shop/orders.py", "def send(order, carrier='post'):\n    return order\n"),
                      ("app/Order.swift", 'struct Order {\n    var carrier = #"post"#\n}\n'),
                      ("app/Parcel.swift", 'struct Parcel {\n    var carrier = """post"""\n}\n'))
    assert len(RepeatedDefaults().run(held)) == 3


def test_every_language_the_package_measures_has_a_reader() -> None:
    assert set(DEFAULTS) == set(Language)


def test_the_same_default_in_two_languages_is_the_same_default() -> None:
    held = population(("shop/orders.py", "def send(order, days=30, carrier='post'):\n    return order\n"),
                      ("web/lib/orders.ts", "export function send(order: Order, days = 30, carrier = 'van') {}\n"),
                      ("app/Order.swift", 'struct Order {\n    var days: Int = 30\n    var carrier = "post"\n}\n'))
    assert [f.describe() for f in RepeatedDefaults().run(held)] == [
        "shop/orders.py:1 `days = 30`: also declared at web/lib/orders.ts:1, app/Order.swift:2",
        "web/lib/orders.ts:1 `days = 30`: also declared at shop/orders.py:1, app/Order.swift:2",
        "app/Order.swift:2 `days = 30`: also declared at shop/orders.py:1, web/lib/orders.ts:1",
        "shop/orders.py:1 `carrier = 'post'`: also declared at app/Order.swift:3",
        'app/Order.swift:3 `carrier = "post"`: also declared at shop/orders.py:1']
