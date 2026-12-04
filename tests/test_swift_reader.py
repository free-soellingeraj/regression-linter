"""`source_graph.py`'s Swift reader on file-scope functions and constants: small modules written
here, one property each, where an app's files sit. The coupling gate measures what this reader
draws, so an edge it misses is a cycle the gate cannot see, and an edge it invents is a cycle that
fails a change for nothing.
"""
from __future__ import annotations

import pathlib
from collections.abc import Mapping

import pytest

from regression_linter.readers.source_graph import SwiftReader

APP = "app/Sources/Shop"
MODULE = "Shop"
#: A file-scope function, a type with a member of the same name, and a file-scope constant.
SCOPED = ("func scopedValue(_ provider: String) -> String {\n    provider\n}\n\n"
          "let STATE_PATH = \"/tmp/state\"\n")


def reader(files: Mapping[str, str]) -> SwiftReader:
    """A module of `files`, each `<name>.swift` in the app's folder, under the app's module name."""
    return SwiftReader({f"{APP}/{name}.swift": text for name, text in files.items()}, MODULE)


def edges(files: Mapping[str, str]) -> set[tuple[str, str]]:
    """Each dependency the reader draws among `files`, by their names."""
    return {(pathlib.PurePosixPath(a).stem, pathlib.PurePosixPath(b).stem)
            for a, deps in reader(files).graph().items() for b in deps}


def user(body: str) -> dict[str, str]:
    """`Scoped`, and a `User` whose one method's body is `body`."""
    return {"Scoped": SCOPED, "User": f"struct User {{\n    func shown() -> String {{\n        {body}\n    }}\n}}\n"}


def test_a_call_to_another_files_function_is_a_dependency() -> None:
    assert edges(user("return scopedValue(\"mail\")")) == {("User", "Scoped")}


def test_a_read_of_another_files_constant_is_a_dependency() -> None:
    assert edges(user("let path = STATE_PATH\n        return path")) == {("User", "Scoped")}


def test_code_a_string_interpolates_is_code() -> None:
    """What a string interpolates is an expression, so a call in it is a use."""
    assert edges(user("return \"now \\(scopedValue(\"mail\")) is read\"")) == {("User", "Scoped")}


@pytest.mark.parametrize("body", [
    pytest.param('return "scopedValue(STATE_PATH)"', id="a string"),
    pytest.param('return """\n        scopedValue(STATE_PATH)\n        """', id="a multi-line string"),
    pytest.param('return #"say "scopedValue(STATE_PATH)" raw"#', id="a raw string"),
    pytest.param('return "\\(1) and \\("scopedValue(STATE_PATH)")"', id="a string inside an interpolation"),
    pytest.param('// scopedValue(STATE_PATH)\n        return ""', id="a line comment"),
    pytest.param('/* outer /* inner */ scopedValue(STATE_PATH) */\n        return ""', id="a nested block comment"),
])
def test_the_names_in_a_string_or_a_comment_are_no_dependency(body: str) -> None:
    assert edges(user(body)) == set()


def test_a_member_of_the_same_name_is_no_dependency() -> None:
    """`x.name` and `.name` are members of some type, never the file-scope declaration."""
    assert edges(user("return other.scopedValue(\"mail\") + Paths.STATE_PATH + .scopedValue")) == set()


def test_a_name_written_under_its_modules_name_is_a_dependency() -> None:
    """`Shop.scopedValue` is the file-scope function, written in full because a member of the
    same name would otherwise be meant: a use, where a member is none, and nothing left out."""
    files = {"Scoped": SCOPED,
             "User": "struct User {\n    var scopedValue: String {\n        Shop.scopedValue(\"mail\")\n"
                     "    }\n}\n"}
    assert edges(files) == {("User", "Scoped")}
    assert reader(files).left_out() == 0


def test_an_argument_label_of_the_same_name_is_no_dependency() -> None:
    """A label in a call, and an outer label in a signature, name a parameter, not the function; nor
    is either left out as ambiguous, since neither declares the name."""
    files = {"Scoped": SCOPED,
             "User": "func show(scopedValue shown: String) -> String {\n    shown\n}\n\n"
                     "let line = show(scopedValue: \"mail\")\nlet path = make(STATE_PATH: 1)\n"}
    assert edges(files) == set()
    assert reader(files).left_out() == 0


def test_a_declaration_of_the_same_name_is_no_dependency() -> None:
    """`func`, `let`, `var` and `case` declare a name and use none, so nothing is left out either."""
    files = {"Scoped": SCOPED,
             "User": "enum Kind {\n    case scopedValue, STATE_PATH\n}\n\n"
                     "struct User {\n    let STATE_PATH: String\n    func scopedValue() -> String { \"\" }\n}\n"}
    assert edges(files) == set()
    assert reader(files).left_out() == 0


def test_a_name_declared_at_file_scope_in_two_files_is_left_out_and_counted() -> None:
    """Two overloads, one name: which one a call means is a type checker's question."""
    files = {"Crypto": "func hkdf(_ input: Int) -> Int {\n    input\n}\n",
             "Devices": "func hkdf(_ input: Int, count: Int) -> Int {\n    input * count\n}\n",
             "User": "struct User {\n    let key = hkdf(1)\n}\n"}
    assert edges(files) == set()
    assert reader(files).values(f"{APP}/User.swift").unresolved == {"hkdf"}
    assert reader(files).left_out() == 1


def test_a_name_the_using_file_also_declares_is_left_out_and_counted() -> None:
    """A member of the same name may be what the use means (`self.scopedValue`)."""
    files = {"Scoped": SCOPED,
             "User": "struct User {\n    var scopedValue: String { \"\" }\n    func shown() -> String {\n"
                     "        scopedValue\n    }\n}\n"}
    assert edges(files) == set()
    assert reader(files).left_out() == 1


def test_a_types_member_function_is_no_file_scope_declaration() -> None:
    """A method declared inside a type, or added to one by an extension, is no file-scope name."""
    files = {"Helper": "struct Helper {\n    func helperValue() -> Int { 1 }\n}\n\n"
                       "extension String {\n    func extended() -> Int { 2 }\n}\n",
             "User": "struct User {\n    let value = helperValue() + extended()\n}\n"}
    assert edges(files) == set()


def test_a_private_file_scope_name_is_its_own_files() -> None:
    """`private` and `fileprivate` at file scope keep a name to its file; `private(set)` does not."""
    files = {"Keys": "private let EMAIL_KEY = \"email\"\nfileprivate func secret() -> Int { 1 }\n"
                     "private(set) var shared = 0\n",
             "User": "struct User {\n    let key = EMAIL_KEY\n    let s = secret()\n}\n",
             "Other": "struct Other {\n    let n = shared\n}\n"}
    assert edges(files) == {("Other", "Keys")}
