"""The scorecard of one change on a made-up repository whose head adds a table, a member and list entries, held
exact; each blind spot of the registration reader held as it is filed; and the yardstick over made-up merges.

The made-up repository is a shop: a Python service with its tests, a web app in TypeScript and an app in Swift, and
a `Declared` of its own, as a repository that uses the package would write one.
"""
from __future__ import annotations

import ast
import contextlib
import functools
import io
import pathlib
import subprocess
from collections.abc import Mapping
from enum import StrEnum

import pytest

from regression_linter.changes.files import FileClass, Spread, Touch
from regression_linter.changes.spread import (Cli, Count, Declared, Document, Measure, Measured, Recent, Registration,
                                              ThingKind)
from regression_linter.config import Allowance, Area, Changes, Repository
from regression_linter.config import TestFolders as Folders
from regression_linter.coupling.metrics import (Application, Defined, EditSites, PythonComponent, Surveyed,
                                                SwiftComponent, Tables, TypeScriptComponent)
from regression_linter.readers.languages import Language
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.readers.source_graph import (Checkout, ListingKind, PythonReader, SwiftReader,
                                                    TypeScriptReader)
from regression_linter.settings import COUPLING

SETUP = ("-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
         "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=base")
SHOP = "services/shop/shop"
SHOP_TESTS = "services/shop/tests"
KIT = "app/Sources/ShopKit"
APP = "app/Sources/Shop"
WEB_LIB = "web/lib"
MODELS, SETS = f"{SHOP}/models.py", f"{SHOP}/enums.py"
GENERATED_SWIFT = f"{KIT}/Definitions/Types+Components+Schemas.swift"
GENERATED_TS = f"{WEB_LIB}/api/types.generated.ts"
#: The definitions document a generator writes from the shop's models.
DOCUMENT = "api/openapi.json"
UNOPENED_FILE = f"{WEB_LIB}/words/strings.ts"
GENERATED = (f"{KIT}/Definitions/*.swift", "web/lib/*.generated.ts", "reports/inventory.md", DOCUMENT)


class Part(StrEnum):
    """The made-up shop's components, and its tables."""
    SHOP = "shop"
    WEB = "web"
    APP = "app"
    KIT = "kit"
    SHOP_TABLES = "shop_tables"


SHOP_COMPONENT = PythonComponent(name=Part.SHOP, folders=(SHOP,), import_roots=("services/shop",),
                                 left_out=COUPLING.python_left_out)
APPLICATION = Application(folder=SHOP, import_root="services/shop", sets=SETS,
                          tables=Tables(name=Part.SHOP_TABLES, models=f"{SHOP}/models",
                                        repositories=f"{SHOP}/repositories"))
SURVEYED = Surveyed(
    components=(SHOP_COMPONENT,
                TypeScriptComponent(name=Part.WEB, folders=(WEB_LIB,), app="web"),
                SwiftComponent(name=Part.APP, folders=(APP,)), SwiftComponent(name=Part.KIT, folders=(KIT,))),
    applications=(APPLICATION,), generated=GENERATED,
    unopened=(Allowance(path=UNOPENED_FILE, reason="a file of words, read by people"),),
    tests=(Folders(language=Language.PYTHON, folders=(f"{SHOP_TESTS}/",)),))
CHANGES = Changes(generated=GENERATED,
                  areas=(Area(name="shop", folders=("services/shop/",)), Area(name="web", folders=("web/",)),
                         Area(name="app", folders=("app/",))),
                  roots=("services",), checks=("tools/",), import_roots=("services/shop", "."))


