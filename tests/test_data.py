"""The regression data of a tree, its file, the areas and the command: on a made-up shop's repository, built in a
scratch folder, with no settings and with some; the file's text the same across runs and whatever order things were
found in; every area on the one interface, alone as in `rlint`; and the command's exit codes."""
from __future__ import annotations

import inspect
import json
import pathlib
import subprocess
import sys

import pytest

from regression_linter.__main__ import main
from regression_linter.data import build, write
from regression_linter.quality.area import Area, Measured, RegressionData, Tree, text
from regression_linter.quality.table import BadSettings, Exclusion, Settings

#: This repository's root, where `python -m regression_linter.quality.<area>` finds the package.
PROJECT = pathlib.Path(__file__).resolve().parents[1]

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


#: The shop's files the default list leaves out, each of which calls the standard library's logger.
LEFT_OUT = {"shop/tests/test_orders.py": TEST, "shop/schema.py": GENERATED,
            "shop/migrations/first.py": "import logging\n\nlog = logging.getLogger(__name__)\n",
            "web/lib/globals.d.ts": "declare const shop: { name: string };\n"}


def repository(root: pathlib.Path, *settings: str) -> pathlib.Path:
    """A made-up shop's repository: two Python modules and a package marker, a TypeScript file, and four files the
    default list leaves out (a test, a migration, a type declaration file and a generated file); `settings` are
    lines of its `pyproject.toml`'s table."""
    files = {"shop/__init__.py": "", "shop/orders.py": ORDERS, "shop/prices.py": PRICES, "web/lib/cart.ts": CART,
             **LEFT_OUT, ".gitattributes": "shop/schema.py linguist-generated\n"}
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
    # One data model, the dataclass `Order`, and no enum; no home is named, so nothing is outside one.
    **{f"duplication.{group}{number}": 0 for group in ("", "python.", "typescript.", "swift.")
       for number in ("enums", "enum_files", "enum_folders", "models", "model_files", "model_folders")},
    "duplication.models": 1, "duplication.model_files": 1, "duplication.model_folders": 1,
    "duplication.python.models": 1, "duplication.python.model_files": 1, "duplication.python.model_folders": 1,
    "loggers.stdlib_getlogger": 1,
    # No privacy settings: the part reads no file, and every fact is none.
    "privacy.carried": 0,
    "privacy.declared_types": 0,
    "privacy.files": 0,
    "privacy.holders": 0,
    "privacy.personal_types": 0,
    "privacy.sink_calls": 0,
    "privacy.unkept_fields": 0,
    "privacy.unreadable": 0,
    "privacy.unresolved": 0,
    # Five functions, four in Python and `count` in TypeScript, of seven statements: `Prices.of` is three, its `if`
    # an early exit that raises. Every value is read by the statement after the one that sets it, no value is set
    # above the exit, and the exit is written once.
    **{f"reading_order.{group}{number}": 0 for group in ("", "python.", "typescript.", "swift.")
       for number in ("first_use_distance", "work_before_exit", "repeated_exits", "functions", "statements", "exits")},
    "reading_order.functions": 5, "reading_order.statements": 7, "reading_order.exits": 1,
    "reading_order.python.functions": 4, "reading_order.python.statements": 6, "reading_order.python.exits": 1,
    "reading_order.typescript.functions": 1, "reading_order.typescript.statements": 1,
    "regexes.sites": 1,
    # The shop runs no program, evaluates and writes nothing, and takes nothing from outside: no site, no flow.
    **{f"security.{act}_{number}": 0 for act in ("run", "evaluate", "write", "query", "draw", "unverified")
       for number in ("sites", "places", "flows") if (act, number) != ("unverified", "flows")},
    **{f"security.flows_from_{origin}": 0 for origin in ("network", "file", "environment", "command_line",
                                                          "standard_input", "request")},
    **{f"security.{language}.{number}": 0 for language in ("python", "typescript", "swift")
       for number in ("sites", "places", "flows")},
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
    # No name is bound to a literal alone: `NUMBER` is bound to a call, `Row` to a type.
    "structure.literal_constants": 0,
    "structure.literal_constants.collection": 0,
    "structure.literal_constants.number": 0,
    "structure.literal_constants.text": 0,
    "structure.long_functions": 0,
    "structure.loose_models": 0,
    # No pydantic model is in the shop: `Order` is a dataclass, `Prices` a class of its own.
    "structure.model_methods": 0,
    "structure.model_methods.classmethod": 0,
    "structure.model_methods.method": 0,
    "structure.model_methods.property": 0,
    "structure.model_methods.staticmethod": 0,
    "structure.repeated_constants": 0,
    # No name is given the same default twice: no function of the shop has a default.
    "structure.repeated_defaults": 0,
    # The f-string in `label`.
    "structure.string_formats": 1,
    # `prices[item]` is read by a name, `row["items"]` by a text.
    "structure.text_key_reads": 1,
    "structure.text_keyed_dictionaries": 0,
    # `total`, `label` and `first` say nothing of their arguments; `Prices.of` neither.
    "structure.undocumented_arguments": 4,
    # No annotation and no declaration of the shop writes a union of types out.
    "structure.union_types": 0,
    "structure.union_types.declared": 0,
    "structure.union_types.parameter": 0,
    "structure.union_types.result": 0,
    "structure.union_types.variable": 0,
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


