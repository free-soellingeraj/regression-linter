"""The coupling numbers as data, read from the settings, on made-up repositories: a tree's record, edit sites and
silent catch-alls; a change's reach, added dependencies, boundaries and moved numbers, nothing judged; and the
declaration files, whose imports are no path while they only declare, in Python, TypeScript and Swift."""
from __future__ import annotations

import json
import pathlib
import subprocess

import pytest

from regression_linter.quality.coupling_data import Cli

COMPONENTS = ('components = [{name = "shop", language = "python", folders = ["shop"], import_roots = ["."], '
              'declarations = ["settings.py", "domains/"]}, '
              '{name = "admin", language = "python", folders = ["admin"], import_roots = ["."]}, '
              '{name = "web", language = "typescript", folders = ["web"], declarations = ["types.ts"]}, '
              '{name = "app", language = "swift", folders = ["app"], declarations = ["Settings.swift"]}]')
COUPLING = '''[tool.regression-linter.coupling]
boundaries = [{name = "admin_to_shop", importer = "admin", imported = "shop"}]
applications = [{folder = "shop", import_root = ".", sets = "shop/enums.py"}]
'''
FILES = {
    "shop/__init__.py": "",
    "shop/settings.py": "MOST = 5\n",
    "shop/domains/__init__.py": "",
    "shop/domains/order.py": "from shop.settings import MOST\n\nLIMIT = MOST\n",
    "shop/enums.py": 'from enum import StrEnum\n\n\nclass Color(StrEnum):\n    RED = "red"\n    BLUE = "blue"\n',
    "shop/orders.py": "from shop.settings import MOST\n\n\ndef most() -> int:\n    return MOST\n",
    "shop/cart.py": "def total() -> int:\n    return 0\n",
    "shop/paint.py": ("from shop.enums import Color\n\n\ndef paint(color: Color) -> str:\n    match color:\n"
                      '        case Color.RED:\n            return "r"\n        case _:\n            return "x"\n'),
    "admin/__init__.py": "",
    "admin/panel.py": "def show() -> int:\n    return 1\n",
    "web/types.ts": "export type Order = { id: string };\n",
    "web/order.ts": 'import type { Order } from "./types";\n\nexport const first = (o: Order): string => o.id;\n',
    "web/cart.ts": "export const empty = (): number => 0;\n",
    "app/Settings.swift": "struct Limits {\n    static let most = 5\n}\n",
    "app/Order.swift": "struct Order {\n    let most = Limits.most\n}\n",
    "app/Cart.swift": "struct Cart {\n    let size = 0\n}\n",
    "pyproject.toml": "\n".join(["[tool.regression-linter]", COMPONENTS, "", COUPLING]),
}


def repository(root: pathlib.Path, files: dict[str, str] = FILES) -> pathlib.Path:
    """A made-up repository holding `files`, committed once by a made-up author."""
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Example", "-c", "user.email=example@example.org",
                    "commit", "-q", "-m", "first"], check=True)
    return root


