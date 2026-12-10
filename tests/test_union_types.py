"""The unions of types a module writes out, on a made-up module in each language: which annotations and which
declarations are counted, as what, what is not, and the metrics the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.quality.structure_ratchet import UNIONS, Place, Population, Source, UnionTypes
from regression_linter.quality.table import Application, Structure
from regression_linter.readers.languages import Language

MODULE = '''"""A module."""
import re
from typing import Annotated, Callable, ClassVar, Literal, Optional, TypeAlias, Union


class Parcel:
    """A parcel."""


class Letter:
    """A letter."""


Sendable = Parcel | Letter
Posted: TypeAlias = "Parcel | Letter"
Either = Union[Parcel, Letter]
Maybe = Optional[Parcel]
FLAGS = re.I | re.M
Size = Literal["small"] | Literal["large"]
NEWEST: list[Parcel | Letter] = []


class Order:
    """An order."""
    held: ClassVar[list[Parcel | Letter]] = []
    note: str | None = None
    size: Literal["small", "large"] = "small"
    weight: Annotated[int, "grams | ounces"] = 0
    label: "Parcel | Letter | None" = None


def send(what: Parcel | Letter, to: str, *rest: int | str, when: Optional[Union[int, str]] = None,
         **more: str | None) -> Parcel | None:
    """Send it."""


def sort(by: Callable[[Parcel | Letter], int]) -> Union[Parcel, Letter, None]:
    """Sort them."""
    local: int | str = 0
    mask = 1 | 2
    return None if local and mask else None


async def weigh(what: Parcel) -> int | float:
    """Weigh it."""
    return 0
'''

#: What each counted place is the type of, by where it stands, in the module's order.
COUNTED = {
    Place.PARAMETER: ["what", "rest", "when", "by"],
    Place.RESULT: ["sort", "weigh"],
    Place.VARIABLE: ["NEWEST", "held", "label", "local"],
    Place.DECLARED: ["Sendable", "Posted", "Either"],
}

WEB = '''import { z } from "zod";

interface Parcel { weight: number }
interface Letter { pages: number }

export type Sendable = Parcel | Letter;
type Size = "small" | "large";
type Maybe = Parcel | null;
type Shape =
  | { kind: "circle"; radius: number }
  | { kind: "square"; side: number };
type Pair<T extends Parcel | Letter> = [T, T];

export const newest: Array<Parcel | Letter> = [];
const flags = READ | WRITE;
let width: number | "auto" = "auto";

export interface Order {
  held: Parcel | Letter;
  note?: string | null;
  size: "small" | "large";
  pick(by: (what: Parcel | Letter) => number): Parcel | undefined;
  byName: Record<string, { last: Parcel | Letter }>;
}

export class Depot {
  private stock: Map<string, Parcel | Letter> = new Map();
  mask = flags ? 1 : 2 | 4;

  constructor(private readonly gate: Parcel | Letter | null) {}

  send(what: Parcel | Letter, to?: string): Promise<Parcel | Letter> {
    const cast = what as Parcel | Letter;
    const bits = to ? 1 | 2 : 0;
    const options = { a: bits | 4, b: cast };
    return this.post(what, options);
  }
}

export function weigh(what: Parcel): number | string {
  return what.weight;
}

export const sort = (a: Parcel, b: Parcel | Letter): number => a.weight | 0;
'''

WEB_COUNTED = {
    Place.PARAMETER: ["what", "gate", "what", "b"],
    Place.RESULT: ["send", "weigh"],
    Place.VARIABLE: ["newest", "width", "held", "last", "stock"],
    Place.DECLARED: ["Sendable", "Shape"],
}

APP = '''import Foundation

enum Carrier: String {
    case post = "post"
    case courier
}

enum Parcel {
    case box(weight: Int)
    case tube(length: Int, width: Int)
    case none
}

indirect enum Route {
    case stop(String), leg(Route, Route)
}

enum Found {
    case nothing
    case some(Parcel)
}

struct Depot {
    var held: any Sendable & Codable
    enum State { case idle; case moving(to: String); case failed(Error) }

    func send(_ what: Parcel) -> Result<Parcel, Error> {
        switch what {
        case .box(let weight): return .success(.box(weight: weight))
        case .tube(let length, let width): return .success(.tube(length: length, width: width))
        default: return .failure(NSError())
        }
    }
}
'''

APP_COUNTED = {Place.PARAMETER: [], Place.RESULT: [], Place.VARIABLE: [], Place.DECLARED: ["Parcel", "Route", "State"]}


def population(path: str, text: str) -> Population:
    application = Application(name=".", root=".")
    source = Source(path=path, text=text, application=application)
    return Population(sources=(source,), structure=Structure(applications=(application,)))


def counted(path: str, text: str) -> dict[Place, list[str]]:
    found = sorted(UnionTypes().run(population(path, text)), key=lambda each: each.line)
    return {place: [f.detail.split(", of ")[1].split(":")[0] for f in found if f.kind == place] for place in Place}


def test_each_annotation_and_each_declaration_that_holds_a_union_of_types_is_counted_where_it_stands() -> None:
    assert counted("shop/orders.py", MODULE) == COUNTED


def test_a_finding_quotes_the_type_and_says_what_it_is_the_type_of_and_where_it_stands() -> None:
    said = [f.describe() for f in UnionTypes().run(population("shop/orders.py", MODULE))]
    assert "shop/orders.py:20 `list[Parcel | Letter]`, of NEWEST: variable" in said
    assert "shop/orders.py:29 `'Parcel | Letter | None'`, of label: variable" in said
    assert "shop/orders.py:32 `Optional[Union[int, str]]`, of when: parameter" in said
    assert "shop/orders.py:37 `Union[Parcel, Letter, None]`, of sort: result" in said
    assert "shop/orders.py:16 `Union[Parcel, Letter]`, of Either: declared" in said


def test_typescript_is_read_by_its_own_annotations() -> None:
    assert counted("web/lib/orders.ts", WEB) == WEB_COUNTED


def test_swift_is_read_by_its_own_enumerations() -> None:
    assert counted("app/Order.swift", APP) == APP_COUNTED


def test_a_finding_in_typescript_quotes_the_line_and_in_swift_the_cases_that_carry_a_value() -> None:
    web = [f.describe() for f in UnionTypes().run(population("web/lib/orders.ts", WEB))]
    app = [f.describe() for f in UnionTypes().run(population("app/Order.swift", APP))]
    assert "web/lib/orders.ts:6 `export type Sendable = Parcel | Letter;`, of Sendable: declared" in web
    assert "web/lib/orders.ts:9 `type Shape =`, of Shape: declared" in web
    assert "web/lib/orders.ts:40 `export function weigh(what: Parcel): number | string {`, of weigh: result" in web
    assert "app/Order.swift:8 `box, tube`, of Parcel: declared" in app
    assert "app/Order.swift:25 `moving, failed`, of State: declared" in app


def test_the_structure_part_reports_the_whole_and_each_place_by_file(tmp_path: pathlib.Path) -> None:
    files = (("shop/orders.py", MODULE), ("web/lib/orders.ts", WEB), ("app/Order.swift", APP))
    for path, text in files:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    unions = {each.name: each for each in build(tmp_path, "structure").metrics if "union_types" in each.name}
    assert {name: each.total for name, each in unions.items()} == {
        "structure.union_types": 29, "structure.union_types.parameter": 8, "structure.union_types.result": 4,
        "structure.union_types.variable": 9, "structure.union_types.declared": 8}
    assert unions["structure.union_types"].files == {
        "shop/orders.py": 13, "web/lib/orders.ts": 13, "app/Order.swift": 3}
    assert unions["structure.union_types"].metric.better == "lower"
    assert unions["structure.union_types.declared"].metric.better == "neither"


def test_every_language_the_package_measures_has_a_reader() -> None:
    assert set(UNIONS) == set(Language)