def test_a_file_the_default_list_leaves_out_is_not_read(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path)
    tree = Tree(root)
    assert tree.paths == ("shop/__init__.py", "shop/orders.py", "shop/prices.py", "web/lib/cart.ts")
    held = {path for each in build(root).metrics for path in each.files}
    assert held <= {"shop/orders.py", "shop/prices.py", "web/lib/cart.ts"}
    for path, left_out in (("shop/tests/test_orders.py", True), ("web/lib/cart.test.ts", True),
                           ("db/migrations/0001.py", True), ("web/lib/globals.d.ts", True),
                           ("app/Tests/CartTests.swift", True), ("shop/orders.py", False),
                           ("shop/testsuite.py", False)):
        assert Exclusion.default().leaves_out(path) is left_out, path


def test_an_area_cannot_see_a_file_left_out(tmp_path: pathlib.Path) -> None:
    """The migration calls the standard library's logger, as `shop/orders.py` does: left out, it is not counted;
    with `exclude = []`, which replaces the default list, it is, and so are the test and the generated file."""
    assert totals(build(repository(tmp_path / "default"), "loggers")) == {"loggers.stdlib_getlogger": 1}
    replaced = build(repository(tmp_path / "replaced", "exclude = []"), "loggers")
    assert totals(replaced) == {"loggers.stdlib_getlogger": 2}
    assert replaced.files == 8, "the four left out by default, and the four read"


def test_extend_exclude_adds_to_the_default_list(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, 'extend-exclude = ["shop/prices.py"]')
    assert Tree(root).paths == ("shop/__init__.py", "shop/orders.py", "web/lib/cart.ts")
    assert Settings.of(root).extend_exclude == ("shop/prices.py",) and Settings.of(root).exclude is None


def test_a_folder_scopes_the_data_to_the_files_under_it(tmp_path: pathlib.Path) -> None:
    repository(tmp_path)
    data = build(tmp_path / "web")
    assert (data.scope, data.files) == ("web", 1)
    assert totals(data)["structure.text_key_reads"] == 1 and totals(data)["annotations.functions"] == 0


def test_settings_in_pyproject_leave_files_out_and_add_the_coupling_numbers(tmp_path: pathlib.Path) -> None:
    """With an errors file said for the shop (and none there yet), every raise in it is of an error not in it."""
    repository(tmp_path, 'extend-exclude = ["web/"]',
               'components = [{name = "shop", language = "python", folders = ["shop"], import_roots = ["."]}]',
               'structure = {applications = [{name = "shop", root = "shop", imports = ".", '
               'errors = "shop/errors.py"}]}')
    data = build(tmp_path)
    assert data.files == 3
    assert totals(data)["structure.text_key_reads"] == 0
    assert totals(data)["structure.foreign_raises"] == 1
    coupling = {name: total for name, total in totals(data).items() if name.startswith("coupling.")}
    assert coupling["coupling.shop.files"] == 3 and coupling["coupling.shop.dependencies"] == 0
    assert Settings.of(tmp_path).extend_exclude == ("web/",)


def test_a_component_in_a_language_the_coupling_numbers_do_not_read_is_refused(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repository(tmp_path, 'components = [{name = "shop", language = "python", folders = ["shop"]}]')
    monkeypatch.setattr("regression_linter.quality.coupling_metrics.COMPONENTS", {})
    with pytest.raises(BadSettings, match="component shop"):
        build(tmp_path, "coupling")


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
        Measured(name=each.name, total=each.total, files=dict(reversed(each.files.items())), metric=each.metric,
                 sites=dict(reversed(each.sites.items())))
        for each in data.metrics]))})
    assert text(shuffled) == once
    assert str(tmp_path) not in once and json.loads(once)["scope"] == "."


