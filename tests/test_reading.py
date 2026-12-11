"""Which files are read comes from the settings: on a made-up repository in Python, TypeScript and Swift, each kind of
the default list (tests, migrations, declarations, generated files) is left out until the settings read it, for every
part or for one part alone; a script with no suffix is read as the language the settings name; and what cannot be
read as said is refused."""
from __future__ import annotations

import pathlib
import subprocess

import pytest

from regression_linter.data import build
from regression_linter.quality.area import Tree
from regression_linter.quality.table import BadSettings, LeftOut, Settings
from regression_linter.quality.type_variables import TypeVariablesArea

#: A name bound to a text alone, in each language: one `structure.literal_constants` each.
PYTHON = 'NAME = "shop"\n'
TYPESCRIPT = 'export const NAME = "shop";\n'
SWIFT = 'let name = "shop"\n'

#: The code each part reads, one file in each language.
CODE = {"shop/orders.py": PYTHON, "web/lib/cart.ts": TYPESCRIPT, "app/Cart.swift": SWIFT}

#: The files of each kind the default list leaves out, in each language.
KINDS = {
    LeftOut.TESTS: {"shop/tests/test_orders.py": PYTHON, "web/lib/cart.test.ts": TYPESCRIPT,
                    "app/Tests/CartTests.swift": SWIFT},
    LeftOut.MIGRATIONS: {"shop/migrations/first.py": PYTHON, "web/migrations/first.ts": TYPESCRIPT,
                         "app/migrations/First.swift": SWIFT},
    LeftOut.DECLARATIONS: {"web/lib/globals.d.ts": TYPESCRIPT},
    LeftOut.GENERATED: {"shop/schema.py": PYTHON, "web/lib/api.ts": TYPESCRIPT, "app/Api.swift": SWIFT},
}
MARKED = "shop/schema.py linguist-generated\nweb/lib/api.ts linguist-generated\napp/Api.swift linguist-generated\n"

#: A script in each language, its first line naming its interpreter and its name no suffix.
SCRIPTS = {"bin/release": "#!/usr/bin/env python3\n" + PYTHON,
           "bin/serve": "#!/usr/bin/env -S npx tsx\n" + TYPESCRIPT,
           "bin/build": "#!/usr/bin/env swift\n" + SWIFT}
SCRIPTS_SAID = ('scripts = [{path = "bin/release", language = "python"}, '
                '{path = "bin/serve", language = "typescript"}, {path = "bin/build", language = "swift"}]')


def repository(root: pathlib.Path, *settings: str) -> pathlib.Path:
    """A made-up repository: its code, every kind the default list leaves out and a script, each in the three
    languages; `settings` are lines of its `pyproject.toml`'s table."""
    files = {**CODE, **{path: text for held in KINDS.values() for path, text in held.items()}, **SCRIPTS,
             ".gitattributes": MARKED}
    if settings:
        files["pyproject.toml"] = "\n".join(["[tool.regression-linter]", *settings, ""])
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def literals(root: pathlib.Path) -> dict[str, int | float]:
    """Each file's names bound to a literal alone, as the structure part counts them."""
    found = {each.name: each for each in build(root, "structure").metrics}
    return found["structure.literal_constants"].files


def test_with_no_settings_every_kind_and_every_script_is_left_out(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path)
    assert Tree(root).paths == tuple(sorted(CODE))
    assert literals(root) == dict.fromkeys(CODE, 1)


@pytest.mark.parametrize("kind", list(LeftOut))
def test_a_kind_read_for_every_part_is_read_in_every_language_and_no_other_kind_is(tmp_path: pathlib.Path,
                                                                                  kind: LeftOut) -> None:
    root = repository(tmp_path, f'read = ["{kind}"]')
    assert Tree(root).paths == tuple(sorted({**CODE, **KINDS[kind]}))
    assert literals(root) == dict.fromkeys(sorted({**CODE, **KINDS[kind]}), 1)


