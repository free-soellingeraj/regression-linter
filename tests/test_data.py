"""The regression data of a tree, its file, and the command: on a made-up shop's repository, built in a scratch
folder, with no settings and with some; the file's text the same across runs and whatever order things were found
in; and the command's exit codes."""
from __future__ import annotations

import json
import pathlib
import subprocess

import pytest

from regression_linter.__main__ import main
from regression_linter.data import Files, Measured, RegressionData, Settings, Tests, build, text, write

ORDERS = '''"""Orders."""
import logging
import re
from dataclasses import dataclass
from typing import TypeVar

Row = TypeVar("Row")
log = logging.getLogger(__name__)
NUMBER = re.compile(r"[0-9]+")


@dataclass
class Order:
    number: str


def total(order, prices: dict) -> int:
    return sum(prices[item] for item in order)


def label(order: Order) -> str:
    return f"order {order.number}"


def first(rows: list[Row]) -> int:
    return len(rows)
'''

PRICES = '''"""Prices."""


class Prices:
    """Each item's price."""

    def of(self, item: str) -> int:
        if not item:
            raise ValueError(item)
        return len(item)
'''

CART = '''export function count(row: Record<string, string>): number {
  return row["items"].length;
}
'''

TEST = '''def test_total() -> None:
    assert True
'''

GENERATED = '''def made(a, b):
    return a
'''


def repository(root: pathlib.Path, *settings: str) -> pathlib.Path:
    """A made-up shop's repository: two Python modules and a package marker, a TypeScript file, a test and a
    generated file, the last two left out of the data; `settings` are lines of its `pyproject.toml`'s table."""
    files = {"shop/__init__.py": "", "shop/orders.py": ORDERS, "shop/prices.py": PRICES, "web/lib/cart.ts": CART,
             "shop/tests/test_orders.py": TEST, "shop/schema.py": GENERATED,
             ".gitattributes": "shop/schema.py linguist-generated\n"}
    if settings:
        files["pyproject.toml"] = "\n".join(["[tool.regression-linter]", *settings, ""])
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def totals(data: RegressionData) -> dict[str, int | float]:
    return {each.name: each.total for each in data.metrics}


#: What the made-up shop holds, metric by metric, with nothing said of it.
EXPECTED = {
    # `total`, `label`, `first`, `Prices.of`: four functions; `total` takes `order` with no type.
    "annotations.functions": 4,
    "annotations.unannotated": 1,
    "dictionaries.by_key": 0,
    "dictionaries.by_text": 0,
    # `prices: dict` says no key and no value.
    "dictionaries.no_shape": 1,
    "loggers.stdlib_getlogger": 1,
    "regexes.sites": 1,
    # The generator handed to `sum` in `total`.
    "structure.calculations_in_calls": 1,
    "structure.constants_outside_settings": 0,
    "structure.dataclasses": 1,
    "structure.duplicated_lines": 0,
    # No errors file is said, so no raise is foreign; no domains file, so no model is loose.
    "structure.foreign_raises": 0,
    # The three free functions' lines, `def` to last line.
    "structure.free_function_lines": 6,
    "structure.import_form": 0,
    "structure.late_imports": 0,
    "structure.long_functions": 0,
    "structure.loose_models": 0,
    "structure.repeated_constants": 0,
    # The f-string in `label`.
    "structure.string_formats": 1,
    # `prices[item]` is read by a name, `row["items"]` by a text.
    "structure.text_key_reads": 1,
    "structure.text_keyed_dictionaries": 0,
    # `total`, `label` and `first` say nothing of their arguments; `Prices.of` neither.
    "structure.undocumented_arguments": 4,
    # `Row` is used once in a signature: it ties nothing.
    "type_variables.tie_nothing": 1,
}


def test_the_data_of_a_tree_with_no_settings_holds_every_metric(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path))
    assert (data.scope, data.files, data.unparsed) == (".", 4, ())
    assert totals(data) == EXPECTED
    by_name = {each.name: each for each in data.metrics}
    assert by_name["annotations.unannotated"].files == {"shop/orders.py": 1}
    assert by_name["structure.text_key_reads"].files == {"web/lib/cart.ts": 1}
    assert by_name["structure.long_functions"].metric is not None
    assert not [each for each in data.metrics if each.name.startswith("coupling.")]


