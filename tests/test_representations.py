"""The representation count, broken from the outside on a made-up repository with the changes a later author would
really make: a new type that repeats a table's columns in each language turns it red, one that shares two does not,
nor a wide composite under the share, and a renamed copy is caught through the alias list or through the mapping
code that copies it, in each form the tool reads. Each blind spot of the tool's header is held as it is.
"""
from __future__ import annotations

import ast
import functools
import pathlib
import subprocess
from collections.abc import Mapping
from enum import StrEnum

import pytest

from regression_linter.config import Alias, Allowance, Changes, Duplication, Repository
from regression_linter.quality.change_spread import Declared, NamedToday
from regression_linter.quality.coupling_metrics import (Application, Defined, EditSites, PythonComponent, Surveyed,
                                                        SwiftComponent, Tables, TypeScriptComponent)
from regression_linter.quality.floor_record import Keeping
from regression_linter.quality.representation_count import (Census, Cli, Finding, Form, Record, Spelling, Verdict,
                                                            Written)
from regression_linter.readers.languages import Language
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.readers.source_graph import Checkout, PythonReader, SwiftReader, Tokens, TypeScriptReader
from regression_linter.settings import PYTHON, REPRESENTATIONS

SETUP = ("-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
         "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=base")
SHOP = "services/shop/shop"
MODELS = f"{SHOP}/models.py"
#: Where a generator writes each table's model.
ROW_MODELS = f"{SHOP}/tables.py"
APP = "app/Sources/Shop"
RECORD = "floors/representations.json"
KEEPING = Keeping(record=RECORD, lock_in="python -m tools.representations --write",
                  instead="Use the table's model instead.", fallen="the record fell: {command}")


class Part(StrEnum):
    """The made-up shop's components, and its tables."""
    SHOP = "shop"
    WEB = "web"
    APP = "app"
    SHOP_TABLES = "shop_tables"


APPLICATION = Application(folder=SHOP, import_root="services/shop", sets=f"{SHOP}/enums.py",
                          tables=Tables(name=Part.SHOP_TABLES, models=f"{SHOP}/models",
                                        repositories=f"{SHOP}/repositories"))
SURVEYED = Surveyed(
    components=(PythonComponent(name=Part.SHOP, folders=(SHOP,), import_roots=("services/shop",),
                                left_out=PYTHON.component_left_out),
                TypeScriptComponent(name=Part.WEB, folders=("web/lib",), app="web"),
                SwiftComponent(name=Part.APP, folders=(APP,))),
    applications=(APPLICATION,),
    unopened=(Allowance(path="web/lib/words/strings.ts", reason="a file of words, read by people"),))
CHANGES = Changes(generated=(ROW_MODELS,), roots=("services", "web", "app"), import_roots=("services/shop",))
#: The shop's own list of other names its columns travel under: a ledger names a customer's parts its own way.
ALIASES = (Alias(table="customers", column="given", name="given_name", shown_in=f"{APP}/Ledger.swift"),
           Alias(table="customers", column="family", name="family_name", shown_in=f"{APP}/Ledger.swift"),
           Alias(table="customers", column="org", name="organization", shown_in=f"{APP}/Ledger.swift"))
DUPLICATION = Duplication(aliases=ALIASES, row_models=ROW_MODELS, harness=("services/shop/testing/",))


class ShopDeclared(Declared):
    """What one side of the made-up shop declares: its tables, each with the names its row class annotates."""

    def __init__(self, checkout: Checkout) -> None:
        super().__init__(checkout)
        texts = checkout.texts([MODELS])
        self.sites = EditSites(PythonReader(texts, [APPLICATION.import_root]), SwiftReader({}), TypeScriptReader({}, ""),
                               [APPLICATION])

    @functools.cached_property
    def tables(self) -> Mapping[Defined, str]:
        found: dict[Defined, str] = {}
        for module, name in self.sites.tables:
            [node] = [c for c in self.sites.classes(module) if c.name == name]
            found[(module, name)] = next((v for s in node.body if EditSites.assigned(s) == "__tablename__"
                                          and (v := EditSites.member(s)) is not None), name)
        return found

    @functools.cached_property
    def columns(self) -> Mapping[Defined, frozenset[str]]:
        found: dict[Defined, frozenset[str]] = {}
        for module, name in self.tables:
            [node] = [c for c in self.sites.classes(module) if c.name == name]
            found[(module, name)] = frozenset(s.target.id for s in node.body
                                              if type(s) is ast.AnnAssign and type(s.target) is ast.Name)
        return found

    @functools.cached_property
    def members(self) -> Mapping[Defined, Mapping[str, str]]:
        return self.sites.members

    @functools.cached_property
    def fields(self) -> Mapping[str, tuple[str, ...]]:
        return {}


