"""The package's own rules, read from its source and never by importing it.

No module of the package writes a file: it hands its text back, and the repository that uses it writes its own
files, where that repository's checks can see every writer. And no tracked file of this repository carries a date,
a private key, a credential, an address outside the domains reserved for examples, or a home directory.

The package is `regression_linter/` and the files of `quality/` that are this distribution's own (`ours`): each that
imports the distribution, or that a file of it imports. The other files of `quality/` are as they are in their home
repository, and are not held to these rules.
"""
from __future__ import annotations

import ast
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "regression_linter"
QUALITY = ROOT / "quality"
#: An import of this distribution, by the module it names.
IMPORTS = re.compile(r"^\s*(?:from|import)\s+((?:quality|regression_linter)[.\w]*)", re.MULTILINE)
#: What a call is named when it writes a file, whatever its arguments.
WRITES = frozenset({"write_text", "write_bytes", "extractall"})
SHUTIL_WRITES = frozenset({"copy", "copy2", "copyfile", "copytree", "move"})
OPENS = frozenset({"open", "fdopen"})
WRITING_MODES = frozenset("wax+")
#: Each module of the package that writes a file, and why. Held exact both ways.
WRITERS: dict[str, str] = {
    "readers/repo_tree.py": "RepoTree.archive unpacks a commit's tree into a folder its caller names, outside the "
                            "repository's own files",
    "data.py": "write() writes the regression data to the file its caller names; the command never calls it",
}
#: What must not be in a tracked file.
NEVER = {
    "a date": r"\b20\d\d-\d\d-\d\d\b",
    "a private key": r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
    "a credential": (r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{20,}"
                     r"|\bAIza[0-9A-Za-z_\-]{30,}|GOCSPX-[A-Za-z0-9_\-]{10,}|\bxox[abposr]-[A-Za-z0-9\-]{10,}"
                     r"|\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}|\bwhsec_[A-Za-z0-9]{10,}"
                     r"|\bsk-ant-[A-Za-z0-9_\-]{10,}|\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}"
                     r"|\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]+"),
    "an address": r"[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})",
    "a home directory": r"/(?:Users|home)/[A-Za-z0-9._\-]+/",
}
ADDRESS = "an address"
#: Domains reserved for examples (RFC 2606, RFC 6761): no one's address is at them.
RESERVED_DOMAINS = frozenset({"example.org", "example.com", "example.net"})
RESERVED_SUFFIXES = (".example", ".test", ".invalid", ".localhost")


def writing_call(node: ast.AST) -> bool:
    """Whether a piece of syntax is a call that writes a file."""
    match node:
        case ast.Call(func=ast.Attribute(attr=attr)) if attr in WRITES:
            return True
        case ast.Call(func=ast.Attribute(value=ast.Name(id="shutil"), attr=attr)) if attr in SHUTIL_WRITES:
            return True
        case ast.Call(func=ast.Attribute(attr="dump"), args=[_, _, *_]):
            return True
        case ast.Call(func=ast.Name(id=name) | ast.Attribute(attr=name), args=args, keywords=keywords) \
                if name in OPENS:
            modes = [*args[1:2], *(k.value for k in keywords if k.arg == "mode")]
            return any(type(m) is ast.Constant and bool(WRITING_MODES & set(str(m.value))) for m in modes)
    return False


def writers(root: pathlib.Path) -> set[str]:
    """Every module under `root` that writes a file, by its path from `root`."""
    modules = sorted(root.rglob("*.py"))
    return {p.relative_to(root).as_posix() for p in modules
            if any(writing_call(n) for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))))}


def ours() -> set[str]:
    """Every file of `quality/` that is this distribution's own, by its path from the repository's root: each that
    imports the distribution, or that a file of the distribution imports."""
    texts = {p: p.read_text(encoding="utf-8") for folder in (PACKAGE, QUALITY, ROOT / "tests")
             for p in sorted(folder.rglob("*.py"))}
    imported = {name for text in texts.values() for name in IMPORTS.findall(text)}
    named = {ROOT.joinpath(*name.split(".")) for name in imported}
    named |= {folder / "__init__" for folder in named}
    files = {p for p in texts if QUALITY in p.parents and (IMPORTS.search(texts[p]) or p.with_suffix("") in named)}
    return {p.relative_to(ROOT).as_posix() for p in files}