def printed(argv: list[str], capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    """What the command prints, read back."""
    assert Cli.main(argv) == 0
    return json.loads(capsys.readouterr().out)


def change(root: pathlib.Path, edits: dict[str, str], capsys: pytest.CaptureFixture[str]) -> dict[str, object]:
    """The change some edits to the working tree make, against the commit."""
    for path, body in edits.items():
        (root / path).write_text(body, encoding="utf-8")
    return printed([str(root), "--base", "HEAD"], capsys)


def component(data: dict[str, object], name: str) -> dict[str, object]:
    return next(each for each in data["components"] if each["name"] == name)


def test_the_tree_is_its_record_its_edit_sites_and_its_silent_catch_alls(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = printed([str(repository(tmp_path))], capsys)
    record = data["record"]
    assert set(record["components"]) == {"shop", "admin", "web", "app"}
    assert record["components"]["shop"]["files"] == 8 and record["boundaries"]["admin_to_shop"]["imports"] == 0
    assert {"module": "shop/enums.py", "name": "Color", "files": ["shop/paint.py"]} in data["edit_sites"]
    assert [site[:2] for site in data["catch_alls"]] == [["shop/paint.py", "Color"]]


def test_an_import_of_a_python_declaration_file_that_only_declares_is_no_path(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path)
    shop = component(change(root, {"shop/cart.py": "from shop.settings import MOST\nfrom shop.domains.order import "
                                                    "LIMIT\n\n\ndef total() -> int:\n    return MOST + LIMIT\n"},
                            capsys), "shop")
    assert shop["reach_after"] == shop["reach_before"] and shop["added"] == []
    shop = component(change(root, {"shop/cart.py": "from shop.orders import most\n\n\ndef total() -> int:\n"
                                                    "    return most()\n"}, capsys), "shop")
    assert shop["reach_after"] > shop["reach_before"]
    assert shop["added"] == [{"importer": "shop/cart.py", "imported": "shop/orders.py", "inside_cycle": False}]


def test_a_declaration_file_that_reaches_working_code_is_counted_and_named(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path)
    shop = component(change(root, {"shop/settings.py": "from shop.cart import total\n\nMOST = total()\n"}, capsys),
                     "shop")
    assert shop["working"] == [{"path": "shop/domains/order.py", "reaches": "shop/cart.py"},
                               {"path": "shop/settings.py", "reaches": "shop/cart.py"}]
    assert shop["reach_after"] > shop["reach_before"]


def test_an_import_of_a_typescript_declaration_file_is_no_path(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path)
    web = component(change(root, {"web/cart.ts": 'import type { Order } from "./types";\n\n'
                                                 "export const empty = (o: Order): number => o.id.length;\n"},
                           capsys), "web")
    assert web["reach_after"] == web["reach_before"] and web["added"] == []
    web = component(change(root, {"web/cart.ts": 'import { first } from "./order";\n\n'
                                                 "export const empty = (): number => first({ id: \"\" }).length;\n"},
                           capsys), "web")
    assert web["added"] == [{"importer": "web/cart.ts", "imported": "web/order.ts", "inside_cycle": False}]


def test_a_use_of_a_swift_declaration_file_is_no_path(tmp_path: pathlib.Path,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path)
    app = component(change(root, {"app/Cart.swift": "struct Cart {\n    let size = Limits.most\n}\n"}, capsys), "app")
    assert app["reach_after"] == app["reach_before"] and app["added"] == []
    app = component(change(root, {"app/Cart.swift": "struct Cart {\n    let order = Order()\n}\n"}, capsys), "app")
    assert app["added"] == [{"importer": "app/Cart.swift", "imported": "app/Order.swift", "inside_cycle": False}]


def test_a_change_names_what_it_added_across_a_boundary_and_every_number_it_moved(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path)
    data = change(root, {"admin/panel.py": "from shop.orders import most\n\n\ndef show() -> int:\n"
                                           "    return most()\n"}, capsys)
    assert data["boundaries"] == [{"name": "admin_to_shop", "added": [
        {"importer": "admin/panel.py", "imported": "shop/orders.py", "inside_cycle": False}]}]
    moved = {(each["where"], each["number"]): (each["before"], each["after"], each["better"]) for each in data["moved"]}
    assert moved[("admin_to_shop", "imports across it")] == (0, 1, "lower")
    assert "verdict" not in json.dumps(data) and "fail" not in json.dumps(data)


def test_a_silent_catch_all_the_change_added_is_named(tmp_path: pathlib.Path,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    root = repository(tmp_path)
    data = change(root, {"shop/cart.py": ("from shop.enums import Color\n\n\ndef total(color: Color) -> int:\n"
                                          "    match color:\n        case Color.BLUE:\n            return 1\n"
                                          "        case _:\n            return 0\n")}, capsys)
    assert [site[:2] for site in data["catch_alls_added"]] == [["shop/cart.py", "Color"]]


def test_a_file_the_repository_leaves_out_is_never_read(tmp_path: pathlib.Path,
                                                        capsys: pytest.CaptureFixture[str]) -> None:
    files = {**FILES, "pyproject.toml": "\n".join(["[tool.regression-linter]", 'extend-exclude = ["shop/cart.py"]',
                                                   COMPONENTS, "", COUPLING])}
    data = printed([str(repository(tmp_path, files))], capsys)
    assert data["record"]["components"]["shop"]["files"] == 7


def test_settings_that_name_no_component_or_an_unknown_one_are_refused(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    none = repository(tmp_path / "none", {"shop/cart.py": "", "pyproject.toml": "[tool.regression-linter]\n"})
    assert Cli.main([str(none)]) == 2
    assert "name no component" in capsys.readouterr().err
    files = {**FILES, "pyproject.toml": FILES["pyproject.toml"].replace('importer = "admin"', 'importer = "desk"')}
    unknown = repository(tmp_path / "unknown", files)
    assert Cli.main([str(unknown)]) == 2
    assert "a boundary names no component: desk" in capsys.readouterr().err
