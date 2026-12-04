"""The pin: the commit a requirements file names, the commit pip recorded, and the refusal when they differ."""
from __future__ import annotations

import json
import pathlib

import pytest

from regression_linter.pin import Pin, StaleEngine

#: A made-up commit.
PINNED = "0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c"
REQUIREMENT = "regression_linter @ git+https://example.org/regression-linter.git@" + PINNED


def pin_file(tmp_path: pathlib.Path, text: str) -> pathlib.Path:
    path = tmp_path / "requirements.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_pinned_reads_the_one_line(tmp_path: pathlib.Path) -> None:
    path = pin_file(tmp_path, "# the engine, by commit\n\n" + REQUIREMENT + "\n")
    assert Pin.pinned(path) == PINNED


def test_pinned_refuses_two_lines(tmp_path: pathlib.Path) -> None:
    path = pin_file(tmp_path, REQUIREMENT + "\npydantic>=2.13\n")
    with pytest.raises(ValueError, match="2 requirement lines"):
        Pin.pinned(path)


def test_pinned_refuses_a_line_with_no_commit(tmp_path: pathlib.Path) -> None:
    path = pin_file(tmp_path, "regression_linter @ git+https://example.org/regression-linter.git\n")
    with pytest.raises(ValueError, match="names no commit"):
        Pin.pinned(path)
    with pytest.raises(ValueError, match="names no commit"):
        Pin.pinned(pin_file(tmp_path, REQUIREMENT.removesuffix(PINNED) + "main\n"))


def test_commit_of_a_record_of_a_commit() -> None:
    record = {"url": "https://example.org/regression-linter.git",
              "vcs_info": {"vcs": "git", "commit_id": PINNED, "requested_revision": PINNED}}
    assert Pin.commit_of(json.dumps(record)) == PINNED


def test_commit_of_a_folder_and_of_none() -> None:
    folder = {"url": "file:///tmp/regression-linter", "dir_info": {"editable": True}}
    assert Pin.commit_of(json.dumps(folder)) is None
    assert Pin.commit_of(None) is None


def test_enforce_refuses_a_package_installed_from_a_folder(tmp_path: pathlib.Path) -> None:
    # The tests run against a package installed from its folder, which pins no commit.
    assert Pin.installed() is None
    path = pin_file(tmp_path, REQUIREMENT + "\n")
    with pytest.raises(StaleEngine) as refused:
        Pin.enforce(path)
    said = str(refused.value)
    assert PINNED in said and "from no commit" in said
    assert "pip install --force-reinstall --no-deps -r " + str(path) in said