def test_a_part_reads_its_own_kinds_and_every_other_part_reads_as_before(tmp_path: pathlib.Path) -> None:
    """The type variables read tests and migrations; the annotations, which count every function, do not."""
    root = repository(tmp_path, '[tool.regression-linter.parts.type_variables]', 'read = ["tests", "migrations"]')
    for path in ("shop/tests/test_orders.py", "shop/migrations/first.py", "shop/orders.py"):
        (root / path).write_text('from typing import TypeVar\n\nT = TypeVar("T")\n\n\ndef first(rows: list[T]) -> int:\n'
                                 '    return len(rows)\n', encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    data = {each.name: each for each in build(root).metrics}
    assert data["type_variables.tie_nothing"].files == {"shop/migrations/first.py": 1, "shop/orders.py": 1,
                                                        "shop/tests/test_orders.py": 1}
    assert data["annotations.functions"].files == {"shop/orders.py": 1}
    assert data["structure.literal_constants"].files == {"app/Cart.swift": 1, "web/lib/cart.ts": 1}
    assert build(root, "type_variables").files == 9 and build(root, "annotations").files == len(CODE)


def test_a_part_reads_its_kinds_in_every_language(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, '[tool.regression-linter.parts.structure]', 'read = ["tests"]')
    assert literals(root) == dict.fromkeys(sorted({**CODE, **KINDS[LeftOut.TESTS]}), 1)
    assert build(root, "security").files == len(CODE)


def test_a_part_leaves_out_its_own_files_in_every_language_and_the_others_read_them(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, '[tool.regression-linter.parts.structure]', 'extend-exclude = ["shop/", "*.swift"]')
    assert literals(root) == {"web/lib/cart.ts": 1}
    assert Tree(root).part("security").paths == tuple(sorted(CODE))
    assert build(root, "structure").files == 1 and build(root, "security").files == len(CODE)


def test_a_file_every_part_of_a_run_leaves_out_is_not_read(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, '[tool.regression-linter.parts.structure]', 'extend-exclude = ["app/"]')
    assert "app/Cart.swift" not in Tree(root, parts=("structure",)).paths
    assert "app/Cart.swift" in Tree(root).paths


def test_a_script_named_in_the_settings_is_read_as_its_language(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, SCRIPTS_SAID)
    tree = Tree(root)
    assert tree.paths == tuple(sorted({**CODE, **SCRIPTS}))
    assert {path: tree.language(path).value for path in SCRIPTS} == {
        "bin/release": "python", "bin/serve": "typescript", "bin/build": "swift"}
    assert literals(root) == dict.fromkeys(sorted({**CODE, **SCRIPTS}), 1)
    assert "bin/release" in tree.trees and "bin/serve" not in tree.trees


def test_a_script_is_left_out_as_any_file_is(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, SCRIPTS_SAID, 'extend-exclude = ["bin/serve"]')
    assert Tree(root).paths == tuple(sorted({**CODE, "bin/release": "", "bin/build": ""}))


def test_a_script_git_does_not_track_is_refused_naming_it(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, 'scripts = [{path = "bin/missing", language = "python"}]')
    with pytest.raises(BadSettings, match="no script bin/missing: git tracks no such file"):
        build(root)


def test_a_script_whose_suffix_a_language_measures_is_refused(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, 'scripts = [{path = "shop/orders.py", language = "swift"}]')
    with pytest.raises(BadSettings, match="script shop/orders.py is measured as python by its suffix"):
        Settings.of(root)


def test_a_part_no_area_is_is_refused_naming_the_parts(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, '[tool.regression-linter.parts.speed]', 'read = ["tests"]')
    with pytest.raises(BadSettings, match="no part speed; the parts are annotations, "):
        build(root)


def test_a_kind_no_member_names_is_refused(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, 'read = ["vendored"]')
    with pytest.raises(BadSettings, match="read"):
        Settings.of(root)


def test_read_beside_exclude_is_refused_for_every_part_and_for_one(tmp_path: pathlib.Path) -> None:
    every = repository(tmp_path / "every", 'exclude = []', 'read = ["tests"]')
    with pytest.raises(BadSettings, match="exclude replaces that list"):
        Settings.of(every)
    one = repository(tmp_path / "one", 'exclude = []', '[tool.regression-linter.parts.loggers]', 'read = ["tests"]')
    with pytest.raises(BadSettings, match="exclude replaces that list"):
        Settings.of(one)


def test_the_command_reads_the_part_it_is_given(tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An area's own command line reads that part's files: here the type variables read the tests."""
    root = repository(tmp_path, '[tool.regression-linter.parts.type_variables]', 'read = ["tests"]')
    assert TypeVariablesArea().main([str(root)]) == 0
    assert "6 files read" in capsys.readouterr().err, "the code and the tests, in three languages"
