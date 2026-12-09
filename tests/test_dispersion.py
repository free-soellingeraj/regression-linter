"""The dispersion of declarations: a made-up shop's enums and data models in Python, TypeScript and Swift, counted
by file and folder for each language and in all; tests and generated files left out; and the homes a repository
names changing only the numbers outside them."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.metrics import NAMED_BY, NOT_JUDGED, REFACTORING_TO_PATTERNS, Antipattern
from regression_linter.quality.area import RegressionData
from regression_linter.quality.dispersion import SPRAWL, Number

FILES = {
    "shop/__init__.py": "",
    "shop/base.py": 'from enum import StrEnum\n\n\nclass Coded(StrEnum):\n    """A closed set with a code."""\n',
    "shop/sets.py": ("import enum\nfrom enum import Enum\n\n\nclass Status(enum.StrEnum):\n    OPEN = \"open\"\n\n\n"
                     "class Size(Enum):\n    SMALL = 1\n"),
    "shop/orders.py": ("from dataclasses import dataclass\n\nfrom pydantic import BaseModel\n\n"
                       "from shop.base import Coded\n\n\nclass Channel(Coded):\n    SHOP = \"shop\"\n\n\n"
                       "class Order(BaseModel):\n    number: str\n\n\n@dataclass\nclass Line:\n    quantity: int\n\n\n"
                       "class Clerk:\n    def name(self) -> str:\n        return \"clerk\"\n"),
    "shop/tests/test_orders.py": ("from enum import StrEnum\n\nfrom pydantic import BaseModel\n\n\n"
                                  "class Fake(StrEnum):\n    A = \"a\"\n\n\nclass Row(BaseModel):\n    id: int\n"),
    "shop/schema.py": "from pydantic import BaseModel\n\n\nclass Made(BaseModel):\n    x: int\n",
    "web/lib/types.ts": ('export enum Color { Red = "red" }\nexport type Mode = "light" | "dark";\n'
                         'export type One = "only";\nexport interface Cart { items: number }\n'
                         "export type Totals = { sum: number };\nexport type Id = string;\n"),
    "web/lib/cart.ts": "export interface Basket { count: number }\n",
    "web/lib/cart.test.ts": 'export enum Seen { A = "a" }\nexport interface Probe { x: number }\n',
    "app/Sources/Shop/Models.swift": ("enum Side: String { case left, right }\nstruct Point { let x: Int }\n"
                                      "class Empty {}\n"),
    "app/Sources/Shop/More.swift": "enum Mode { case on }\n",
    ".gitattributes": "shop/schema.py linguist-generated\n",
}
#: The homes the shop names for each kind, in its `pyproject.toml`.
HOMES = ["[tool.regression-linter.homes]", 'enums = ["shop/sets.py", "web/lib/types.ts"]',
         'models = ["shop/orders.py"]']


def repository(root: pathlib.Path, *settings: str) -> pathlib.Path:
    for path, body in FILES.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    if settings:
        (root / "pyproject.toml").write_text("\n".join([*settings, ""]), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def totals(data: RegressionData) -> dict[str, int | float]:
    return {each.name: each.total for each in data.metrics}


#: What the shop holds, with no homes named.
EXPECTED = {
    # Python: `Coded`, `Status` and `Size` derive an enum class; `Channel` derives `Coded`, declared here. `Order` and
    # `Line` annotate fields; `Clerk` has none.
    "duplication.python.enums": 4, "duplication.python.enum_files": 3, "duplication.python.enum_folders": 1,
    "duplication.python.models": 2, "duplication.python.model_files": 1, "duplication.python.model_folders": 1,
    # TypeScript: `Color` and the union `Mode` (a type of one literal is no union); `Cart`, `Totals` and `Basket`.
    "duplication.typescript.enums": 2, "duplication.typescript.enum_files": 1,
    "duplication.typescript.enum_folders": 1, "duplication.typescript.models": 3,
    "duplication.typescript.model_files": 2, "duplication.typescript.model_folders": 1,
    # Swift: `Side` and `Mode` in two files; `Point` stores a property, `Empty` none.
    "duplication.swift.enums": 2, "duplication.swift.enum_files": 2, "duplication.swift.enum_folders": 1,
    "duplication.swift.models": 1, "duplication.swift.model_files": 1, "duplication.swift.model_folders": 1,
    "duplication.enums": 8, "duplication.enum_files": 6, "duplication.enum_folders": 3,
    "duplication.models": 6, "duplication.model_files": 4, "duplication.model_folders": 3,
}


def test_each_languages_enums_and_models_are_counted_by_file_and_folder(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path), "duplication")
    assert totals(data) == EXPECTED
    by_name = {each.name: each for each in data.metrics}
    assert by_name["duplication.enums"].files == {"app/Sources/Shop/Models.swift": 1, "app/Sources/Shop/More.swift": 1,
                                                  "shop/base.py": 1, "shop/orders.py": 1, "shop/sets.py": 2,
                                                  "web/lib/types.ts": 2}
    assert by_name["duplication.models"].files == {"app/Sources/Shop/Models.swift": 1, "shop/orders.py": 2,
                                                   "web/lib/cart.ts": 1, "web/lib/types.ts": 2}
    assert by_name["duplication.enum_files"].metric == SPRAWL
    assert by_name["duplication.enums"].metric == NOT_JUDGED and SPRAWL.better == "lower"


def test_a_test_and_a_generated_file_are_not_counted(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path), "duplication")
    held = {path for each in data.metrics for path in each.files}
    assert not held & {"shop/tests/test_orders.py", "shop/schema.py", "web/lib/cart.test.ts"}


def test_homes_change_only_the_numbers_outside_them(tmp_path: pathlib.Path) -> None:
    without = totals(build(repository(tmp_path / "plain"), "duplication"))
    homed = build(repository(tmp_path / "homed", *HOMES), "duplication")
    outside = {name: total for name, total in totals(homed).items() if name.endswith("_outside_home")}
    assert {name: total for name, total in totals(homed).items() if name not in outside} == without
    assert outside == {
        # `Coded` and `Channel` in Python, both Swift enums: outside `shop/sets.py` and `web/lib/types.ts`.
        "duplication.enums_outside_home": 4, "duplication.python.enums_outside_home": 2,
        "duplication.typescript.enums_outside_home": 0, "duplication.swift.enums_outside_home": 2,
        # Every model but the two of `shop/orders.py`.
        "duplication.models_outside_home": 4, "duplication.python.models_outside_home": 0,
        "duplication.typescript.models_outside_home": 3, "duplication.swift.models_outside_home": 1,
    }
    by_name = {each.name: each for each in homed.metrics}
    assert by_name["duplication.enums_outside_home"].files == {"app/Sources/Shop/Models.swift": 1,
                                                               "app/Sources/Shop/More.swift": 1, "shop/base.py": 1,
                                                               "shop/orders.py": 1}


def test_the_files_and_what_is_outside_a_home_are_judged_and_the_rest_is_context() -> None:
    judged = {number for number in Number if number.metric.better == "lower"}
    assert judged == {Number.ENUM_FILES, Number.MODEL_FILES, Number.ENUMS_OUTSIDE_HOME, Number.MODELS_OUTSIDE_HOME}
    assert {number.metric for number in Number} == {SPRAWL, NOT_JUDGED}
    assert SPRAWL.antipattern is Antipattern.SOLUTION_SPRAWL
    assert NAMED_BY[Antipattern.SOLUTION_SPRAWL] == REFACTORING_TO_PATTERNS


def test_a_home_is_a_file_a_glob_or_a_folder(tmp_path: pathlib.Path) -> None:
    homed = build(repository(tmp_path, "[tool.regression-linter.homes]", 'enums = ["sets.py", "app/Sources/"]',
                             'models = ["web/lib/*.ts"]'), "duplication")
    outside = {name: total for name, total in totals(homed).items() if name.endswith("_outside_home")}
    # `sets.py` at any depth and every file under `app/Sources/` are homes of the enums: `Coded`, `Channel`, `Color`
    # and `Mode` are outside. The TypeScript files are homes of the models: `Order`, `Line` and `Point` are outside.
    assert outside["duplication.enums_outside_home"] == 4 and outside["duplication.swift.enums_outside_home"] == 0
    assert outside["duplication.models_outside_home"] == 3
    assert outside["duplication.typescript.models_outside_home"] == 0
