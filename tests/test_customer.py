"""The package in a repository that is not its own: what a customer installs, run where a customer runs it.

`SHOP` is a made-up repository in the three languages read, with a `pyproject.toml` that names its components, and
with packages of its own called `quality` and `tools`, the names this distribution's source once used. The package is
run over it the way an install runs: from a copy that holds only what a wheel holds (the Python files of
`regression_linter/`), with the shop's root as the current folder and the first folder Python imports from, as
`python -m regression_linter` has it there. Then what a customer's continuous integration hands it: a shallow clone,
a linked worktree, no `pyproject.toml`, one that is not TOML, a folder git will not read, and no git at all.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

import regression_linter
from regression_linter.__main__ import main
from regression_linter.data import build
from regression_linter.quality.area import Unreadable, text
from regression_linter.readers.languages import Language

#: The package as it is imported here: this repository's source, or an install when these tests are run against one.
#: Nothing else of this repository is read, so the file runs alone, beside a wheel.
PACKAGE = pathlib.Path(regression_linter.__file__).resolve().parent
#: The shop's settings: one component for each language, by the folders that hold it.
SETTINGS = """\
[project]
name = "shop"
version = "1.0"

[tool.regression-linter]
extend-exclude = ["server/shop/generated/"]

[[tool.regression-linter.components]]
name = "server"
language = "python"
folders = ["server/shop"]
import_roots = ["server"]

[[tool.regression-linter.components]]
name = "web"
language = "typescript"
folders = ["web/src"]

[[tool.regression-linter.components]]
name = "app"
language = "swift"
folders = ["app/Sources"]
"""
#: The shop's files. Each language's files join two types in one annotation, give one name the same default twice,
#: and hand a command to the system.
SHOP = {
    "pyproject.toml": SETTINGS,
    "quality/__init__.py": '"""The shop\'s own package of this name."""\nGRADE = 1\n',
    "tools/__init__.py": '"""The shop\'s own package of this name."""\n',
    "server/shop/__init__.py": "",
    "server/shop/orders.py": (
        "import subprocess\nimport sys\n\nfrom shop.prices import price\n\n\n"
        "def export(order: str | int, retries: int = 3) -> float:\n"
        "    subprocess.run(sys.argv[1], shell=True)\n    return price(order, retries=3)\n"),
    "server/shop/prices.py": "def price(order: str | int, retries: int = 3) -> float:\n    return 1.0\n",
    "server/shop/generated/schema.py": "def made(order):\n    return order\n",
    "web/src/orders.ts": (
        'import { exec } from "child_process";\nimport { price } from "./prices";\n\n'
        "export function exportOrder(order: string | number, retries: number = 3): number {\n"
        "  exec(process.argv[2]);\n  return price(order, 3);\n}\n"),
    "web/src/prices.ts": (
        "export function price(order: string | number, retries: number = 3): number {\n  return 1;\n}\n"),
    "app/Sources/Orders.swift": (
        "import Foundation\n\nenum Order {\n    case number(Int)\n    case name(String)\n}\n\n"
        "func export(order: Order, retries: Int = 3) -> Double {\n"
        "    system(CommandLine.arguments[1])\n    return price(order: order, retries: 3)\n}\n"),
    "app/Sources/Prices.swift": "func price(order: Order, retries: Int = 3) -> Double {\n    return 1.0\n}\n",
}
#: Who commits the shop's files: no one's address.
IDENTITY = ("-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false")
#: What runs the package from a folder handed to it, as an install would: `rlint`'s own entry point, found after the
#: current folder, which is where `python -c` and `python -m` look first.
RUN = "import sys; sys.path.insert(1, sys.argv.pop(1)); from regression_linter.__main__ import run; run()"


def shop(root: pathlib.Path, **changed: str | None) -> pathlib.Path:
    """The shop's repository, its files committed; `changed` gives a file another text, or None to leave it out."""
    files = {path: body for path, body in {**SHOP, **changed}.items() if body is not None}
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), *IDENTITY, "commit", "-q", "-m", "the shop"], check=True)
    return root


def installed(site: pathlib.Path) -> pathlib.Path:
    """What a wheel of this distribution puts in an environment: the Python files of its one package, and no other
    file of this repository."""
    for module in sorted(PACKAGE.rglob("*.py")):
        copy = site / module.relative_to(PACKAGE.parent)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(module, copy)
    return site