def test_write_writes_the_text_to_exactly_the_file_named_and_building_writes_nothing(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path / "repo")
    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if ".git" not in p.parts)
    data = build(root)
    after = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if ".git" not in p.parts)
    assert before == after, "building the data wrote a file"
    write(data, tmp_path / "head.data")
    made = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if ".git" not in p.parts)
    assert made == sorted([*before, "head.data"]), "write made something besides the file named"
    assert (tmp_path / "head.data").read_text(encoding="utf-8") == text(data) == text(build(root))


def test_one_part_computes_its_own_metrics_and_no_other(tmp_path: pathlib.Path,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    root = repository(tmp_path)
    for name, area in Area.registry().items():
        if name != "regexes":
            monkeypatch.setattr(type(area), "measure", refused)
    data = build(root, "regexes")
    assert data.part == "regexes" and [each.name for each in data.metrics] == ["regexes.sites"]
    assert totals(data) == {"regexes.sites": 1}


def refused(area: Area, tree: Tree) -> list[Measured]:
    """A part that must not be computed."""
    raise AssertionError("a part that was not asked for was computed")


def test_every_area_extends_the_one_interface_and_keeps_its_command_line() -> None:
    """Derived from the registry, itself derived from the classes in `regression_linter/quality/`: each area extends
    `Area`, has a name of its own, measures, runs by the one shared `main`, and is handed its part of a tree by the
    one shared `read`."""
    areas = Area.registry()
    assert set(areas) == {"annotations", "coupling", "dictionaries", "duplication", "loggers", "privacy",
                          "reading_order", "regexes", "security", "structure", "type_variables"}
    for name, area in areas.items():
        kind = type(area)
        assert isinstance(area, Area) and kind.name == name and not inspect.isabstract(kind), name
        assert "measure" in vars(kind) and "main" not in vars(kind) and "read" not in vars(kind), name


def test_each_area_runs_alone_as_rlint_runs_it(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """`python -m <the area's module> ROOT` prints what `rlint ROOT <its part>` prints."""
    root = repository(tmp_path / "repo", 'components = [{name = "shop", language = "python", folders = ["shop"]}]')
    for name, area in Area.registry().items():
        assert main([str(root), name]) == 0
        by_rlint = capsys.readouterr().out
        alone = subprocess.run([sys.executable, "-m", type(area).__module__, str(root)], capture_output=True,
                               text=True, check=True, cwd=PROJECT)
        assert alone.stdout == by_rlint and json.loads(alone.stdout)["metrics"], name
        assert alone.stderr == f"{name}: 4 files read under ., part {name}\n"


def test_the_command_prints_exactly_the_json(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path / "repo")
    assert main([str(root)]) == 0
    printed = capsys.readouterr()
    assert printed.out == text(build(root)) and json.loads(printed.out)["part"] == "all"
    assert printed.err == "rlint: 4 files read under ., part all\n"


def test_the_command_defaults_to_the_repositorys_root_and_all(tmp_path: pathlib.Path,
                                                              monkeypatch: pytest.MonkeyPatch,
                                                              capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path / "repo")
    monkeypatch.chdir(root / "web" / "lib")
    assert main([]) == 0
    assert capsys.readouterr().out == text(build(root))


def test_the_command_takes_a_folder_and_a_part_in_any_case(tmp_path: pathlib.Path,
                                                           capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path / "repo")
    assert main([str(root / "web"), "STRUCTURE"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert (printed["scope"], printed["part"], printed["files"]) == ("web", "structure", 1)
    assert {each["name"].split(".")[0] for each in printed["metrics"]} == {"structure"}


def test_the_command_refuses_an_unknown_part_a_flag_and_no_repository(tmp_path: pathlib.Path,
                                                                     capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path / "repo")
    assert main([str(root), "speed"]) == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == ("rlint: no part 'speed'; the parts are all, annotations, coupling, "
                                                 "dictionaries, duplication, loggers, privacy, reading_order, "
                                                 "regexes, security, structure, type_variables\n")
    with pytest.raises(SystemExit) as refused_flag:
        main([str(root), "--json"])
    assert refused_flag.value.code == 2
    assert main([str(tmp_path / "missing")]) == 2
    (tmp_path / "plain").mkdir()
    assert main([str(tmp_path / "plain")]) == 2


def test_a_setting_the_table_does_not_declare_is_refused_naming_the_ones_it_does(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path / "repo", 'exclud = ["web/"]')
    with pytest.raises(BadSettings, match="no setting exclud; the settings are components, coupling, exclude, "
                                          "extend-exclude, homes, parts, privacy, read, scripts, structure"):
        Settings.of(root)
    assert main([str(root)]) == 2 and "no setting exclud" in capsys.readouterr().err
