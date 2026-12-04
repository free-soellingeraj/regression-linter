"""Each language's code and tests by path, and the paths a Python test names in its strings."""
from __future__ import annotations

import pytest

from regression_linter.readers.languages import Language, Named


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
