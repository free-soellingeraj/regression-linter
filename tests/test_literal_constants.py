"""The names bound to a literal alone, on a made-up module: what is counted, as which kind, what is not, that a
settings file is read like any other, and the metrics the structure part reports them as."""
from __future__ import annotations

import pathlib
import subprocess

from quality.structure_ratchet import CONSTANTS, LiteralConstants, LiteralKind, Population, Source
from quality.table import Application, Structure
from regression_linter.data import build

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
