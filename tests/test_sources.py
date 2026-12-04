"""What a source file is, on made-up paths: code by suffix or name, a script by its shebang, never a test, prose or
configuration; and the folder a file is counted under."""
from __future__ import annotations

import pathlib

import pytest

from regression_linter.config import RepoPath
from regression_linter.readers.sources import SourceRule


@pytest.mark.parametrize("path, source", [
    ("services/shop/shop/orders.py", True),
    ("web/lib/cart.tsx", True),
    ("deploy/shop.Dockerfile", True),
    ("deploy/Dockerfile", True),
    ("services/shop/tests/test_orders.py", False),
    ("services/shop/tests/helpers.py", False),
    ("services/shop/conftest.py", False),
    ("web/lib/cart.test.ts", False),
    ("web/lib/cart.spec.tsx", False),
    ("app/Sources/ShopTests.swift", False),
    ("services/shop/README.md", False),
    ("services/shop/settings.toml", False),
])
def test_what_a_source_file_is(tmp_path: pathlib.Path, path: str, source: bool) -> None:
    assert SourceRule(tmp_path).is_source(RepoPath(path)) is source


def test_a_file_with_no_suffix_is_code_by_its_shebang(tmp_path: pathlib.Path) -> None:
    (tmp_path / "run").write_bytes(b"#!/bin/sh\necho run\n")
    (tmp_path / "VERSION").write_bytes(b"1.2.3\n")
    rule = SourceRule(tmp_path)
    assert rule.is_source(RepoPath("run")) and not rule.is_source(RepoPath("VERSION"))


@pytest.mark.parametrize("path, top", [
    ("services/shop/shop/orders.py", "services/shop"),
    ("tools/lint/check.sh", "tools/lint"),
    ("tools/bump.py", "tools"),
])
def test_the_top_folder(path: str, top: str) -> None:
    assert SourceRule.top_folder(RepoPath(path)) == top
