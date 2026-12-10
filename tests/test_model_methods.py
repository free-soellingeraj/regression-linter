"""The methods of a data model that nothing runs for the model, on a made-up shop in each language: which types are
read as data models (pydantic's in Python, a model library's in TypeScript, a coded or stored type in Swift), which
methods are the framework's or the language's own, each kind, and the metrics the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.metrics import CLEAN_CODE, Better
from regression_linter.quality.structure_ratchet import MODELS, MethodKind, ModelMethods, Population, Source
from regression_linter.quality.table import Application, Structure
from regression_linter.readers.languages import Language

BASE = '''"""What every stored row is."""
from pydantic import BaseModel


class Row(BaseModel):
    """A stored row."""
    id: int
'''

ORDERS = '''"""Orders."""
import functools
from dataclasses import dataclass
from typing import NamedTuple

from pydantic import BaseModel, RootModel, computed_field, field_serializer, field_validator, model_validator

from shop.base import Row


class Order(BaseModel):
    """An order."""
    number: int
    lines: tuple[str, ...] = ()

    @field_validator("number", mode="before")
    @classmethod
    def whole(cls, value):
        return int(value)

    @model_validator(mode="after")
    def checked(self):
        return self

    @field_serializer("lines")
    def joined(self, lines):
        return ",".join(lines)

    @computed_field
    @property
    def count(self) -> int:
        return len(self.lines)

    def model_post_init(self, context) -> None:
        pass

    def __str__(self) -> str:
        return str(self.number)

    def card(self) -> str:
        return str(self.number)

    async def sent(self) -> bool:
        return True

    @property
    def first(self) -> str:
        return self.lines[0]

    @first.setter
    def first(self, line: str) -> None:
        pass

    @functools.cached_property
    def last(self) -> str:
        return self.lines[-1]

    @classmethod
    def of(cls, row: dict) -> "Order":
        return cls(number=row["number"])

    @staticmethod
    def parsed(text: str) -> int:
        return int(text)


class Lines(RootModel[list[str]]):
    """An order's lines."""

    def total(self) -> int:
        return len(self.root)


class Stored(Row):
    """A stored order: a pydantic model through the shop's own base."""

    def key(self) -> str:
        return str(self.id)


class Plain:
    """No model."""

    def card(self) -> str:
        return ""


@dataclass
class Parcel:
    """A dataclass: not pydantic's."""
    weight: int

    def heavy(self) -> bool:
        return self.weight > 10


class Pair(NamedTuple):
    """A NamedTuple: not pydantic's."""
    left: int
    right: int

    def swapped(self) -> "Pair":
        return Pair(self.right, self.left)
'''

#: Each method of the module's pydantic models that pydantic does not run, by its kind, in the module's order. A
#: property's setter is a method of its own.
COUNTED = {
    MethodKind.METHOD: ["Order.card", "Order.sent", "Lines.total", "Stored.key"],
    MethodKind.PROPERTY: ["Order.first", "Order.first", "Order.last"],
    MethodKind.CLASSMETHOD: ["Order.of"],
    MethodKind.STATICMETHOD: ["Order.parsed"],
}
FILES = {"shop/__init__.py": "", "shop/base.py": BASE, "shop/orders.py": ORDERS}


def population() -> Population:
    application = Application(name=".", root=".")
    sources = [Source(path=path, text=text, application=application) for path, text in FILES.items()]
    return Population(sources=tuple(sources), structure=Structure(applications=(application,)))


def test_each_method_pydantic_does_not_run_is_counted_as_its_kind_and_nothing_else_is() -> None:
    found = ModelMethods().run(population())
    by_kind = {kind: [f.detail.split("`")[1] for f in found if f.kind == kind] for kind in MethodKind}
    assert by_kind == COUNTED
    assert len(found) == 9


def test_a_finding_says_the_model_the_method_where_it_is_and_its_kind() -> None:
    said = [f.describe() for f in ModelMethods().run(population())]
    assert "shop/orders.py:40 `Order.card`: method" in said
    assert "shop/orders.py:59 `Order.of`: classmethod" in said
    assert "shop/orders.py:77 `Stored.key`: method" in said


def test_the_structure_part_reports_the_whole_judged_and_each_kind_beside_it(tmp_path: pathlib.Path) -> None:
    for path, text in FILES.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    methods = {each.name: each for each in build(tmp_path, "structure").metrics if "model_methods" in each.name}
    assert {name: each.total for name, each in methods.items()} == {
        "structure.model_methods": 9, "structure.model_methods.method": 4, "structure.model_methods.property": 3,
        "structure.model_methods.classmethod": 1, "structure.model_methods.staticmethod": 1}
    whole = methods["structure.model_methods"]
    assert whole.files == {"shop/orders.py": 9}
    assert whole.metric.better is Better.LOWER
    assert whole.metric.source == CLEAN_CODE
    assert "a class of its own" in whole.metric.advice and "mixin" in whole.metric.not_a_fix
    assert methods["structure.model_methods.classmethod"].metric.better is Better.NEITHER


DTO = '''import { IsInt, IsString } from "class-validator";
import { Expose, Type } from "class-transformer";
import * as orm from "typeorm";
import { Injectable } from "@nestjs/common";

export class OrderDto {
  @IsInt()
  number: number;

  @IsString()
  readonly carrier: string = "post";

  @Type(() => Line)
  lines: Line[] = [];

  onSent = (order: OrderDto) => { this.count += 1; };

  constructor(number: number) { this.number = number; }

  @Expose()
  get label(): string { return `#${this.number}`; }

  get first(): Line { return this.lines[0]; }
  set first(line: Line) { this.lines[0] = line; }