def test_one_spelling_for_a_name() -> None:
    assert [Spelling.snake(n) for n in ("orderKey", "OrderKey", "order_key", "orderID", "URLValue", "_given")] \
        == ["order_key", "order_key", "order_key", "order_id", "url_value", "given"]


# --- a made-up repository, broken from the outside -------------------------------------------------------------------

TABLES_TEXT = '''from sqlalchemy.orm import Mapped


class ShopTable:
    """The base every table of the file takes."""


class CustomerRow(ShopTable):
    __tablename__ = "customers"
    given: Mapped[str]
    family: Mapped[str]
    nickname: Mapped[str]
    org: Mapped[str]
    birthday: Mapped[str]


class AccountRow(ShopTable):
    __tablename__ = "accounts"
    ext_id: Mapped[str]
    name: Mapped[str]
    kind: Mapped[str]
'''
GENERATED_MODEL = '''class Customer:
    given: str
    family: str
    nickname: str
    org: str
    birthday: str
'''
PROFILES = '''from pydantic import BaseModel

from shop.parts import ProfileBase


class ProfileOut(ProfileBase):
    """Its other two columns are its base's, in another module."""
    org: str
'''
PARTS = '''from pydantic import BaseModel


class ProfileBase(BaseModel):
    given: str
    family: str
'''
WIRE = '''export interface ProfileWire {
  given: string;
  family: string;
  nickname: string;
}
'''
SWIFT = '''struct ProfileRow: Equatable {
    let given: String
    var family: String
    var org: String { "" }
    static let nickname = ""
    let birthday: String
}
'''
TESTED = '''class Fake:
    given: str
    family: str
    org: str
'''
BASE: Mapping[str, str] = {
    MODELS: TABLES_TEXT,
    ROW_MODELS: GENERATED_MODEL,
    f"{SHOP}/profiles.py": PROFILES,
    f"{SHOP}/parts.py": PARTS,
    "web/lib/profiles.ts": WIRE,
    f"{APP}/Profiles.swift": SWIFT,
    "services/shop/tests/test_profiles.py": TESTED,
}
#: A new type that repeats three of the customers table's columns, in each language, as a later author writes one.
REPEATS: Mapping[Language, tuple[str, str, str]] = {
    Language.PYTHON: (f"{SHOP}/export.py", "CustomerExport",
                      "from dataclasses import dataclass\n\n\n@dataclass(frozen=True)\nclass CustomerExport:\n"
                      "    given: str\n    family: str\n    birthday: str\n"),
    Language.TYPESCRIPT: ("web/lib/people.ts", "PersonWire",
                          "export type PersonWire = {\n  given: string;\n  family?: string;\n  readonly org: string;\n};\n"),
    Language.SWIFT: (f"{APP}/People.swift", "PersonProfile",
                     # Not the base's `ProfileRow` again: the same three fields in one language are a set of their own.
                     "struct PersonProfile {\n    let org: String\n    let family: String\n"
                     "    var birthday: String = \"\" {\n        didSet { }\n    }\n}\n"),
}