class ShopDeclared(Declared):
    """What one side of the made-up shop declares: its tables and their columns (each annotated name of a table's
    class), its closed sets, and the definitions document's models."""

    def __init__(self, checkout: Checkout) -> None:
        super().__init__(checkout)
        modules = [SETS, MODELS]
        self.texts = checkout.texts([*modules, DOCUMENT])
        python = PythonReader({m: self.texts[m] for m in modules if m in self.texts}, [APPLICATION.import_root])
        self.sites = EditSites(python, SwiftReader({}), TypeScriptReader({}, ""), [APPLICATION])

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
        text = self.texts.get(DOCUMENT)
        if text is None:
            return {}
        schemas = Document.model_validate_json(text).components.schemas
        return {name: tuple(schema.properties) for name, schema in schemas.items() if schema.properties}


class Repo:
    """A throwaway repository: a base commit, and a head commit or a working tree changed from outside."""

    def __init__(self, root: pathlib.Path, files: Mapping[str, str]) -> None:
        self.root = root
        self.git("init", "-q")
        self.base = self.commit("base", files)

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", *SETUP, "-C", str(self.root), *args], capture_output=True, text=True,
                              check=True)
        return done.stdout.strip()

    def put(self, files: Mapping[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")

    def commit(self, message: str, files: Mapping[str, str]) -> str:
        self.put(files)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def measured(self, head: str) -> Measured:
        return Measure(RepoTree(self.root), self.base, head, CHANGES, SURVEYED, ShopDeclared).measured()

    def repository(self) -> Repository:
        return Repository(root=self.root, base="base")

    def run(self, *argv: str) -> tuple[int, str]:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            status = Cli.main(argv, self.repository(), CHANGES, SURVEYED, ShopDeclared)
        return status, said.getvalue()


# ── A made-up change: a table, a member, and the lists each had to join ───────────────────────────────────

BASE: dict[str, str] = {
    MODELS: ("\"\"\"The made-up shop's tables.\"\"\"\nfrom sqlalchemy.orm import DeclarativeBase, Mapped\n\n\n"
             "class ShopTable(DeclarativeBase):\n    pass\n\n\n"
             "class Order(ShopTable):\n    __tablename__ = \"orders\"\n    name: Mapped[str]\n"),
    SETS: ("\"\"\"The made-up shop's closed sets.\"\"\"\nfrom enum import StrEnum\n\n\n"
           "class Carrier(StrEnum):\n    POST = \"post\"\n    COURIER = \"courier\"\n"),
    f"{SHOP}/scope.py": ("\"\"\"What a report reads.\"\"\"\nfrom shop.models import Order\n\n"
                         "READ = (Order,)\n"),
    f"{SHOP}/route.py": ("\"\"\"Where a carrier's parcels go.\"\"\"\nfrom shop.enums import Carrier\n\n\n"
                         "def door(carrier: Carrier) -> str:\n    match carrier:\n"
                         "        case Carrier.POST:\n            return \"box\"\n"
                         "        case Carrier.COURIER:\n            return \"hand\"\n"),
    GENERATED_SWIFT: ("public enum Components {\n    public enum Schemas {\n"
                      "        @frozen public enum Carrier: String, Codable, Hashable, Sendable, CaseIterable {\n"
                      "            case post = \"post\"\n            case courier = \"courier\"\n        }\n    }\n}\n"),
    f"{KIT}/ClosedSets.swift": "public typealias Carrier = Components.Schemas.Carrier\n",
    f"{APP}/Door.swift": ("struct Door {\n    func of(_ p: Carrier) -> String {\n        switch p {\n"
                          "        case .post: return \"box\"\n        case .courier: return \"hand\"\n        }\n    }\n}\n"),
    GENERATED_TS: ("export type components = {\n    schemas: {\n        readonly Carrier: \"post\" | \"courier\";\n"
                   "    };\n};\nexport type Carrier = components['schemas']['Carrier'];\n"),
    f"{WEB_LIB}/door.ts": ("import type { Carrier } from \"./api/types.generated\";\n\n"
                           "export const DOORS: Record<Carrier, string> = {\n  post: \"box\",\n  courier: \"hand\",\n};\n"),
    f"{SHOP_TESTS}/test_tables.py": ("import pathlib\n\nGOLDEN = pathlib.Path(__file__).parent / \"golden\" / "
                                     "\"doors.json\"\nTABLES = {\"orders\"}\n"),
    f"{SHOP_TESTS}/golden/doors.json": "{\"post\": \"box\", \"courier\": \"hand\"}\n",
    "docs/doors.md": "# Doors\n",
    "reports/inventory.md": "# inventory\n",
    "services/shop/notes.json": "{}\n",
}
#: The head: the table `Widget` in the models, the member `Carrier.FAX`, the lists and branches each joined,
#: a new module that makes a widget, the generated files and the golden rewritten, a doc, a report and a note.
HEAD: dict[str, str] = {
    MODELS: BASE[MODELS] + "\n\nclass Widget(ShopTable):\n    __tablename__ = \"widgets\"\n    size: Mapped[int]\n",
    SETS: BASE[SETS] + "    FAX = \"fax\"\n",
    f"{SHOP}/scope.py": BASE[f"{SHOP}/scope.py"].replace("import Order", "import Order, Widget")
                                                .replace("(Order,)", "(Order, Widget)"),
    f"{SHOP}/route.py": BASE[f"{SHOP}/route.py"] + "        case Carrier.FAX:\n            return \"fax\"\n",
    GENERATED_SWIFT: BASE[GENERATED_SWIFT].replace("case courier = \"courier\"\n",
                                                   "case courier = \"courier\"\n            case fax = \"fax\"\n"),
    f"{APP}/Door.swift": BASE[f"{APP}/Door.swift"].replace("return \"hand\"\n",
                                                           "return \"hand\"\n        case .fax: return \"fax\"\n"),
    GENERATED_TS: BASE[GENERATED_TS].replace("\"post\" | \"courier\"", "\"post\" | \"courier\" | \"fax\""),
    f"{WEB_LIB}/door.ts": BASE[f"{WEB_LIB}/door.ts"].replace("courier: \"hand\",\n",
                                                             "courier: \"hand\",\n  fax: \"fax\",\n"),
    f"{SHOP_TESTS}/test_tables.py": BASE[f"{SHOP_TESTS}/test_tables.py"].replace("{\"orders\"}",
                                                                                 "{\"orders\", \"widgets\"}"),
    f"{SHOP}/widgets.py": ("\"\"\"Where widgets are made.\"\"\"\nfrom shop.models import Widget\n\n\n"
                           "def made(size: int) -> Widget:\n    return Widget(size=size)\n"),
    f"{SHOP_TESTS}/golden/doors.json": "{\"post\": \"box\", \"courier\": \"hand\", \"fax\": \"fax\"}\n",
    "docs/doors.md": "# Doors\n\nAnd fax.\n",
    "reports/inventory.md": "# inventory, and the widgets\n",
    "services/shop/notes.json": "{\"fax\": true}\n",
}

#: The scorecard of that change, read line by line: every file in its class; the three things introduced; the
#: table's two files outside its repositories and the member's three sites that must be edited, one a language;
#: and the six registrations, two for the table and four for the member (the golden's new key among them), each
#: where the diff puts it. The note's first key is none: its object was empty at the base.
SCORECARD = f"""change spread: {{base}} → {{head}}

1. HOW FAR IT SPREAD
  source written by hand                       7  (1 added, 6 changed)
  tests                                        1  (1 changed)
  written by a generator                       3  (3 changed)
      {GENERATED_SWIFT}
      reports/inventory.md
      {GENERATED_TS}
  bookkeeping kept by hand                     1  (1 changed)
      {SHOP_TESTS}/golden/doors.json
  docs                                         1  (1 changed)
  data no check names                          1  (1 changed)
  areas, by hand-written source                3  app, shop, web
  areas, by every file                         5  app, docs, reports, shop, web
  languages, by hand-written source            3  python, swift, typescript
  languages, by every file                     3  python, swift, typescript

2. WHAT IT INTRODUCED
  things introduced                            3
    table Widget  ({MODELS})
    member Carrier.FAX  ({SETS})
    module {SHOP}/widgets.py

3. WHAT EACH COST AT THE HEAD
  table Widget: named by 2 files, 2 outside its repositories (1 construction, 1 declaration)
    {SHOP}/scope.py  declaration
    {SHOP}/widgets.py  construction; annotation
  member Carrier.FAX: 3 enumeration sites must be edited (1 python, 1 typescript, 1 swift), 0 to look at; 0 in tests
    {APP}/Door.swift:3  branch (swift), 3 of 3: must edit
    {SHOP}/route.py:6  branch (python), 3 of 3: must edit
    {WEB_LIB}/door.ts:3  table (typescript), 3 of 3: must edit

4. REGISTRATIONS: places edited only because a thing was added
  adding the table Widget cost 2 registrations in 2 files
    {SHOP}/scope.py:4  table READ
    {SHOP_TESTS}/test_tables.py:4  table TABLES
  adding the member Carrier.FAX cost 4 registrations in 4 files
    {APP}/Door.swift:3  branch switch p {{{{
    {SHOP}/route.py:11  branch match carrier in door
    {SHOP_TESTS}/golden/doors.json:1  table $
    {WEB_LIB}/door.ts:3  table export const DOORS: Record<Carrier, string> = {{{{
  adding the module {SHOP}/widgets.py cost 0 registrations in 0 files
  registrations                                6  places, in 6 files

what the registration reader cannot see: regression_linter.changes.spread, its docstring (4)
"""


@pytest.fixture
def change(tmp_path: pathlib.Path) -> tuple[Repo, str]:
    repo = Repo(tmp_path, BASE)
    return repo, repo.commit("head", HEAD)


def test_the_scorecard_of_a_made_up_change_is_held_exact(change: tuple[Repo, str]) -> None:
    repo, head = change
    status, said = repo.run("--base", repo.base, "--head", head, "--history", "0")
    assert status == 0, said
    assert said == SCORECARD.format(base=repo.base[:12], head=head[:12]), said


def test_the_working_tree_is_the_change_when_no_head_is_given(tmp_path: pathlib.Path) -> None:
    """The same change uncommitted: the same registrations, the head named as the working tree."""
    repo = Repo(tmp_path, BASE)
    repo.put(HEAD)
    repo.git("add", "-A")
    status, said = repo.run("--base", repo.base, "--history", "0")
    assert status == 0, said
    assert said.startswith(f"change spread: {repo.base[:12]} → the working tree\n"), said
    assert "  registrations                                6  places, in 6 files\n" in said, said


def test_the_json_holds_what_the_text_says(change: tuple[Repo, str]) -> None:
    repo, head = change
    status, said = repo.run("--base", repo.base, "--head", head, "--history", "0", "--json")
    assert status == 0, said
    assert '"thing": "member Carrier.FAX"' in said and '"kind": "table"' in said, said


def test_a_ref_that_names_no_commit_is_refused(change: tuple[Repo, str]) -> None:
    repo, _ = change
    status, said = repo.run("--base", "no-such-ref", "--history", "0")
    assert status == 2 and "no-such-ref names no commit here" in said, said


def test_breaking_one_list_from_outside_loses_its_registration_and_nothing_else(change: tuple[Repo, str]) -> None:
    """An author who forgot one list: the head is the same change with the test's list of table names as it was.
    The table is still introduced and its other list still found; the one left as it was is no longer counted."""
    repo, head = change
    whole = repo.measured(head)
    forgot = repo.commit("forgot", {f"{SHOP_TESTS}/test_tables.py": BASE[f"{SHOP_TESTS}/test_tables.py"]})
    broken = repo.measured(forgot)
    assert [t.said() for t in broken.introduced] == [t.said() for t in whole.introduced]
    lost = {(r.path, r.thing) for r in whole.registrations} - {(r.path, r.thing) for r in broken.registrations}
    assert lost == {(f"{SHOP_TESTS}/test_tables.py", "table Widget")}, broken.registrations
    assert len(broken.registrations) == len(whole.registrations) - 1


#: The definitions document, as a generator writes it, with one model; and the change that gives it a field and
#: gives a table a column, each joining a list.
OPTIONS = "plugins/options/post.json"
COLUMNS = {
    DOCUMENT: "{\"components\": {\"schemas\": {\"OrderLine\": {\"properties\": {\"text\": {}}}}}}\n",
    f"{SHOP}/kept.py": "KEPT = (\"text\",)\nAUDITED = {\"orders.name\": \"read by the shop\"}\n",
    OPTIONS: "{\n  \"options\": {\n    \"text\": \"full\"\n  },\n  \"labels\": {\n    \"text\": \"plain\"\n  }\n}\n",
}
COLUMNS_HEAD = {
    DOCUMENT: "{\"components\": {\"schemas\": {\"OrderLine\": {\"properties\": {\"text\": {}, \"notes\": {}}}}}}\n",
    MODELS: BASE[MODELS] + "    note: Mapped[str]\n",
    f"{SHOP}/kept.py": "KEPT = (\"text\", \"notes\")\n"
                       "AUDITED = {\"orders.name\": \"read by the shop\", \"orders.note\": \"written by hand\"}\n",
    OPTIONS: "{\n  \"options\": {\n    \"text\": \"full\",\n    \"notes\": \"none\"\n  },\n"
             "  \"labels\": {\n    \"text\": \"plain\",\n    \"notes\": \"not yet\"\n  }\n}\n",
}


def test_a_column_and_a_field_are_introduced_and_each_list_they_joined_found(tmp_path: pathlib.Path) -> None:
    """The field joins a Python list and both objects of a JSON file, each key on its own line; the column joins
    a table keyed by `table.column`."""
    repo = Repo(tmp_path, {**BASE, **COLUMNS})
    measured = repo.measured(repo.commit("head", COLUMNS_HEAD))
    assert [(t.kind, t.name) for t in measured.introduced] == [(ThingKind.COLUMN, "orders.note"),
                                                               (ThingKind.FIELD, "OrderLine.notes")]
    assert {(r.path, r.line, r.place, r.thing) for r in measured.registrations} == {
        (f"{SHOP}/kept.py", 1, "KEPT", "field OrderLine.notes"),
        (f"{SHOP}/kept.py", 2, "AUDITED", "column orders.note"),
        (OPTIONS, 4, "$.options", "field OrderLine.notes"),
        (OPTIONS, 8, "$.labels", "field OrderLine.notes")}


#: Places where the made-up change's member `Carrier.FAX` is written by its value alone: counted only where
#: every entry is one of the set's values, as the enumeration reader attributes a place (`Thing.listed`).
BY_VALUE = {
    f"{SHOP}/by_value.py": ("OWN = (\"post\", \"courier\")\nMIXED = (\"post\", \"courier\", \"other\")\n",
                            "OWN = (\"post\", \"courier\", \"fax\")\nMIXED = (\"post\", \"courier\", \"other\", \"fax\")\n"),
    f"{WEB_LIB}/by_value.ts": ("export const OWN = { post: 1, courier: 2 };\nexport const ROW = { as: 1, courier: 2 };\n",
                               "export const OWN = { post: 1, courier: 2, fax: 3 };\n"
                               "export const ROW = { as: 1, courier: 2, fax: 3 };\n"),
}


def test_a_member_written_by_its_value_alone_counts_only_in_a_place_of_its_set(tmp_path: pathlib.Path) -> None:
    repo = Repo(tmp_path, {**BASE, **{path: base for path, (base, _) in BY_VALUE.items()}})
    measured = repo.measured(repo.commit("head", {**HEAD, **{path: head for path, (_, head) in BY_VALUE.items()}}))
    found = {(r.path, r.place) for r in measured.registrations if r.path in BY_VALUE}
    assert found == {(f"{SHOP}/by_value.py", "OWN"),
                     (f"{WEB_LIB}/by_value.ts", "export const OWN = { post: 1, courier: 2, fax: 3 };")}, found


#: What a made-up file of the shop imports to name the change's table and set.
IMPORTS = "from shop.models import Order, Widget\nfrom shop.enums import Carrier\n\n"
#: Literals that are no list the base held, each a file of its own at its base and its head: a pair that keeps one
#: of its two entries (`Overlap`: more than half), the values of an assignment to as many targets, a type's
#: arguments. Each was once found as a registration, wrongly.
NO_LIST = {
    f"{SHOP}/pair.py": (IMPORTS + "PAIR = (Order, None)\n", IMPORTS + "PAIR = (Widget, None)\n"),
    f"{SHOP}/parallel.py": (IMPORTS + "def f() -> None:\n    a, b, c = Order, None, 1\n",
                            IMPORTS + "def f() -> None:\n    a, b, c = Order, None, 1\n    d, e, g = Widget, None, 1\n"),
    f"{SHOP}/typed.py": (IMPORTS + "ROWS: dict[tuple[str, int, Order], int] = {}\n",
                         IMPORTS + "ROWS: dict[tuple[str, int, Order], int] = {}\n"
                                   "MORE: dict[tuple[str, int, Widget], int] = {}\n"),
}


def test_a_literal_that_is_no_list_the_base_held_is_no_place(tmp_path: pathlib.Path) -> None:
    repo = Repo(tmp_path, {**BASE, **{path: base for path, (base, _) in NO_LIST.items()}})
    measured = repo.measured(repo.commit("head", {**HEAD, **{path: head for path, (_, head) in NO_LIST.items()}}))
    assert [r for r in measured.registrations if r.path in NO_LIST] == []
    assert len(measured.registrations) == 6, measured.registrations


def test_one_entry_naming_two_things_is_one_place() -> None:
    """A field of one name on two models: each cost the entry, and the total counts it once."""
    one = Registration(path=f"{SHOP}/kept.py", line=1, kind=ListingKind.TABLE, place="KEPT",
                       thing="field OrderLine.notes", language=Language.PYTHON)
    measured = Measured(base="b", head="h", spread=Spread(touched=()), introduced=(), unopened=(),
                        registrations=(one, one.model_copy(update={"thing": "field OrderNote.notes"})))
    assert Count.REGISTRATIONS.of(measured) == 1 and len(measured.registrations) == 2
    assert measured.number(Count.REGISTRATIONS) == 1 and measured.number(FileClass.SOURCE) == 0


def test_each_file_class_and_touch_is_found(change: tuple[Repo, str]) -> None:
    repo, head = change
    spread = repo.measured(head).spread
    assert {t.file for t in spread.touched} == set(FileClass)
    assert {t.touch for t in spread.touched} == {Touch.ADDED, Touch.CHANGED}
    gone = repo.commit("gone", {})
    repo.git("rm", "-q", "docs/doors.md")
    repo.git("commit", "-q", "-m", "gone")
    deleted = Measure(RepoTree(repo.root), gone, repo.git("rev-parse", "HEAD"), CHANGES, SURVEYED,
                      ShopDeclared).measured().spread
    assert [(t.path, t.touch, t.file) for t in deleted.touched] == [("docs/doors.md", Touch.DELETED, FileClass.DOCS)]


# ── What the registration reader cannot see ────────────────────────────────────────────────────────────────

#: Each blind spot of `Registrations` (the module's docstring, 4) as a file of its own, its base and its head,
#: in the made-up change above (the table `Widget`, the member `Carrier.FAX`), and the registrations found in
#: it, as (line, kind, thing). Each is filed as the docstring says; were the reader taught one, this turns red
#: and the docstring changes with it.
UNSEEN: dict[str, tuple[str, str, str, frozenset[tuple[int, ListingKind, str]]]] = {
    # A dict whose value names the thing and whose key does not: the key is the entry.
    "dict_value": (f"{SHOP}/u_dict_value.py", IMPORTS + "ROWS = {\"order\": Order}\n",
                   IMPORTS + "ROWS = {\"order\": Order, \"widget\": Widget}\n", frozenset()),
    # A list the change wrote: no place at the base to join.
    "new_list": (f"{SHOP}/u_new_list.py", IMPORTS + "KEPT = 1\n", IMPORTS + "KEPT = 1\nALL = (Order, Widget)\n",
                 frozenset()),
    # A list that was empty at the base.
    "empty_list": (f"{SHOP}/u_empty_list.py", IMPORTS + "NONE: tuple[object, ...] = ()\n",
                   IMPORTS + "NONE: tuple[object, ...] = (Widget,)\n", frozenset()),
    # Names passed as a call's arguments or keywords.
    "call_arguments": (f"{SHOP}/u_call_arguments.py", IMPORTS + "READ = frozenset.union(\"orders\")\n",
                       IMPORTS + "READ = frozenset.union(\"orders\", \"widgets\")\n", frozenset()),
    "call_keywords": (f"{SHOP}/u_call_keywords.py", IMPORTS + "HELD = dict(orders=Order)\n",
                      IMPORTS + "HELD = dict(orders=Order, widgets=Widget)\n", frozenset()),
    # A field a class gains to hold one of each.
    "class_field": (f"{SHOP}/u_class_field.py", IMPORTS + "class Context:\n    orders: Order\n",
                    IMPORTS + "class Context:\n    orders: Order\n    widgets: Widget\n", frozenset()),
    "init_attribute": (f"{SHOP}/u_init_attribute.py",
                       IMPORTS + "class Repos:\n    def __init__(self) -> None:\n        self.orders = Order\n",
                       IMPORTS + "class Repos:\n    def __init__(self) -> None:\n        self.orders = Order\n"
                                 "        self.widgets = Widget\n", frozenset()),
    # A Python `if`/`elif` rung.
    "python_ladder": (f"{SHOP}/u_python_ladder.py",
                      IMPORTS + "def door(p: Carrier) -> str:\n    if p == Carrier.POST:\n        return \"b\"\n"
                                "    elif p == Carrier.COURIER:\n        return \"h\"\n    return \"?\"\n",
                      IMPORTS + "def door(p: Carrier) -> str:\n    if p == Carrier.POST:\n        return \"b\"\n"
                                "    elif p == Carrier.COURIER:\n        return \"h\"\n    elif p == Carrier.FAX:\n"
                                "        return \"f\"\n    return \"?\"\n", frozenset()),
    # An entry that brings another new name with it.
    "second_new_name": (f"{SHOP}/u_second_new_name.py", IMPORTS + "PAIRS = [(Order, \"o\")]\n",
                        IMPORTS + "WHY = \"w\"\nPAIRS = [(Order, \"o\"), (Widget, WHY)]\n", frozenset()),
    # A Swift case written under another name of the set.
    "swift_alias": (f"{APP}/UAlias.swift",
                    "typealias Way = Carrier\nstruct UAlias {\n    func of(_ p: Way) -> Int {\n        switch p {\n"
                    "        case Way.post: return 1\n        case Way.courier: return 2\n        }\n    }\n}\n",
                    "typealias Way = Carrier\nstruct UAlias {\n    func of(_ p: Way) -> Int {\n        switch p {\n"
                    "        case Way.post: return 1\n        case Way.courier: return 2\n        case Way.fax: return 3\n"
                    "        }\n    }\n}\n", frozenset()),
    # Any Swift string: the Swift reader blanks strings.
    "swift_string": (f"{APP}/UString.swift", "let tables = [\"orders\", \"carts\"]\n",
                     "let tables = [\"orders\", \"carts\", \"widgets\"]\n", frozenset()),
    # A data file that is not JSON.
    "data_file": ("services/shop/u_tables.toml", "tables = [\"orders\"]\n",
                  "tables = [\"orders\", \"widgets\"]\n", frozenset()),
    # A JSON list that was empty at the base (a JSON object that was empty is the made-up change's own note).
    "json_empty": ("services/shop/u_empty.json", "{\"tables\": []}\n", "{\"tables\": [\"widgets\"]}\n",
                   frozenset()),
    # A file of `Surveyed.unopened`: listed, never read.
    "unopened": (UNOPENED_FILE, "export const DOORS = { post: \"b\", courier: \"h\" };\n",
                 "export const DOORS = { post: \"b\", courier: \"h\", fax: \"f\" };\n", frozenset()),
    # Matched by its name as written: another `Widget`, written into a list by the same change, is taken for it.
    "same_name": (f"{SHOP}/u_same_name.py", "class Widget:\n    pass\n\n\nKNOWN = (int,)\n",
                  "class Widget:\n    pass\n\n\nKNOWN = (int, Widget)\n",
                  frozenset({(5, ListingKind.TABLE, "table Widget")})),
}


def test_what_the_registration_reader_cannot_see_is_filed_as_its_docstring_says(tmp_path: pathlib.Path) -> None:
    repo = Repo(tmp_path, {**BASE, **{path: base for path, base, _, _ in UNSEEN.values()}})
    head = repo.commit("head", {**HEAD, **{path: after for path, _, after, _ in UNSEEN.values()}})
    measured = repo.measured(head)
    filed = {case: frozenset((r.line, r.kind, r.thing) for r in measured.registrations if r.path == path)
             for case, (path, _, _, _) in UNSEEN.items()}
    assert filed == {case: expected for case, (_, _, _, expected) in UNSEEN.items()}
    assert measured.unopened == (UNSEEN["unopened"][0],)
    # The made-up change's own six are still found beside them: the blind spots hide nothing else.
    assert len(measured.registrations) == 6 + 1, measured.registrations


# ── The yardstick ──────────────────────────────────────────────────────────────────────────────────────────

def test_the_yardstick_counts_merges_that_change_code_and_takes_their_medians(tmp_path: pathlib.Path) -> None:
    """Three branches merged into the base: one adds the table and its two lists, one changes a doc only (no
    code: not counted), one changes one source file. The two counted give the medians."""
    repo = Repo(tmp_path, BASE)
    branches = {"table": {k: HEAD[k] for k in (MODELS, f"{SHOP}/scope.py", f"{SHOP_TESTS}/test_tables.py")},
                "doc": {"docs/doors.md": "# Doors, again\n"},
                "route": {f"{SHOP}/route.py": BASE[f"{SHOP}/route.py"] + "\n\nKNOWN = 1\n"}}
    for branch, files in branches.items():
        repo.git("checkout", "-q", "-b", branch, "base")
        repo.commit(branch, files)
        repo.git("checkout", "-q", "base")
        repo.git("merge", "-q", "--no-ff", "-m", f"merge {branch}", branch)
    stick = Recent(repo.repository(), CHANGES, SURVEYED, ShopDeclared).yardstick(10, workers=1)
    assert (stick.read, stick.counted) == (3, 2), stick
    assert stick.values[Count.REGISTRATIONS] == (0, 2) and stick.median(Count.REGISTRATIONS) == 1
    assert stick.values[FileClass.SOURCE] == (1, 2) and stick.values[FileClass.TEST] == (0, 1)
    assert stick.at_or_below(Count.REGISTRATIONS, 0) == 0.5
