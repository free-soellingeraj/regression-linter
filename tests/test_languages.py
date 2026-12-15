"""Each language's config; its code and tests by path, read from it; a made-up language read from its config alone;
and the paths a Python test names in its strings."""
from __future__ import annotations

import pathlib
import subprocess

import pytest

from regression_linter.quality.area import Tree
from regression_linter.quality.change_spread import READINGS
from regression_linter.quality.coupling_metrics import COMPONENTS
from regression_linter.quality.made_of import BRACED
from regression_linter.quality.reading_order import READERS
from regression_linter.quality.structure_ratchet import LEXERS
from regression_linter.quality.table import Exclusion
from regression_linter.readers.languages import CONFIGS, Language, Named
from regression_linter.settings import READING, LanguageSettings


def test_every_language_has_a_config_of_its_own_and_no_suffix_is_measured_as_two() -> None:
    assert set(CONFIGS) == set(Language)
    assert len({id(config) for config in CONFIGS.values()}) == len(Language)
    measured = [suffix for language in Language for suffix in language.config.suffixes]
    assert len(measured) == len(set(measured))


@pytest.mark.parametrize("path, measured, written_in", [
    ("shop/orders.py", Language.PYTHON, Language.PYTHON),
    ("web/lib/cart.tsx", Language.TYPESCRIPT, Language.TYPESCRIPT),
    ("web/lib/globals.d.ts", Language.TYPESCRIPT, Language.TYPESCRIPT),
    ("app/Sources/Cart.swift", Language.SWIFT, Language.SWIFT),
    pytest.param("web/build.mjs", None, Language.TYPESCRIPT, id="code of a language that the tree does not measure"),
    ("app/Cart.kt", None, None),
    ("README.md", None, None),
])
def test_a_files_language_is_the_one_whose_config_names_its_suffix(path: str, measured: Language | None,
                                                                   written_in: Language | None) -> None:
    assert (Language.measured(path), Language.of(path)) == (measured, written_in)


def test_the_default_exclusion_is_the_general_list_and_each_languages_own() -> None:
    patterns = Exclusion.default().patterns
    tests = [pattern for language in Language for pattern in language.config.every_test]
    declarations = [pattern for language in Language for pattern in language.config.declarations]
    assert patterns == (*READING.tests_default, *tests, *READING.migrations_default, *declarations)
    assert len(patterns) == len(set(patterns)) and Exclusion.default().generated
    assert set(patterns) == {"tests/", "test/", "testing/", "migrations/", "test_*.py", "*_test.py", "conftest.py",
                             "__tests__/", "*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx", "*.d.ts", "Tests/",
                             "*Tests.swift"}


def test_a_language_is_read_from_its_config_alone(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A made-up config, of Kotlin, put in Swift's place: the tree's reader, the default exclusion and the answers by
    path follow it, with no word of Kotlin anywhere else."""
    kotlin = LanguageSettings(suffixes=(".kt",), also_code=(".kts",), tests=("*Test.kt",),
                              also_tests=("kotlinTest/",), declarations=("*.gen.kt",))
    monkeypatch.setitem(CONFIGS, Language.SWIFT, kotlin)
    for path in ("app/Cart.kt", "app/CartTest.kt", "app/kotlinTest/Fake.kt", "app/Api.gen.kt", "app/Cart.swift",
                 "build.gradle.kts"):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("val x = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    assert Tree(tmp_path).paths == ("app/Cart.kt",)
    assert Language.measured("app/Cart.kt") is Language.SWIFT and Language.measured("app/Cart.swift") is None
    assert Language.of("build.gradle.kts") is Language.SWIFT
    in_tests = [path for path in ("t/CartTest.kt", "t/Fake.kt", "t/CartTest.kts") if Language.SWIFT.is_test(path)]
    assert in_tests == ["t/CartTest.kt"]


def test_each_reader_of_a_languages_syntax_is_kept_by_its_language() -> None:
    for readers in (LEXERS, COMPONENTS, BRACED, READINGS, READERS):
        assert readers and all(reader.language is language for language, reader in readers.items())
    assert set(COMPONENTS) == set(Language) == set(READERS)


@pytest.mark.parametrize("language, path, code, test", [
    (Language.PYTHON, "shop/orders.py", True, False),
    (Language.PYTHON, "tests/test_orders.py", True, True),
    (Language.TYPESCRIPT, "web/lib/cart.tsx", True, False),
    (Language.TYPESCRIPT, "web/lib/cart.test.ts", True, True),
    (Language.SWIFT, "app/Tests/CartTests.swift", True, True),
    (Language.PYTHON, "web/lib/cart.ts", False, False),
])
def test_code_and_tests_by_path(language: Language, path: str, code: bool, test: bool) -> None:
    assert (language.is_code(path), language.is_test(path)) == (code, test)


def test_a_test_names_a_path_in_a_string_and_in_a_chain_of_strings() -> None:
    text = 'A = "shop/orders.py"\nB = ROOT / "tools" / "lint.py"\nC = "word"\n'
    # "lint.py" holds a `.`, so it is a path on its own as well as the chain's last part.
    assert Named.of(text) == frozenset({"shop/orders.py", "tools/lint.py", "lint.py"})


def test_a_test_that_does_not_parse_names_nothing() -> None:
    assert Named.of("def (:\n") == frozenset()


@pytest.mark.parametrize("named, path, names", [
    pytest.param(frozenset({"services/shop/tests/golden/doors.json"}), "services/shop/tests/golden/doors.json", True,
                 id="the whole path"),
    pytest.param(frozenset({"golden/doors.json"}), "services/shop/tests/golden/doors.json", True,
                 id="a tail of two parts"),
    pytest.param(frozenset({"doors.json"}), "services/shop/tests/golden/doors.json", False,
                 id="a tail of one part"),
    pytest.param(frozenset({"den/doors.json"}), "services/shop/tests/golden/doors.json", False,
                 id="a tail that cuts a part"),
])
def test_a_test_names_a_path_whole_or_by_a_tail_of_two_parts_or_more(named: frozenset[str], path: str,
                                                                    names: bool) -> None:
    assert Named.names(named, path) is names
