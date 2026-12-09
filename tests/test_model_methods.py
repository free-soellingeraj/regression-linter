"""The methods of a pydantic model that pydantic does not run, on a made-up shop: which classes are read, which
methods are pydantic's own, each kind, and the metrics the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from quality.structure_ratchet import MethodKind, ModelMethods, Population, Source
from quality.table import Application, Structure
from regression_linter.data import build
from regression_linter.metrics import Better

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
    assert "a class of its own" in whole.metric.advice and "mixin" in whole.metric.not_a_fix
    assert methods["structure.model_methods.classmethod"].metric.better is Better.NEITHER