class Repo:
    """A throwaway repository: a base commit, then files changed from outside in its working tree and index."""

    def __init__(self, root: pathlib.Path, files: Mapping[str, str]) -> None:
        self.root = root
        self.git("init", "-q")
        self.put(files)
        self.git("commit", "-q", "-m", "base")
        (root / RECORD).parent.mkdir(parents=True, exist_ok=True)
        (root / RECORD).write_text(Record.of(self.census()).text(), encoding="utf-8")

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", *SETUP, "-C", str(self.root), *args], capture_output=True, text=True,
                              check=True)
        return done.stdout.strip()

    def put(self, files: Mapping[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")
        self.git("add", "-A")

    def census(self, aliases: tuple[Alias, ...] = ALIASES, mine: bool = True) -> Census:
        duplication = DUPLICATION.model_copy(update={"aliases": aliases})
        return Census(NamedToday(RepoTree(self.root), None), SURVEYED, CHANGES, duplication, ShopDeclared, mine)

    def verdict(self) -> Verdict:
        return Verdict.of(self.census(), Record.load(self.root / RECORD), KEEPING)

    def run(self, *argv: str) -> int:
        """The command line, as a repository's own tool runs it: it writes what it is handed."""
        answer = Cli.main(argv, Repository(root=self.root, base="base"), CHANGES, SURVEYED, DUPLICATION,
                          ShopDeclared, KEEPING)
        for written in answer.writes:
            (self.root / written.path).write_text(written.text, encoding="utf-8")
        return answer.code


@pytest.fixture
def repo(tmp_path: pathlib.Path) -> Repo:
    return Repo(tmp_path, BASE)


def standing(verdict: Verdict) -> list[Finding]:
    """A verdict's findings but `COUNTED`: a change that adds or removes a declaration moves the count as well,
    which its own test holds (`test_how_many_is_a_measure`)."""
    return [finding for finding, _ in verdict.findings if finding is not Finding.COUNTED]


def test_the_made_up_base_is_read_as_written(repo: Repo) -> None:
    """Each language's representation at the base, a base followed through an import, a getter and a static left
    out; the generated model and the test's class apart; the table's own row class nothing."""
    census = repo.census()
    assert Record.load(repo.root / RECORD).tables == {
        "accounts": (),
        "customers": (f"{APP}/Profiles.swift:ProfileRow", f"{SHOP}/profiles.py:ProfileOut",
                      "web/lib/profiles.ts:ProfileWire")}
    assert census.fields(f"{SHOP}/profiles.py:ProfileOut") == {"given", "family", "org"}
    assert census.fields(f"{APP}/Profiles.swift:ProfileRow") == {"given", "family", "birthday"}
    assert {(r.declaration.written, r.entry) for r in census.representations if r.declaration.written is not Written.HAND} \
        == {(Written.GENERATED, f"{ROW_MODELS}:Customer"), (Written.TEST, "services/shop/tests/test_profiles.py:Fake")}
    assert repo.verdict().ok


@pytest.mark.parametrize("language", list(Language))
def test_a_new_type_that_repeats_a_table_turns_it_red(repo: Repo, language: Language) -> None:
    path, name, text = REPEATS[language]
    repo.put({path: text})
    verdict = repo.verdict()
    assert standing(verdict) == [Finding.ROSE]
    said = verdict.said()
    assert f"\n    {path}:" in said and f" {name}: shares " in said
    assert "ROSE customers: 4" in said and f"`Customer` in {ROW_MODELS}" in said
    assert repo.run("--write") == 1
    assert len(Record.load(repo.root / RECORD).tables["customers"]) == 3


def test_a_type_that_shares_two_columns_is_none(repo: Repo) -> None:
    repo.put({f"{SHOP}/greeting.py": "class Greeting:\n    given: str\n    family: str\n    text: str\n"})
    assert standing(repo.verdict()) == []


def test_a_wide_composite_under_the_share_is_none(repo: Repo) -> None:
    """Three columns, but they are half of its fields: a view that joins a profile to other things."""
    repo.put({"web/lib/row.ts": "export interface ProfileRowView {\n  given: string;\n  family: string;\n"
                                "  org: string;\n  basket: string;\n  unread: number;\n  pinned: boolean;\n}\n"})
    census = repo.census()
    assert census.represents(census.declarations["web/lib/row.ts:ProfileRowView"]) is None
    assert standing(repo.verdict()) == []


def test_a_renamed_copy_is_caught_only_through_the_alias_list(repo: Repo) -> None:
    """A ledger names a customer's parts its own way: three of them meet a column only by an alias."""
    repo.put({f"{APP}/Ledger.swift":
              "struct LedgerEntry {\n    let givenName: String\n    let familyName: String\n    let organization: String\n"
              "    let phones: [String]\n}\n"})
    key = f"{APP}/Ledger.swift:LedgerEntry"
    with_aliases, without = repo.census(), repo.census(aliases=())
    assert with_aliases.represents(with_aliases.declarations[key]).table == "customers"
    assert without.represents(without.declarations[key]) is None
    assert standing(repo.verdict()) == [Finding.ROSE]


def test_a_derived_row_class_is_none(repo: Repo) -> None:
    repo.put({MODELS: TABLES_TEXT + "\n\nclass MadeCustomerRow(CustomerRow):\n    made: bool\n"})
    assert standing(repo.verdict()) == []


def test_a_fall_is_red_until_it_is_written_and_a_rise_is_refused(repo: Repo) -> None:
    (repo.root / "web/lib/profiles.ts").unlink()
    repo.git("add", "-A")
    verdict = repo.verdict()
    assert standing(verdict) == [Finding.FELL] and KEEPING.lock_in in verdict.said()
    assert repo.run() == 1
    assert repo.run("--write") == 0 and repo.verdict().ok
    assert len(Record.load(repo.root / RECORD).tables["customers"]) == 2
    repo.put({REPEATS[Language.PYTHON][0]: REPEATS[Language.PYTHON][2]})
    before = (repo.root / RECORD).read_text(encoding="utf-8")
    assert repo.run("--write") == 1
    assert (repo.root / RECORD).read_text(encoding="utf-8") == before


def test_a_file_the_reader_does_not_open_is_never_read(repo: Repo) -> None:
    """A repeat of the customers table in a file of `Surveyed.unopened`: no declaration of it is read, and nothing
    rises; the same file beside it is read."""
    repeat = REPEATS[Language.TYPESCRIPT][2]
    repo.put({"web/lib/words/strings.ts": repeat})
    assert not any(d.path == "web/lib/words/strings.ts" for d in repo.census().declarations.values())
    assert standing(repo.verdict()) == []
    repo.put({"web/lib/words/beside.ts": repeat})
    assert standing(repo.verdict()) == [Finding.ROSE]


def test_as_many_but_others_is_red_until_written(repo: Repo) -> None:
    text = (repo.root / f"{SHOP}/profiles.py").read_text(encoding="utf-8")
    repo.put({f"{SHOP}/profiles.py": text.replace("ProfileOut", "ProfileShown")})
    assert standing(repo.verdict()) == [Finding.MOVED]


# --- the same fields, and how many -----------------------------------------------------------------------------------

#: Two types of one language with the same three fields, and a third in another language with them too.
TWINS = {f"{SHOP}/first.py": "from pydantic import BaseModel\n\n\nclass StockReport(BaseModel):\n"
                             "    written: int\n    dropped: int\n    set_aside: int\n",
         f"{SHOP}/second.py": "from pydantic import BaseModel\n\n\nclass ShelfCounted(BaseModel):\n"
                              "    set_aside: int\n    written: int\n    dropped: int\n",
         "web/lib/stock.ts": "export interface Counted {\n  written: number;\n  dropped: number;\n  set_aside: number;\n}\n"}


def test_the_same_fields_in_one_language_are_a_set_and_a_new_one_is_a_rise(repo: Repo) -> None:
    """Whatever the two describe, and in whatever order they write them; another language's is no member."""
    repo.put(TWINS)
    verdict = repo.verdict()
    assert repo.census().same == ((f"{SHOP}/first.py:StockReport", f"{SHOP}/second.py:ShelfCounted"),)
    assert standing(verdict) == [Finding.ROSE] and "ROSE the same fields: 2" in verdict.said()
    before = (repo.root / RECORD).read_text(encoding="utf-8")
    assert repo.run("--write") == 1 and (repo.root / RECORD).read_text(encoding="utf-8") == before


def test_a_set_the_record_holds_may_shrink_and_never_grow(repo: Repo) -> None:
    repo.put(TWINS)
    (repo.root / RECORD).write_text(Record.of(repo.census()).text(), encoding="utf-8")   # as if always there
    assert repo.verdict().ok
    third = TWINS[f"{SHOP}/second.py"].replace("ShelfCounted", "ShelfTallied")
    repo.put({f"{SHOP}/third.py": third})
    assert standing(repo.verdict()) == [Finding.ROSE]
    (repo.root / f"{SHOP}/third.py").unlink()
    (repo.root / f"{SHOP}/second.py").unlink()
    repo.git("add", "-A")
    assert standing(repo.verdict()) == [Finding.FELL]
    assert repo.run("--write") == 0 and repo.verdict().ok
    assert Record.load(repo.root / RECORD).same == ()


def test_two_fields_alike_and_a_type_with_no_field_of_its_own_are_no_set(repo: Repo) -> None:
    """A common pair says nothing, and a type that only derives is its base under another name."""
    repo.put({f"{SHOP}/pairs.py": "from pydantic import BaseModel\n\n\nclass Crate(BaseModel):\n"
                                  "    name: str\n    version: str\n\n\nclass Server(BaseModel):\n"
                                  "    name: str\n    version: str\n",
              f"{SHOP}/kin.py": TWINS[f"{SHOP}/first.py"] + "\n\nclass Again(StockReport):\n    pass\n"})
    census = repo.census()
    assert census.same == () and standing(repo.verdict()) == []
    assert census.counted[Language.PYTHON.value] == repo_count(repo) + 3        # Crate, Server, StockReport


def repo_count(repo: Repo) -> int:
    """How many Python declarations the record holds for the base."""
    return Record.load(repo.root / RECORD).declarations[Language.PYTHON.value]


def test_how_many_is_a_measure(repo: Repo) -> None:
    """Held to the tree, written again as it moves, and never refused: a rise in it is no rise."""
    assert Record.load(repo.root / RECORD).declarations == {"python": 2, "typescript": 1, "swift": 1}
    repo.put({f"{SHOP}/pairs.py": "from pydantic import BaseModel\n\n\nclass Crate(BaseModel):\n"
                                  "    name: str\n    version: str\n"})
    verdict = repo.verdict()
    assert [finding for finding, _ in verdict.findings] == [Finding.COUNTED] and not verdict.rises
    assert "COUNTED python: 2 -> 3" in verdict.said() and repo.run() == 1
    assert repo.run("--write") == 0 and repo.verdict().ok


# --- aliases mined from mapping code ---------------------------------------------------------------------------------

#: A profile as an import gives it: two of its fields are the customers table's columns under names no alias holds.
PROFILE_IN = {f"{SHOP}/profile_in.py": "from pydantic import BaseModel\n\n\nclass ProfileIn(BaseModel):\n"
                                       "    first: str\n    last: str\n    org: str\n    phones: list[str]\n"}
PROFILE_KEY = f"{SHOP}/profile_in.py:ProfileIn"
IMPORTS = "from shop.profile_in import ProfileIn\nfrom shop.models import CustomerRow\n\n\n"
#: The Python code that copies a `ProfileIn` into a customer, as a later author writes it, in each form the tool reads.
COPIES: Mapping[str, str] = {
    "keyword": IMPORTS + "def kept(profile: ProfileIn) -> CustomerRow:\n"
                         "    return CustomerRow(given=profile.first, family=profile.last, org=profile.org)\n",
    "assignment": IMPORTS + "def filled(row: CustomerRow, profile: ProfileIn | None) -> None:\n"
                            "    row.given = profile.first\n    row.family, row.org = profile.last, profile.org\n",
    "loop": IMPORTS + "def filled(pairs: list[tuple[ProfileIn, CustomerRow]]) -> None:\n    for profile, row in pairs:\n"
                      "        row.given, row.family = (\n            profile.first, profile.last)\n",
}


@pytest.mark.parametrize("form", list(COPIES))
def test_a_renamed_copy_is_found_through_python_mapping_code(repo: Repo, form: str) -> None:
    """A copy whose names no alias holds: it is a customer only through the code that copies it into one, the alias
    held in that one declaration, its site's lines holding both names."""
    repo.put({**PROFILE_IN, f"{SHOP}/copy.py": COPIES[form]})
    census, plain = repo.census(), repo.census(mine=False)
    assert plain.represents(plain.declarations[PROFILE_KEY]) is None
    found = census.represents(census.declarations[PROFILE_KEY])
    assert found is not None and found.table == "customers" and set(found.columns) == {"given", "family", "org"}
    mined = {(m.table, m.column, m.name, m.declaration) for m in census.mined}
    assert mined == {("customers", "given", "first", PROFILE_KEY), ("customers", "family", "last", PROFILE_KEY)}
    for m in census.mined:
        text = "\n".join(COPIES[form].splitlines()[m.site.line - 1:m.site.end])
        assert {m.column, m.name} <= {Spelling.snake(w) for w in Tokens.words(text)}, m
    assert standing(repo.verdict()) == [Finding.ROSE]


#: The same copy in the languages that have no row classes: a Swift initializer and a TypeScript literal.
ELSEWHERE: Mapping[str, Mapping[str, str]] = {
    "swift": {f"{APP}/Ledger.swift":
              "struct LedgerEntry {\n    let first: String\n    let last: String\n    let org: String\n"
              "    let phones: [String]\n}\n\nfunc ledger(of customer: Customer) -> LedgerEntry {\n"
              "    LedgerEntry(first: customer.given, last: customer.family!, org: customer.org, phones: [])\n}\n"},
    "typescript": {"web/lib/view.ts":
                   "export interface ProfileView {\n  first: string;\n  last: string;\n  org: string;\n  phones: string[];\n}\n\n"
                   "export function view(row: Row): ProfileView {\n"
                   "  const shown: ProfileView = { first: row.given, last: row?.family, org: row.org, phones: [] };\n"
                   "  return shown;\n}\n"},
    "typescript satisfies": {"web/lib/view.ts":
                             "export interface ProfileView {\n  first: string;\n  last: string;\n  org: string;\n"
                             "  phones: string[];\n}\n\nexport function view(row: Row): ProfileView {\n"
                             "  return { first: row.given, last: row.family, org: row.org, phones: [] } satisfies ProfileView;\n}\n"},
}
ELSEWHERE_KEYS = {"swift": f"{APP}/Ledger.swift:LedgerEntry",
                  "typescript": "web/lib/view.ts:ProfileView",
                  "typescript satisfies": "web/lib/view.ts:ProfileView"}


@pytest.mark.parametrize("form", list(ELSEWHERE))
def test_a_renamed_copy_is_found_through_swift_and_typescript_mapping_code(repo: Repo, form: str) -> None:
    """No value's type is known in either: the alias holds in the declaration written, for every table with the
    column, and counts no hop."""
    repo.put(ELSEWHERE[form])
    key = ELSEWHERE_KEYS[form]
    census, plain = repo.census(), repo.census(mine=False)
    assert plain.represents(plain.declarations[key]) is None
    found = census.represents(census.declarations[key])
    assert found is not None and found.table == "customers"
    assert {(m.table, m.column, m.name, m.declaration) for m in census.mined} \
        == {(None, "given", "first", key), (None, "family", "last", key)}
    assert not any(census.hops.values())
    assert standing(repo.verdict()) == [Finding.ROSE]


def test_an_assignment_whose_left_side_is_not_said_is_skipped_and_counted(repo: Repo) -> None:
    """An unannotated parameter, `self`, and a name bound twice another way are not known: each pair is counted, none
    read. An assignment into a declaration that is no row class is not read, and is not counted either."""
    repo.put({**PROFILE_IN, f"{SHOP}/copy.py":
              IMPORTS + "def filled(row, profile: ProfileIn) -> None:\n"
                        "    row.given, row.family = profile.first, profile.last\n\n\n"
                        "def again(profile: ProfileIn) -> None:\n    row = CustomerRow()\n"
                        "    with open(profile.first) as row:\n        row.given = profile.first\n\n\n"
                        "def other(profile: ProfileIn, row: CustomerRow) -> None:\n    profile.first = row.given\n\n\n"
                        "class Holder:\n    def put(self, profile: ProfileIn) -> None:\n        self.given = profile.first\n"})
    census = repo.census()
    sites, skipped = census.mapping
    assert skipped == 4 and census.mined == ()
    assert [(s.form, s.target, census.read(s)) for s in sites] == [(Form.ASSIGNMENT, PROFILE_KEY, False)]
    assert census.represents(census.declarations[PROFILE_KEY]) is None


def test_a_stray_rename_holds_in_its_own_declaration_alone(repo: Repo) -> None:
    """`Shown(label=x.nickname)` makes `label` a `nickname` in `Shown`, never in another declaration with a `label`."""
    repo.put({f"{SHOP}/stray.py":
              "from pydantic import BaseModel\n\n\nclass Shown(BaseModel):\n    label: str\n    given: str\n"
              "    family: str\n\n\nclass Other(BaseModel):\n    label: str\n    given: str\n    family: str\n"
              "    extra: str\n\n\ndef shown(x: object) -> Shown:\n"
              "    return Shown(label=x.nickname, given=x.given, family=x.family)\n"})
    census = repo.census()
    shown = census.represents(census.declarations[f"{SHOP}/stray.py:Shown"])
    assert shown is not None and "nickname" in shown.columns
    assert census.represents(census.declarations[f"{SHOP}/stray.py:Other"]) is None


def test_one_field_shares_one_column(repo: Repo) -> None:
    """A name two columns travel under (`CustomerRow(given=x.name, family=x.name)`, held for every declaration) is
    one field: it shares one of them, and `Person` shares two columns, not three."""
    repo.put({f"{SHOP}/named.py":
              "from shop.models import CustomerRow\n\n\ndef named(x: object) -> CustomerRow:\n"
              "    return CustomerRow(given=x.name, family=x.name)\n\n\n"
              "class Person:\n    name: str\n    org: str\n    phone: str\n"})
    census = repo.census()
    assert {(m.table, m.column, m.name, m.declaration) for m in census.mined} \
        == {("customers", "given", "name", None), ("customers", "family", "name", None)}
    fields = census.fields(f"{SHOP}/named.py:Person")
    columns, met = census.counting["customers"].meets(fields)
    assert met == {"name", "org"} and len(met) >= REPRESENTATIONS.share * len(fields) and len(columns) == 2
    assert census.represents(census.declarations[f"{SHOP}/named.py:Person"]) is None


def test_a_column_is_no_other_name_of_its_table_s_columns(repo: Repo) -> None:
    """`CustomerRow(nickname=x.given)` copies one column into another: no alias, since `given` meets `given`. And a
    field that is a column meets that column alone, whatever an alias says: `Person`'s `given` cannot stand for
    `nickname` while `aka` stands for `given`, so it shares two columns, not three."""
    repo.put({f"{SHOP}/named.py":
              "from shop.models import CustomerRow\n\n\ndef named(x: object) -> CustomerRow:\n"
              "    return CustomerRow(nickname=x.given)\n\n\n"
              "class Person:\n    given: str\n    aka: str\n    org: str\n"})
    assert repo.census().mined == ()
    shown = f"{SHOP}/named.py"
    census = repo.census(aliases=(Alias(table="customers", column="nickname", name="given", shown_in=shown),
                                  Alias(table="customers", column="given", name="aka", shown_in=shown)))
    columns, met = census.tables["customers"].meets(census.fields(f"{shown}:Person"))
    assert met == {"given", "aka", "org"} and columns == {"given", "org"}
    assert census.represents(census.declarations[f"{shown}:Person"]) is None


def test_a_value_that_is_no_plain_attribute_is_no_site(repo: Repo) -> None:
    """A call, a method, a subscript, and a name the file binds (an enum's member, a module's constant)."""
    repo.put({**PROFILE_IN, f"{SHOP}/copy.py":
              "from enum import StrEnum\n\nfrom shop.profile_in import ProfileIn\nfrom shop.models import CustomerRow\n\n\n"
              "class Kind(StrEnum):\n    FIRST = 'first'\n\n\n"
              "def kept(profile: ProfileIn) -> CustomerRow:\n"
              "    return CustomerRow(given=profile.first.strip(), family=profile.names()[0].last, nickname=Kind.FIRST,\n"
              "                       org=profile.phones[0].org, birthday=profile.org)\n"})
    sites, _ = repo.census().mapping
    assert [(s.field, s.attribute) for s in sites] == [("birthday", "org")]


def test_the_hops_are_a_measure(repo: Repo) -> None:
    """A copy into a row class, and one out of a value the function says is one, are each a hop of its table, a
    same-name copy included and a row copied into a row once; held to the tree and written again as they move,
    never refused."""
    assert Record.load(repo.root / RECORD).hops == {"customers": 0, "accounts": 0}
    repo.put({**PROFILE_IN, f"{SHOP}/copy.py":
              "from shop.profile_in import ProfileIn\nfrom shop.models import AccountRow, CustomerRow\n\n\n"
              "def kept(profile: ProfileIn) -> CustomerRow:\n    return CustomerRow(org=profile.org)\n\n\n"
              "def back(row: CustomerRow) -> ProfileIn:\n    return ProfileIn(org=row.org, phones=row.nickname)\n\n\n"
              "def again(row: CustomerRow, other: CustomerRow, account: AccountRow) -> None:\n"
              "    row.org = other.org\n    account.name = row.given\n"})
    census = repo.census()
    assert census.hops == {"customers": 5, "accounts": 1}
    verdict = repo.verdict()
    assert {finding for finding, _ in verdict.findings} == {Finding.COUNTED} and not verdict.rises
    assert "COUNTED hops of customers: 0 -> 5 mapping sites" in verdict.said()
    assert "COUNTED hops of accounts: 0 -> 1 mapping sites" in verdict.said()
    assert repo.run("--write") == 0 and repo.verdict().ok


# --- what it cannot see, each held as it is --------------------------------------------------------------------------

def test_unseen_a_dictionary_built_field_by_field(repo: Repo) -> None:
    repo.put({f"{SHOP}/flat.py": "def profile(row: object) -> dict[str, str]:\n"
                                 "    out = {}\n    out['given'] = 'a'\n    out['family'] = 'b'\n"
                                 "    out['org'] = 'c'\n    return out\n"})
    assert standing(repo.verdict()) == []


def test_unseen_a_rename_the_alias_list_does_not_hold(repo: Repo) -> None:
    repo.put({f"{SHOP}/vcard.py": "class VCard:\n    first_name: str\n    last_name: str\n    company: str\n"})
    assert standing(repo.verdict()) == []


def test_unseen_a_shape_nested_in_another(repo: Repo) -> None:
    repo.put({"web/lib/nested.ts":
              "export interface Shown {\n  profile: { given: string; family: string; org: string };\n  at: string;\n}\n"})
    assert standing(repo.verdict()) == []


def test_unseen_a_common_word_is_a_column_wherever_it_is_written(repo: Repo) -> None:
    """Counts too much, not too little: a menu option is an account by its three words."""
    repo.put({f"{SHOP}/menu.py": "class Option:\n    ext_id: str\n    name: str\n    kind: str\n"})
    verdict = repo.verdict()
    assert standing(verdict) == [Finding.ROSE] and "ROSE accounts: 1" in verdict.said()


def test_unseen_mapping_code_of_another_form(repo: Repo) -> None:
    """A positional argument, a value through a method, a nested function's use of its outer function's names (a
    skipped site), a Swift assignment and a qualified Swift type, a TypeScript cast: none is read, so the copies
    they make are not seen."""
    repo.put({**PROFILE_IN,
              f"{SHOP}/copy.py":
                  IMPORTS + "def kept(profile: ProfileIn) -> CustomerRow:\n"
                            "    return CustomerRow(profile.first, family=profile.last.title())\n\n\n"
                            "def outer(row: CustomerRow) -> None:\n    def inner(profile: ProfileIn) -> None:\n"
                            "        row.given = profile.first\n",
              f"{APP}/Ledger.swift":
                  "struct LedgerEntry {\n    var first: String\n    var last: String\n    var org: String\n}\n\n"
                  "func fill(_ entry: inout LedgerEntry, _ customer: Customer) {\n    entry.first = customer.given\n"
                  "    _ = Schemas.LedgerEntry(first: customer.given, last: customer.family, org: customer.org)\n}\n",
              "web/lib/view.ts":
                  "export interface ProfileView {\n  first: string;\n  last: string;\n  org: string;\n}\n\n"
                  "export const view = (row: Row) => ({ first: row.given, last: row.family, org: row.org }) as ProfileView;\n"})
    census = repo.census()
    assert census.mined == () and census.mapping[1] == 1
    assert standing(repo.verdict()) == []
