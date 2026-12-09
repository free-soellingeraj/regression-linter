"""The names bound to a literal alone, on a made-up module: what is counted, as which kind, what is not, that a
settings file is read like any other, and the metrics the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.quality.structure_ratchet import (CONSTANTS, LITERALS, LiteralConstants, LiteralKind,
                                                         Population, Source)
from regression_linter.quality.table import Application, Structure
from regression_linter.readers.languages import Language

MODULE = '''"""A module."""
from enum import StrEnum
from typing import ClassVar, TypeAlias, TypeVar

from pydantic import BaseModel, ConfigDict

__all__ = ["Order"]
PYPROJECT = "pyproject.toml"
SHEBANG = b"#!"
WIDEST = 200
BELOW = -1
SUFFIXES = (".ts", ".tsx")
WORDS = frozenset({"func", "init"})
BINS = [5, 10, (25, 50)]
PY, INIT = ".py", "__init__.py"
FIRST = SECOND = "twice"
ZERO, ONE, YES, NOTHING = 0, 1, True, None
EMPTY: tuple[str, ...] = ()
MIXED = ("a", None)
LABEL = f"order {WIDEST}"
SUM = 2 + 3
TABLE = {"a": 1}
Row = TypeVar("Row")
Key: TypeAlias = "str | int"
OTHER = PYPROJECT


class Carrier(StrEnum):
    POST = "post"


class Order(BaseModel):
    """An order."""
    model_config = ConfigDict(frozen=True)
    __slots__ = ("number",)
    kind: ClassVar[str] = "order"
    carrier: str = "post"
    lines: int = 0
    most: int = 12


def total() -> int:
    local = "inside"
    return len(local)
'''

#: Each name the module binds to a literal alone, by its kind, in the module's order.
COUNTED = {
    LiteralKind.TEXT: ["PYPROJECT", "SHEBANG", "PY", "INIT", "FIRST", "SECOND", "kind", "carrier"],
    LiteralKind.NUMBER: ["WIDEST", "BELOW", "most"],
    LiteralKind.COLLECTION: ["SUFFIXES", "WORDS", "BINS"],
}


def population(path: str, text: str, settings: str | None = None) -> Population:
    application = Application(name=".", root=".", settings=settings)
    source = Source(path=path, text=text, application=application)
    return Population(sources=(source,), structure=Structure(applications=(application,)))


def test_each_name_bound_to_a_literal_alone_is_counted_as_its_kind_and_nothing_else_is() -> None:
    found = LiteralConstants().run(population("shop/orders.py", MODULE))
    by_kind = {kind: [f.detail.split(" = ")[0].strip("`") for f in found if f.kind == kind] for kind in LiteralKind}
    assert by_kind == COUNTED
    assert len(found) == 14


def test_a_finding_says_the_name_the_literal_where_it_is_bound_and_its_kind() -> None:
    said = [f.detail for f in LiteralConstants().run(population("shop/orders.py", MODULE))]
    assert "`PYPROJECT = 'pyproject.toml'` in the module: text" in said
    assert "`INIT = '__init__.py'` in the module: text" in said
    assert "`WORDS = frozenset({'func', 'init'})` in the module: collection" in said
    assert "`most = 12` in Order: number" in said


def test_a_settings_file_is_read_like_any_other() -> None:
    held = population("shop/settings.py", "WIDEST = 200\nNAMES = ('a', 'b')\n", settings="shop/settings.py")
    assert CONSTANTS.run(held) == []
    assert [f.kind for f in LiteralConstants().run(held)] == [LiteralKind.NUMBER, LiteralKind.COLLECTION]


def test_the_structure_part_reports_the_whole_and_each_kind_by_file(tmp_path: pathlib.Path) -> None:
    for path, text in (("shop/orders.py", MODULE), ("shop/prices.py", "RATE = 0.2\n")):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    literal = {each.name: each for each in build(tmp_path, "structure").metrics if "literal_constants" in each.name}
    assert {name: each.total for name, each in literal.items()} == {
        "structure.literal_constants": 15, "structure.literal_constants.text": 8,
        "structure.literal_constants.number": 4, "structure.literal_constants.collection": 3}
    assert literal["structure.literal_constants"].files == {"shop/orders.py": 14, "shop/prices.py": 1}
    assert literal["structure.literal_constants.number"].files == {"shop/orders.py": 3, "shop/prices.py": 1}


WEB = '''import { z } from "zod";

export const PYPROJECT = "pyproject.toml";
const WIDEST = 200;
const BELOW = -1;
export const SUFFIXES = [".ts", ".tsx"] as const;
const WORDS = new Set(["func", "init"]);
const TYPED: ReadonlySet<string> = new Set<string>(["a", "b"]);
const BINS = [5, 10, [25, 50]];
let mode: string = "fast";
var legacy = 3.5;
const FIRST = "a", SECOND = "b", THIRD = make();
const ZERO = 0, ONE = 1;
const YES = true;
const NOTHING = null;
const EMPTY: string[] = [];
const MIXED = ["a", null];
const LABEL = `order ${WIDEST}`;
const PLAIN = `order`;
const SUM = 2 + 3;
const TABLE = { a: 1 };
const OTHER = PYPROJECT;
const made = make("x");
const add = (a: number) => a + 1;
type Key = "a" | "b";

enum Carrier {
  Post = "post",
}

export class Order {
  static readonly KIND = "order";
  carrier: string = "post";
  lines = 0;
  most: number = 12;
  private readonly tags = ["a", "b"];
  optional?: string = "maybe";
  name: string;

  constructor(name: string) {
    this.name = name;
    const local = "inside";
  }

  total(limit = 10): number {
    const local = "inside";
    return local.length + limit;
  }
}

function total(): number {
  const local = "inside";
  return local.length;
}

mode = "slow";
'''

#: Each name the TypeScript module binds to a literal alone, by its kind, in the module's order.
WEB_COUNTED = {
    LiteralKind.TEXT: ["PYPROJECT", "mode", "FIRST", "SECOND", "PLAIN", "KIND", "carrier", "optional"],
    LiteralKind.NUMBER: ["WIDEST", "BELOW", "legacy", "most"],
    LiteralKind.COLLECTION: ["SUFFIXES", "WORDS", "TYPED", "BINS", "tags"],
}

APP = '''import Foundation

let pyproject = "pyproject.toml"
let widest = 200
let below = -1
let suffixes = [".ts", ".tsx"]
let words: Set<String> = ["func", "init"]
let made = Set(["a", "b"])
let typed = Set<String>(["a", "b"])
let bins = [5, 10, 25]
var mode: String = "fast"
let first = "a", second = "b", third = make()
let zero = 0
let yes = true
let nothing: String? = nil
let empty: [String] = []
let label = "order \\(widest)"
let pattern = #"order \\(widest)"#
let usage = """
    let inside = "a text"
    """
let sum = 2 + 3
let table = ["a": 1]
let other = pyproject
let (left, right) = ("a", "b")

enum Carrier: String {
    case post = "post"
    static let fallback = "post"
}

struct Order {
    static let kind = "order"
    var carrier: String = "post"
    var lines = 0
    var most: Int = 12
    let tags = ["a", "b"]
    var name: String
    var watched: Int = 7 {
        didSet { print(watched) }
    }
    var shown: String { "computed" }

    func total(limit: Int = 10) -> Int {
        let local = "inside"
        return local.count + limit
    }
}

protocol Named {
    var name: String { get }
}

extension Order {
    static let limit = 99
}

func total() -> Int {
    let local = "inside"
    return local.count
}
'''

#: Each name the Swift module binds to a literal alone, by its kind, in the module's order.
APP_COUNTED = {
    LiteralKind.TEXT: ["pyproject", "mode", "first", "second", "pattern", "usage", "fallback", "kind", "carrier"],
    LiteralKind.NUMBER: ["widest", "below", "most", "watched", "limit"],
    LiteralKind.COLLECTION: ["suffixes", "words", "made", "typed", "bins", "tags"],
}


def counted(path: str, text: str) -> dict[LiteralKind, list[str]]:
    found = LiteralConstants().run(population(path, text))
    return {kind: [f.detail.split(" = ")[0].strip("`") for f in found if f.kind == kind] for kind in LiteralKind}


def test_typescript_is_read_by_its_own_declarations() -> None:
    assert counted("web/lib/orders.ts", WEB) == WEB_COUNTED


def test_swift_is_read_by_its_own_declarations() -> None:
    assert counted("app/Order.swift", APP) == APP_COUNTED


def test_a_finding_in_typescript_and_in_swift_says_the_type_whose_body_binds_the_name() -> None:
    web = [f.describe() for f in LiteralConstants().run(population("web/lib/orders.ts", WEB))]
    app = [f.describe() for f in LiteralConstants().run(population("app/Order.swift", APP))]
    assert 'web/lib/orders.ts:6 `SUFFIXES = [".ts",".tsx"]` in the module: collection' in web
    assert 'web/lib/orders.ts:32 `KIND = "order"` in Order: text' in web
    assert 'app/Order.swift:29 `fallback = "post"` in Carrier: text' in app
    assert "app/Order.swift:55 `limit = 99` in Order: number" in app


def test_a_swift_text_of_several_lines_is_quoted_on_one() -> None:
    said = [f.detail for f in LiteralConstants().run(population("app/Order.swift", APP)) if "usage" in f.detail]
    assert said == ['`usage = """ let inside = "a text" """` in the module: text']


def test_every_language_the_package_measures_has_a_reader() -> None:
    assert set(LITERALS) == set(Language)