def test_tests_and_generated_files_are_left_out(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path))
    held = {path for each in data.metrics for path in each.files}
    assert held <= {"shop/orders.py", "shop/prices.py", "web/lib/cart.ts"}
    assert Tests.holds("shop/tests/test_orders.py") and Tests.holds("web/lib/cart.test.ts")
    assert not Tests.holds("shop/orders.py")


def test_a_folder_scopes_the_data_to_the_files_under_it(tmp_path: pathlib.Path) -> None:
    repository(tmp_path)
    data = build(tmp_path / "web")
    assert (data.scope, data.files) == ("web", 1)
    assert totals(data)["structure.text_key_reads"] == 1 and totals(data)["annotations.functions"] == 0


def test_settings_in_pyproject_leave_files_out_and_add_the_coupling_numbers(tmp_path: pathlib.Path) -> None:
    """With an errors file said for the shop (and none there yet), every raise in it is of an error not in it."""
    repository(tmp_path, 'exclude = ["web/"]',
               'components = [{name = "shop", language = "python", folders = ["shop"], import_roots = ["."]}]',
               'structure = {applications = [{name = "shop", root = "shop", imports = ".", '
               'errors = "shop/errors.py"}]}')
    data = build(tmp_path)
    assert data.files == 3
    assert totals(data)["structure.text_key_reads"] == 0
    assert totals(data)["structure.foreign_raises"] == 1
    coupling = {name: total for name, total in totals(data).items() if name.startswith("coupling.")}
    assert coupling["coupling.shop.files"] == 3 and coupling["coupling.shop.dependencies"] == 0
    assert Settings.of(tmp_path).exclude == ("web/",)


def test_a_file_that_does_not_parse_is_named_and_read_by_no_metric(tmp_path: pathlib.Path) -> None:
    repository(tmp_path)
    (tmp_path / "shop" / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    data = build(tmp_path)
    assert data.unparsed == ("shop/broken.py",)
    assert totals(data) == EXPECTED


def test_the_text_is_the_same_on_every_run_and_in_any_order(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path))
    once, again = text(data), text(build(tmp_path))
    assert once == again and once.endswith("}\n")
    shuffled = data.model_copy(update={"metrics": tuple(reversed([
        Measured(name=each.name, total=each.total, files=dict(reversed(each.files.items())), metric=each.metric)
        for each in data.metrics]))})
    assert text(shuffled) == once
    assert str(tmp_path) not in once and json.loads(once)["scope"] == "."


#: The files `write` saves for the made-up shop: what was read, and one for each family of metrics.
SAVED = ["annotations.json", "dictionaries.json", "files.json", "loggers.json", "regexes.json", "structure.json",
         "type_variables.json"]


def test_write_saves_one_json_file_for_each_family_and_nothing_else_writes(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path / "repo")
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if ".git" not in p.parts)
    data = build(root)
    after = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if ".git" not in p.parts)
    assert before == after, "building the data wrote a file"
    saved = write(data, tmp_path / "regression")
    assert sorted(p.name for p in saved) == SAVED == sorted(Files.texts(data))
    loggers = json.loads((tmp_path / "regression" / "loggers.json").read_text(encoding="utf-8"))
    assert loggers["loggers.stdlib_getlogger"]["files"] == {"shop/orders.py": 1}
    held = json.loads((tmp_path / "regression" / "files.json").read_text(encoding="utf-8"))
    assert held == {"files": 4, "scope": ".", "unparsed": []}
    for path in saved:
        body = path.read_text(encoding="utf-8")
        assert body.endswith("\n") and str(tmp_path) not in body
        assert body == Files.texts(build(root))[path.name]


def test_the_command(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path / "repo")
    assert main([str(root)]) == 0
    shown = capsys.readouterr().out.split("\n")
    assert shown[0] == "4 files read under ." and any(line.split()[:2] == ["regexes.sites", "1"] for line in shown)
    assert main([str(root), "--json", "--write", str(tmp_path / "out")]) == 0
    assert capsys.readouterr().out == text(build(root))
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == SAVED
    assert main([str(root / "web"), "--write"]) == 0, "a bare --write saves at the repository's root"
    assert sorted(p.name for p in (root / "regression").iterdir()) == SAVED
    assert main([str(tmp_path / "missing")]) == 2
    (tmp_path / "plain").mkdir()
    assert main([str(tmp_path / "plain")]) == 2