def tracked() -> list[str]:
    """Every file git tracks in this repository that is held to the package's rule."""
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], check=True, capture_output=True, text=True)
    # The rest of `quality/` is as it is in its home repository, kept whole: it is not held to the package's rule.
    held = ours()
    return [path for path in listed.stdout.split("\0") if path and (not path.startswith("quality/") or path in held)]


def reserved(address: str) -> bool:
    domain = address.rpartition("@")[2].lower()
    return domain in RESERVED_DOMAINS or domain.endswith(RESERVED_SUFFIXES)


def never(path: str, text: str) -> list[str]:
    """Each thing a file holds that it must not, as `path:line: what: text`."""
    found: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        for what, pattern in NEVER.items():
            for match in re.finditer(pattern, line):
                if not (what == ADDRESS and reserved(match.group(0))):
                    found.append(f"{path}:{number}: {what}: {match.group(0)}")
    return found


def test_no_module_of_the_package_writes_a_file() -> None:
    modules = sorted(PACKAGE.rglob("*.py"))
    # It read the package: a scan that read nothing would pass.
    assert {"__init__.py", "settings.py", "pin.py"} <= {p.name for p in modules}
    assert writers(PACKAGE) == set(WRITERS), "a module writes a file: hand its text back to the caller instead"
    held = {path.removeprefix("quality/") for path in ours()}
    assert {"area.py", "floor_record.py", "coupling_metrics.py", "counts/registry.py"} <= held
    assert writers(QUALITY) & held == set(), "a file of quality/ writes a file: hand its text back instead"


def test_the_files_of_quality_held_to_the_rules_are_the_distributions_own() -> None:
    held = ours()
    # A file the distribution imports, one that imports it, and two that are as their home repository has them.
    assert {"quality/floor_record.py", "quality/change_profile.py", "quality/structure_ratchet.py"} <= held
    assert not held & {"quality/pii_pipe.py", "quality/pin_guard.py", "quality/counts/structure.py"}


def test_a_planted_write_is_found(tmp_path: pathlib.Path) -> None:
    (tmp_path / "report.py").write_text('import pathlib\n\npathlib.Path("out.txt").write_text("x")\n')
    (tmp_path / "appends.py").write_text('with open("out.txt", "a") as handle:\n    pass\n')
    (tmp_path / "dumps.py").write_text('import json\n\nwith open("out.txt") as handle:\n    json.dump({}, handle)\n')
    (tmp_path / "reads.py").write_text('print(open("out.txt").read())\n')
    assert writers(tmp_path) == {"report.py", "appends.py", "dumps.py"}


def test_no_tracked_file_holds_a_date_a_key_a_credential_an_address_or_a_home_directory() -> None:
    paths = tracked()
    # It read this repository's files: the package and these tests among them.
    assert {"pyproject.toml", "regression_linter/settings.py", "quality/floor_record.py",
            "tests/test_package.py"} <= set(paths)
    found = [f for path in paths for f in never(path, (ROOT / path).read_text(encoding="utf-8"))]
    assert found == []


def test_each_pattern_finds_its_case() -> None:
    # Built by joining, so this file holds none of them.
    cases = {"a date": "on 20" + "24-01-02", "a private key": "-----BEGIN " + "EC PRIVATE KEY-----",
             "a credential": "gh" + "p_" + "a1B2" * 9, "an address": "someone" + "@" + "mail.org",
             "a home directory": "cd /" + "home/someone/code"}
    assert set(cases) == set(NEVER)
    for what, line in cases.items():
        assert [f.split(": ")[1] for f in never("case.txt", line)] == [what]
    assert never("case.txt", "write to someone" + "@" + "example.org") == []