def totals(printed: str) -> dict[str, int | float]:
    return {metric["name"]: metric["total"] for metric in json.loads(printed)["metrics"]}


def shares(printed: str, name: str) -> dict[str, int | float]:
    (metric,) = [metric for metric in json.loads(printed)["metrics"] if metric["name"] == name]
    return metric["files"]


def test_what_a_wheel_holds_runs_in_a_repository_of_three_languages_that_has_its_own_quality_and_tools(
        tmp_path: pathlib.Path) -> None:
    root, site = shop(tmp_path / "shop"), installed(tmp_path / "site")
    done = subprocess.run([sys.executable, "-c", RUN, str(site)], cwd=root, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0, done.stderr
    assert done.stderr == "rlint: 9 files read under ., part all\n"
    # The copy prints what this repository's own source builds: nothing the package needs was left behind.
    assert done.stdout == text(build(root))
    found = totals(done.stdout)
    # Each language's readers read their files: each component's imports, and each command a value from outside
    # reaches.
    components = {"server": Language.PYTHON, "web": Language.TYPESCRIPT, "app": Language.SWIFT}
    assert {name: found[f"coupling.{name}.files"] for name in components} == {"server": 3, "web": 2, "app": 2}
    assert {name: found[f"coupling.{name}.dependencies"] for name in components} == {"server": 1, "web": 1, "app": 2}
    assert {language: found[f"security.{language.value}.flows"] for language in Language} == dict.fromkeys(Language, 1)
    # And the unions and the defaults, file by file.
    assert shares(done.stdout, "structure.union_types") == {
        "server/shop/orders.py": 1, "server/shop/prices.py": 1, "web/src/orders.ts": 1, "web/src/prices.ts": 1,
        "app/Sources/Orders.swift": 1}
    assert shares(done.stdout, "structure.repeated_defaults") == {
        "server/shop/orders.py": 1, "server/shop/prices.py": 1, "web/src/orders.ts": 1, "web/src/prices.ts": 1,
        "app/Sources/Orders.swift": 1, "app/Sources/Prices.swift": 1}


def test_a_shallow_clone_and_a_linked_worktree_are_read_as_the_repository_is(tmp_path: pathlib.Path) -> None:
    root = shop(tmp_path / "shop")
    whole = text(build(root))
    shallow, linked = tmp_path / "shallow", tmp_path / "linked"
    subprocess.run(["git", "clone", "-q", "--depth", "1", root.as_uri(), str(shallow)], check=True)
    subprocess.run(["git", "-C", str(root), "worktree", "add", "-q", "--detach", str(linked)], check=True)
    assert json.loads(whole)["files"] == 9
    assert text(build(shallow)) == whole
    assert text(build(linked)) == whole


def test_a_repository_with_no_pyproject_is_read_with_the_defaults(tmp_path: pathlib.Path) -> None:
    root = shop(tmp_path / "shop", **{"pyproject.toml": None})
    found = totals(text(build(root)))
    # No component is named, so there is no coupling number; the folder the shop left out is read.
    assert [name for name in found if name.startswith("coupling.")] == []
    assert json.loads(text(build(root)))["files"] == 10
    assert {language: found[f"security.{language.value}.flows"] for language in Language} == dict.fromkeys(Language, 1)


def test_a_pyproject_that_is_not_toml_is_refused_in_one_line(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = shop(tmp_path / "shop", **{"pyproject.toml": "[tool.regression-linter\n"})
    assert main([str(root)]) == 2
    printed = capsys.readouterr()
    (line,) = printed.err.splitlines()
    assert printed.out == "" and line.startswith(f"rlint: {root.resolve() / 'pyproject.toml'}: ")


def test_a_folder_git_will_not_read_is_refused_with_what_git_said(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    asked = subprocess.run(["git", "-C", str(plain), "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                           check=False)
    said = asked.stderr.strip()
    assert said, "git gave its reason"
    with pytest.raises(Unreadable):
        build(plain)
    assert main([str(plain)]) == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err == f"rlint: git reads no repository at {plain}: {said}\n"


def test_without_git_the_refusal_says_git_is_needed(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    root = shop(tmp_path / "shop")
    empty = tmp_path / "bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    assert main([str(root)]) == 2
    printed = capsys.readouterr()
    assert printed.out == ""
    assert printed.err == "rlint: git was not found: the files read are the ones git tracks, so git is needed\n"
