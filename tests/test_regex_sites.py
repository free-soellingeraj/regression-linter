"""Each regex site is named in the data by its key, in Python, TypeScript and Swift, on a made-up repository: the
key holds while the lines above it move, a constant imported from another module of the tree is read as its text,
and a metric that names no instance writes no `sites`."""
from __future__ import annotations

import json
import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.quality.area import Measured, text

PYTHON_PATTERNS = 'WORD = r"[a-z]+"\n'
PYTHON = '''import re

from shop.patterns import WORD
from .patterns import WORD as ALSO


def clean(line: str, given: str) -> list[str]:
    spaces = r"\\s+"
    re.sub(spaces, " ", line)
    re.search(given, line)
    re.findall(WORD, line)
    return re.findall(ALSO, line)


class Reader:
    def read(self, line: str) -> bool:
        return re.match("[0-9]+", line) is not None and re.match("[0-9]+", line[1:]) is not None
'''
TYPESCRIPT = '''const WORD = new RegExp("[a-z]+", "g");

export function clean(line: string, given: string): string[] {
  const spaced = RegExp(`\\\\s+${given}`);
  return line.split(spaced);
}

class Reader {
  read(line: string): boolean {
    return new RegExp("[0-9]+").test(line);
  }
}
'''
SWIFT = '''import Foundation

let word = try Regex("[a-z]+")

func clean(_ line: String, given: String) throws -> String {
    let spaced = try Regex("\\\\s+\\\\(given)")
    return line.replacing(spaced, with: " ")
}

struct Reader {
    init() throws {
        _ = try NSRegularExpression(pattern: #"\\d+"#)
    }
}
'''
FILES = {"shop/__init__.py": "", "shop/patterns.py": PYTHON_PATTERNS, "shop/orders.py": PYTHON,
         "web/clean.ts": TYPESCRIPT, "app/Clean.swift": SWIFT}


def repository(root: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    """A made-up repository holding `files`, each tracked."""
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def sites(root: pathlib.Path) -> Measured:
    """The regex sites the data names."""
    return build(root, "regexes").metrics[0]


def test_each_python_site_is_named_by_its_key_and_an_imported_constant_by_its_text(tmp_path: pathlib.Path) -> None:
    found = sites(repository(tmp_path, FILES))
    assert found.sites["shop/orders.py"] == (
        "shop/orders.py::clean::re.sub::\\s+",
        "shop/orders.py::clean::re.search::<given>",
        "shop/orders.py::clean::re.findall::[a-z]+",
        "shop/orders.py::clean::re.findall::[a-z]+#2",
        "shop/orders.py::Reader.read::re.match::[0-9]+",
        "shop/orders.py::Reader.read::re.match::[0-9]+#2",
    )
    assert found.files["shop/orders.py"] == 6


def test_an_imported_constant_the_tree_does_not_hold_is_named_as_imported(tmp_path: pathlib.Path) -> None:
    files = {"shop/orders.py": "import re\nfrom elsewhere import WORD\n\nre.compile(WORD)\n"}
    assert sites(repository(tmp_path, files)).sites == {
        "shop/orders.py": ("shop/orders.py::<module>::re.compile::<WORD: imported>",)}


def test_each_typescript_site_is_named_by_the_blocks_around_it(tmp_path: pathlib.Path) -> None:
    found = sites(repository(tmp_path, FILES))
    assert found.sites["web/clean.ts"] == (
        "web/clean.ts::<module>::RegExp::[a-z]+",
        "web/clean.ts::clean::RegExp::`\\\\s+${given}`",
        "web/clean.ts::Reader::RegExp::[0-9]+",
    )


def test_each_swift_site_is_named_by_the_blocks_around_it_and_its_label_passed_over(tmp_path: pathlib.Path) -> None:
    found = sites(repository(tmp_path, FILES))
    assert found.sites["app/Clean.swift"] == (
        "app/Clean.swift::<module>::Regex::[a-z]+",
        'app/Clean.swift::clean::Regex::"\\\\s+\\\\(given)"',
        "app/Clean.swift::Reader.init::NSRegularExpression::\\d+",
    )


def test_a_key_holds_while_the_lines_above_it_move(tmp_path: pathlib.Path) -> None:
    before = sites(repository(tmp_path / "before", FILES)).sites
    comment = {".py": "#", ".ts": "//", ".swift": "//"}
    shifted = {path: f"{comment[pathlib.PurePosixPath(path).suffix]} moved\n\n{body}" for path, body in FILES.items()}
    assert sites(repository(tmp_path / "after", shifted)).sites == before


def test_only_a_metric_that_names_its_instances_writes_them(tmp_path: pathlib.Path) -> None:
    root = repository(tmp_path, FILES)
    written = json.loads(text(build(root)))
    holding = [metric["name"] for metric in written["metrics"] if "sites" in metric]
    assert holding == ["regexes.sites"]