  card(): string {
    return String(this.number);
  }

  async sent<T>(to: T): Promise<{ ok: boolean }> {
    return { ok: true };
  }

  static of(row: Row): OrderDto { return new OrderDto(row.number); }

  toJSON() { return { number: this.number }; }

  parse(text: string): number;
  parse(text: any): number { return Number(text); }
}

@orm.Entity()
export class Stored {
  @orm.Column() name: string;

  @orm.BeforeInsert()
  stamp() { this.name = this.name.trim(); }

  key(): string { return this.name; }
}

export class Late extends OrderDto {
  days(): number { return 3; }
}

@Injectable()
export class Sender {
  send(order: OrderDto): void {}
}

export class Plain {
  card(): string { return ""; }
}

export interface Shape { id: string; total(): number }
'''

#: Each method of the TypeScript module's data models that no library and no JavaScript runs, with its line. Not
#: among them: the constructor, `toJSON`, an accessor class-transformer exposes, a method TypeORM runs before an
#: insert, a property that holds a function, an overload's signature, and the classes no model library decorates.
DTO_COUNTED = [
    ("OrderDto.first", 23, MethodKind.PROPERTY), ("OrderDto.first", 24, MethodKind.PROPERTY),
    ("OrderDto.card", 26, MethodKind.METHOD), ("OrderDto.sent", 30, MethodKind.METHOD),
    ("OrderDto.of", 34, MethodKind.STATICMETHOD), ("OrderDto.parse", 39, MethodKind.METHOD),
    ("Stored.key", 49, MethodKind.METHOD),
    ("Late.days", 53, MethodKind.METHOD),            # a model by the class it extends
]

ORDER = '''import Foundation
import SwiftData

struct Order: Codable, Identifiable {
    var number: Int
    var lines: [String] = []
    var seen: Int = 0 { didSet { print(seen) } }
    enum CodingKeys: String, CodingKey { case number, lines }

    init(from decoder: Decoder) throws { number = 0 }
    func encode(to encoder: Encoder) throws {}
    func hash(into hasher: inout Hasher) {}
    static func == (left: Order, right: Order) -> Bool { left.number == right.number }
    var description: String { "order" }

    var total: Int { lines.count }
    func card() -> String { String(number) }
    mutating func add(_ line: String) { lines.append(line) }
    static func parsed(_ text: String) -> Order? { nil }
    subscript(index: Int) -> String { lines[index] }

    struct Line: Decodable {
        var text: String
        func shout() -> String { text.uppercased() }
    }
}

protocol Payload: Encodable {
    func size() -> Int
}

struct Receipt: Payload {
    func size() -> Int { 1 }
}

@Model
final class Trip {
    var name: String
    init(name: String) { self.name = name }
    class func sample() -> Trip { Trip(name: "") }
}

struct Plain {
    func card() -> String { "" }
}
'''

LATE = '''extension Order {
    func late() -> Bool { false }
}

extension Plain {
    func other() {}
}
'''

#: Each method of the Swift modules' data models that neither Swift nor its coder runs, with its line. Not among
#: them: an initializer, a subscript, `encode(to:)`, `hash(into:)`, an operator, `description`, a stored property
#: with an observer, what a protocol only names, and the type that is coded from nothing.
ORDER_COUNTED = [
    ("Order.total", 16, MethodKind.PROPERTY), ("Order.card", 17, MethodKind.METHOD),
    ("Order.add", 18, MethodKind.METHOD), ("Order.parsed", 19, MethodKind.STATICMETHOD),
    ("Line.shout", 24, MethodKind.METHOD),           # a nested type that is a model itself
    ("Receipt.size", 33, MethodKind.METHOD),         # a model by a protocol that is `Encodable`
    ("Trip.sample", 40, MethodKind.CLASSMETHOD),     # SwiftData's `@Model`
]


def carried(language: Language, files: dict[str, str]) -> list[tuple[str, str, int, MethodKind]]:
    application = Application(name=".", root=".")
    sources = [Source(path=path, text=text, application=application) for path, text in files.items()]
    held = Population(sources=tuple(sources), structure=Structure(applications=(application,)))
    found = MODELS[language].carried(sources, held)
    return [(each.source.path, f"{each.model}.{each.method}", each.line, each.kind) for each in found]


def test_typescript_counts_the_methods_of_a_class_a_model_library_decorates() -> None:
    found = carried(Language.TYPESCRIPT, {"web/order.dto.ts": DTO})
    assert found == [("web/order.dto.ts", *each) for each in DTO_COUNTED]


def test_swift_counts_the_methods_of_a_type_that_is_coded_or_stored() -> None:
    found = carried(Language.SWIFT, {"app/Order.swift": ORDER})
    assert found == [("app/Order.swift", *each) for each in ORDER_COUNTED]


def test_a_swift_extension_of_a_model_in_another_file_is_the_models_own() -> None:
    found = carried(Language.SWIFT, {"app/Order.swift": ORDER, "app/Order+Late.swift": LATE})
    assert found[len(ORDER_COUNTED):] == [("app/Order+Late.swift", "Order.late", 2, MethodKind.METHOD)]


def test_every_language_the_package_measures_has_a_reader() -> None:
    assert set(MODELS) == set(Language)


def test_one_number_holds_every_language(tmp_path: pathlib.Path) -> None:
    files = {**FILES, "web/order.dto.ts": DTO, "app/Order.swift": ORDER}
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    whole = {each.name: each for each in build(tmp_path, "structure").metrics}["structure.model_methods"]
    assert whole.files == {
        "shop/orders.py": 9, "web/order.dto.ts": len(DTO_COUNTED), "app/Order.swift": len(ORDER_COUNTED)}
