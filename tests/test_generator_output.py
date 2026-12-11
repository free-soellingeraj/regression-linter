"""What a generator writes is not counted as written code, in Python, TypeScript and Swift; an application's other
settings files are settings files; and a group of settings in one binds its values. On made-up repositories, read
with `exclude = []` so that migrations and generated files are read at all."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build

PYTHON = '''import os


LIMIT = 10


def label(number: int) -> str:
    """Say an order's label."""
    row = {"name": number}
    return f"order {row['name']} {os.sep}"
'''
TYPESCRIPT = '''export function label(row: Record<string, number>): string {
  const number = row["name"];
  return `order ${number}`;
}
'''
SWIFT = '''func label(_ row: [String: Int]) -> Int {
    return row["name"] ?? 0
}
'''
BLOCK = '''export function total(rows: number[], unit: string): string {
  let sum = 0;
  for (const row of rows) {
    sum += row;
  }
  if (sum > 100) {
    throw new Error("too many");
  }
  return sum.toFixed(2) + unit;
}
'''
#: The measures that count only what a person writes, with a share in the written Python file.
WRITTEN_ONLY = ("structure.constants_outside_settings", "structure.string_formats",
                "structure.text_keyed_dictionaries", "structure.text_key_reads", "structure.undocumented_arguments")


def repository(root: pathlib.Path, files: dict[str, str], *settings: str) -> pathlib.Path:
    """A made-up repository holding `files`, each tracked; `settings` are lines of its table, after `exclude = []`."""
    files = {**files, "pyproject.toml": "\n".join(["[tool.regression-linter]", "exclude = []", *settings, ""])}
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def structure(root: pathlib.Path) -> dict[str, dict[str, int | float]]:
    """Each structure metric's share in each file."""
    return {each.name: each.files for each in build(root, "structure").metrics}


def test_a_migrations_revision_is_not_counted_as_written_code(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, {"shop/orders.py": PYTHON, "shop/migrations/versions/first.py": PYTHON,
                                 "shop/alembic/versions/second.py": PYTHON, "shop/versions/notes.py": PYTHON})
    found = structure(root)
    for name in (*WRITTEN_ONLY, "structure.free_function_lines"):
        assert set(found[name]) == {"shop/orders.py", "shop/versions/notes.py"}, name


def test_a_generated_python_file_is_not_counted_as_written_code_but_may_hold_free_functions(
        tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, {"shop/orders.py": PYTHON, "shop/schema.py": PYTHON,
                                 ".gitattributes": "shop/schema.py linguist-generated\n"})
    found = structure(root)
    for name in WRITTEN_ONLY:
        assert set(found[name]) == {"shop/orders.py"}, name
    assert set(found["structure.free_function_lines"]) == {"shop/orders.py", "shop/schema.py"}


def test_a_generated_typescript_or_swift_file_is_not_counted_as_written_code(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, {"web/cart.ts": TYPESCRIPT, "web/api.generated.ts": TYPESCRIPT,
                                 "app/Cart.swift": SWIFT, "app/Api.swift": SWIFT,
                                 ".gitattributes": "web/api.generated.ts linguist-generated\napp/Api.swift "
                                                   "linguist-generated\n"})
    found = structure(root)
    assert set(found["structure.string_formats"]) == {"web/cart.ts"}
    assert set(found["structure.text_key_reads"]) == {"web/cart.ts", "app/Cart.swift"}


def test_a_block_copied_into_a_generated_file_is_no_duplicate(tmp_path: pathlib.Path) -> None:
    written = repository(tmp_path / "written", {"web/one.ts": BLOCK, "web/two.ts": BLOCK})
    assert set(structure(written)["structure.duplicated_lines"]) == {"web/one.ts", "web/two.ts"}
    generated = repository(tmp_path / "generated", {"web/one.ts": BLOCK, "web/two.ts": BLOCK,
                                                    ".gitattributes": "web/two.ts linguist-generated\n"})
    assert structure(generated)["structure.duplicated_lines"] == {}


APPLICATION = ('structure = {applications = [{name = "shop", root = "shop", imports = ".", '
               'settings = "shop/settings.py", other_settings = ["shop/services.py"], domains = "shop/domains.py"}]}')
SERVICES = '''from pydantic import BaseModel

TIMEOUT = 30


class Endpoint(BaseModel):
    url: str = "https://example.org"
'''


def test_an_applications_other_settings_file_is_a_settings_file(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, {"shop/settings.py": "PAGES = 50\n", "shop/services.py": SERVICES,
                                 "shop/domains.py": "", "shop/client.py": SERVICES}, APPLICATION)
    found = structure(root)
    assert set(found["structure.constants_outside_settings"]) == {"shop/client.py"}
    assert set(found["structure.loose_models"]) == {"shop/client.py"}


GROUPED = '''from typing import NamedTuple


class Pages(NamedTuple):
    most: int = 50_000
'''


def test_a_group_of_settings_binds_its_values_where_another_file_repeats_one(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, {"shop/settings.py": GROUPED, "shop/services.py": "", "shop/domains.py": "",
                                 "shop/client.py": "MOST = 50_000\n"}, APPLICATION)
    assert set(structure(root)["structure.repeated_constants"]) == {"shop/client.py", "shop/settings.py"}
