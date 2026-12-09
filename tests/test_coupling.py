"""The coupling gate on made-up trees in throwaway repositories, each broken from outside (the change an author
would really make, in the working tree) and restored, and the stored record's check.

The made-up repository is a shop: two Python services (`shop`, `billing`), its tools, a web app in TypeScript, and an
app in Swift with a library of its own, described once below as a repository that uses the package would describe
itself in its settings.
"""
from __future__ import annotations

import pathlib
import subprocess
from collections.abc import Mapping
from enum import StrEnum

import pytest

from regression_linter.config import Allowance, Repository
from regression_linter.config import TestFolders as Folders
from regression_linter.quality.coupling_metrics import (Application, Boundary, Cli, Cost, PythonComponent, Survey,
                                                        Surveyed, SwiftComponent, Tables, TableSites,
                                                        TypeScriptComponent, UseKind)
from regression_linter.quality.floor_record import Keeping
from regression_linter.readers.languages import Language
from regression_linter.readers.repo_tree import RepoTree
from regression_linter.readers.source_graph import CatchAll, Checkout, ListingKind
from regression_linter.settings import PYTHON

SETUP = ("-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
         "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=base")
SHOP = "services/shop/shop"
BILLING = "services/billing/billing"
KIT = "app/Sources/ShopKit"
APP = "app/Sources/Shop"
WEB_LIB = "web/lib"


class ComponentName(StrEnum):
    SHOP = "shop"
    BILLING = "billing"
    TOOLS = "tools"
    WEB = "web"
    APP = "app"
    APP_KIT = "app_kit"


class BoundaryName(StrEnum):
    BILLING_TO_SHOP = "billing_to_shop"
    SHOP_TO_BILLING = "shop_to_billing"


class TablesName(StrEnum):
    SHOP = "shop_tables"
    BILLING = "billing_tables"


SHOP_COMPONENT = PythonComponent(name=ComponentName.SHOP, folders=(SHOP,), import_roots=("services/shop",),
                                 left_out=PYTHON.component_left_out)
BILLING_COMPONENT = PythonComponent(name=ComponentName.BILLING, folders=(BILLING,), import_roots=("services/billing",),
                                    left_out=PYTHON.component_left_out)
GENERATED_SWIFT = f"{KIT}/Definitions/Types+Components+Schemas.swift"
GENERATED_TS = f"{WEB_LIB}/api/types.generated.ts"
GENERATED_PYTHON = f"{SHOP}/listed.py"
#: The one file the enumeration reader does not open past its import lines, and a file beside it.
UNOPENED_FILE = f"{WEB_LIB}/words/strings.ts"
BESIDE = f"{WEB_LIB}/words/strings_beside.ts"
SURVEYED = Surveyed(
    components=(SHOP_COMPONENT, BILLING_COMPONENT,
                PythonComponent(name=ComponentName.TOOLS, folders=("tools",), import_roots=("tools", "."),
                                left_out=PYTHON.component_left_out),
                TypeScriptComponent(name=ComponentName.WEB, folders=(WEB_LIB, "web/components", "web/app"), app="web",
                                    left_out=("*.test.ts", "*.test.tsx", "*.d.ts")),
                SwiftComponent(name=ComponentName.APP, folders=(APP,)),
                SwiftComponent(name=ComponentName.APP_KIT, folders=(KIT,))),
    boundaries=(Boundary(name=BoundaryName.BILLING_TO_SHOP, importer=BILLING_COMPONENT, imported=SHOP_COMPONENT),
                Boundary(name=BoundaryName.SHOP_TO_BILLING, importer=SHOP_COMPONENT, imported=BILLING_COMPONENT)),
    applications=(
        Application(folder=SHOP, import_root="services/shop", sets=f"{SHOP}/enums.py",
                    tables=Tables(name=TablesName.SHOP, models=f"{SHOP}/models", repositories=f"{SHOP}/repositories")),
        Application(folder=BILLING, import_root="services/billing", sets=f"{BILLING}/domains.py",
                    tables=Tables(name=TablesName.BILLING, models=f"{BILLING}/models",
                                  repositories=f"{BILLING}/repositories"))),
    generated=(f"{KIT}/Definitions/*.swift", "web/lib/*.generated.ts", GENERATED_PYTHON),
    unopened=(Allowance(path=UNOPENED_FILE, reason="a file of words, read by people"),),
    tests=(Folders(language=Language.PYTHON, folders=("services/shop/tests/", f"{BILLING}/tests/", "tools/lint/tests/")),
           Folders(language=Language.TYPESCRIPT, folders=(f"{WEB_LIB}/",)),
           Folders(language=Language.SWIFT, folders=("app/tests/",))),
)
RECORD, SCHEMA = "tools/floors/coupling.json", "tools/floors/coupling.schema.json"
KEEPING = Keeping(record=RECORD, lock_in="python -m tools.coupling --write",
                  instead="take the new dependency out", fallen="the record fell: {command}")


def imports(*modules: str) -> str:
    """A Python module's text that imports each of `modules` (dotted, under an import root)."""
    return "".join(f"import {m}\n" for m in modules)


def shop(name: str, *deps: str) -> tuple[str, str]:
    """One of the made-up shop's files, importing the others named."""
    return f"{SHOP}/{name}.py", imports(*(f"shop.{d}" for d in deps))


#: A hub that reaches four files, a leaf of one of them and its user, and two files alone.
BASE = dict([shop("a"), shop("b"), shop("c"), shop("d"), shop("hub", "a", "b", "c", "d"),
             shop("leaf", "a"), shop("user", "leaf"), shop("lone1"), shop("lone2")])


class Tree:
    """A throwaway repository of made-up components; its working tree is the change."""

    def __init__(self, root: pathlib.Path, files: Mapping[str, str]) -> None:
        self.root = root
        self.git("init", "-q")
        self.put(files)
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", *SETUP, "-C", str(self.root), *args], capture_output=True, text=True,
                              check=True)
        return done.stdout.strip()

    def put(self, files: Mapping[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")
        self.git("add", "-A")

    def drop(self, *paths: str) -> None:
        for path in paths:
            (self.root / path).unlink()
        self.git("add", "-A")

    def restore(self) -> None:
        """The working tree back to the base, as an author who dropped the change."""
        self.git("reset", "-q", "--hard", self.base)

    def run(self, *argv: str) -> tuple[int, str]:
        """The command line, as a repository's own tool runs it: it writes what it is handed, and prints."""
        answer = Cli.main(argv, Repository(root=self.root, base="base"), SURVEYED, KEEPING, SCHEMA)
        for written in answer.writes:
            (self.root / written.path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / written.path).write_text(written.text, encoding="utf-8")
        return answer.code, answer.said + "\n"

    def gate(self) -> tuple[int, str]:
        return self.run("--base", self.base)

    def survey(self) -> Survey:
        return Survey(Checkout(RepoTree(self.root)), SURVEYED)


def unchanged(tree: Tree) -> None:
    """Restored, the change is gone and the gate says so."""
    tree.restore()
    status, said = tree.gate()
    assert status == 0 and "no number moved" in said, said


def test_deleting_files_with_no_dependency_added_passes(tmp_path: pathlib.Path) -> None:
    """Deleting files raises propagation cost, an average over the files there are, with no dependency added.
    Reach among the files on both sides does not move."""
    tree = Tree(tmp_path, BASE)
    tree.drop(f"{SHOP}/user.py", f"{SHOP}/lone1.py", f"{SHOP}/lone2.py")
    status, said = tree.gate()
    assert "propagation cost: 0.1975 → 0.3056 (+0.1081, +54.7%) — worse, reported only" in said, said
    assert "reach among" not in said and "FAILS" not in said, said
    assert status == 0 and "✓ coupling gate passes" in said, said
    unchanged(tree)


def test_a_new_leaf_file_passes(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, BASE)
    tree.put(dict([shop("new", "hub", "leaf")]))
    status, said = tree.gate()
    assert "files: 9 → 10 (+1, +11.1%) — moved" in said, said
    assert "reach among" not in said and "FAILS" not in said, said
    assert status == 0, said
    unchanged(tree)


def test_a_new_dependency_on_a_hub_fails_and_is_named(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, BASE)
    tree.put(dict([shop("leaf", "a", "hub")]))
    status, said = tree.gate()
    assert status == 1, said
    assert "reach among the files on both sides: 7 → 15 (+8, +114.3%) — FAILS (it may grow 2%)" in said, said
    assert "dependencies the change added (1):" in said, said
    assert f"    {SHOP}/leaf.py → {SHOP}/hub.py\n" in said, said
    assert "✗ coupling gate FAILS: shop reach among the files on both sides" in said, said
    unchanged(tree)


def test_a_new_cycle_fails_and_names_its_files(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, BASE)
    tree.put(dict([shop("a", "leaf")]))
    status, said = tree.gate()
    assert status == 1, said
    assert "files in a cycle: 0 → 2 (+2) — FAILS" in said, said
    assert "largest cycle group: 0 → 2 (+2) — FAILS" in said, said
    assert f"    {SHOP}/a.py → {SHOP}/leaf.py (inside a cycle group)\n" in said, said
    assert f"files that joined a new cycle group of 2 (2):\n    {SHOP}/a.py\n    {SHOP}/leaf.py\n" in said, said
    unchanged(tree)


def test_a_cycle_that_grows_names_the_file_that_joined_it(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**BASE, **dict([shop("a", "leaf")])})
    tree.put(dict([shop("a", "leaf", "user"), shop("user", "leaf", "a")]))
    status, said = tree.gate()
    assert status == 1 and "largest cycle group: 2 → 3 (+1, +50.0%) — FAILS" in said, said
    assert f"files that joined a cycle group of 2, now 3 (1):\n    {SHOP}/user.py\n" in said, said
    unchanged(tree)


def test_removing_a_cycle_passes_with_the_reward_line(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**BASE, **dict([shop("a", "leaf")])})
    tree.put(dict([shop("a")]))
    status, said = tree.gate()
    assert status == 0, said
    assert "files in a cycle: 2 → 0 (-2, -100.0%) — better" in said, said
    assert "✓ coupling gate passes" in said, said
    assert "  better: shop reach among the files on both sides fell by 2 (-2, -22.2%); " \
           "shop files in a cycle fell by 2 (-2, -100.0%); shop largest cycle group fell by 2 (-2, -100.0%)" \
           in said, said
    unchanged(tree)


def test_an_import_across_a_boundary_fails_and_is_named(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**BASE, f"{BILLING}/app.py": imports("shop.hub"),
                           f"{BILLING}/repo.py": imports("billing.app")})
    tree.put({f"{SHOP}/leaf.py": imports("shop.a", "billing.repo")})
    status, said = tree.gate()
    assert status == 1, said
    assert "boundary shop_to_billing:\n  imports across it: 0 → 1 (+1) — FAILS" in said, said
    assert f"    {SHOP}/leaf.py → {BILLING}/repo.py\n" in said, said
    unchanged(tree)


def test_a_component_absent_at_the_base_is_skipped(tmp_path: pathlib.Path) -> None:
    """Billing arrives with a cycle in it; with nothing to compare it with, it is skipped and said."""
    tree = Tree(tmp_path, BASE)
    tree.put({f"{BILLING}/x.py": imports("billing.y"), f"{BILLING}/y.py": imports("billing.x")})
    status, said = tree.gate()
    assert status == 0, said
    assert "billing: skipped, absent at the base" in said and "FAILS" not in said, said
    unchanged(tree)


def test_a_call_to_a_file_scope_function_that_closes_a_loop_fails(tmp_path: pathlib.Path) -> None:
    """In Swift a call to another file's function is a dependency as a named type is: a call that
    closes a loop is a new cycle. Every run says what the Swift reader left out rather than guess."""
    tree = Tree(tmp_path, {**BASE, f"{APP}/Scoped.swift": "func scopedValue() -> String {\n    Panel.title\n}\n",
                           f"{APP}/Panel.swift": "struct Panel {\n    static let title = \"t\"\n}\n"})
    tree.put({f"{APP}/Panel.swift": "struct Panel {\n    static let title = \"t\"\n    let shown = scopedValue()\n}\n"})
    status, said = tree.gate()
    assert status == 1 and "app:\n" in said and "files in a cycle: 0 → 2 (+2) — FAILS" in said, said
    assert f"    {APP}/Panel.swift → {APP}/Scoped.swift (inside a cycle group)\n" in said, said
    assert "references left out as ambiguous, not guessed: app 0\n" in said, said
    unchanged(tree)


def test_a_stale_stored_file_fails_the_check(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**BASE, "tools/floors/x.py": ""})
    assert tree.run("--write")[0] == 0
    status, said = tree.run("--check")
    assert status == 0 and "are what the tree makes" in said, said
    tree.put(dict([shop("leaf", "a", "hub")]))
    status, said = tree.run("--check")
    assert status == 1, said
    assert f"STALE {RECORD}" in said and f"STALE {SCHEMA}" not in said, said
    assert said.strip().endswith(f"rewrite with: {KEEPING.lock_in}"), said
    tree.put(dict([shop("leaf", "a")]))
    status, said = tree.run("--check")
    assert status == 0, said


def test_write_hands_both_files_back_and_writes_nothing(tmp_path: pathlib.Path) -> None:
    """The caller writes: the gate hands back the record and its schema, whose `$id` is its file's name."""
    tree = Tree(tmp_path, BASE)
    answer = Cli.main(["--write"], Repository(root=tree.root, base="base"), SURVEYED, KEEPING, SCHEMA)
    assert [written.path for written in answer.writes] == [RECORD, SCHEMA]
    assert not (tree.root / RECORD).exists() and not (tree.root / SCHEMA).exists()
    assert '"$id": "coupling.schema.json"' in answer.writes[1].text
    assert '"propertyNames": {\n        "$ref": "#/$defs/ComponentName"' in answer.writes[1].text


def test_a_component_whose_reader_reads_nothing_is_an_error(tmp_path: pathlib.Path) -> None:
    """A folder that holds files of which the reader reads none is refused, never measured as zero."""
    tree = Tree(tmp_path, {**BASE, RECORD: "{}\n"})
    status, said = tree.run("--check")
    assert status == 2 and "tools: tools hold files, and none of them is a python source" in said, said


def test_a_commit_and_its_clean_working_tree_measure_the_same(tmp_path: pathlib.Path) -> None:
    """The numbers are a function of the files alone: read from git or from the disk, the same."""
    tree = Tree(tmp_path, {**BASE, f"{BILLING}/app.py": imports("shop.hub")})
    at_commit = Survey(Checkout(RepoTree(tree.root), tree.base), SURVEYED).document()
    on_disk = tree.survey().document()
    assert at_commit == on_disk and set(on_disk.components) == {ComponentName.SHOP, ComponentName.BILLING}
    assert on_disk.components[ComponentName.SHOP].files == len(BASE)


def test_the_record_s_model_is_over_the_repository_s_own_sets_of_names() -> None:
    """Each kind's names are read from what the gate is given; a kind with none is any set's."""
    defined = SURVEYED.record().model_json_schema()["$defs"]
    assert {"ComponentName", "BoundaryName", "TablesName"} <= set(defined)
    assert defined["BoundaryName"]["enum"] == [member.value for member in BoundaryName]
    assert Surveyed.named([]) is StrEnum
    with pytest.raises(ValueError, match="2 sets"):
        Surveyed.named([ComponentName.SHOP, BoundaryName.SHOP_TO_BILLING])


#: A made-up shop with two tables, read through its repositories and once from outside them, and one
#: closed set, each named in its own module too (which is no site); a web file and an app file
#: that name neither.
EDIT = {
    f"{SHOP}/models.py": ("from sqlalchemy.orm import DeclarativeBase\n\n\nclass Base(DeclarativeBase):\n    pass\n\n\n"
                          "class Item(Base):\n    __tablename__ = \"items\"\n\n\n"
                          "class Order(Base):\n    __tablename__ = \"orders\"\n\n\nBOTH = (Item, Order)\n"),
    f"{SHOP}/enums.py": ("from enum import StrEnum\n\n\nclass Carrier(StrEnum):\n"
                         "    POST = \"post\"\n    COURIER = \"courier\"\n\n\nFIRST = Carrier.POST\n"),
    f"{SHOP}/repositories/__init__.py": "",
    f"{SHOP}/repositories/stock.py": ("from shop.models import Order, Item\n\n"
                                      "READ = (Order, Item)\n"),
    f"{SHOP}/store.py": ("from shop import models\nfrom shop.enums import Carrier\n\n"
                         "WRITES = models.Item\nFROM = Carrier.POST\n"),
    f"{SHOP}/notes.py": "from shop import models\n\nUSED = models\n",
    f"{KIT}/Other.swift": "public struct Other {}\n",
    f"{WEB_LIB}/x.ts": "export const x = 1;\n",
}


#: The file an author adds outside the shop's repositories, by what it does with `Order`.
OUTSIDE = f"{SHOP}/fulfilment.py"
#: A file that builds a statement on `Order` (and imports it as the shop's files do).
STATEMENT = ("from sqlalchemy import select\n\nfrom shop.models import Order\n\n\n"
             "def open_orders() -> object:\n    return select(Order).where(Order.status == \"open\")\n")
#: Files that name `Order` and build no statement on it.
NO_STATEMENT = {
    UseKind.ANNOTATION: "from shop.models import Order\n\n\ndef title(row: Order) -> str:\n"
                        "    return row.name\n",
    UseKind.CONSTRUCTION: "from shop.models import Order\n\n\ndef made() -> object:\n"
                          "    return Order(name=\"x\")\n",
    UseKind.DECLARATION: "from shop.models import Order\n\nKEPT = Order\n",
}


def test_a_new_statement_on_a_table_outside_its_repositories_fails_and_is_named(tmp_path: pathlib.Path) -> None:
    """A statement on a table is built in its repository: a file outside them that builds one fails."""
    tree = Tree(tmp_path, EDIT)
    tree.put({OUTSIDE: STATEMENT})
    status, said = tree.gate()
    assert status == 1, said
    assert "shop_tables:\n  pairs outside the repositories that build a statement, over the tables on both sides: " \
           "0 → 1 (+1) — FAILS\n" in said, said
    assert "  (table, file) pairs outside the repositories, over the tables on both sides: 1 → 2 (+1, +100.0%) " \
           "— worse, reported only\n" in said, said
    assert f"  statements outside the repositories the change added (1):\n    Order in {OUTSIDE} (statement at 7)\n" \
           in said, said
    assert f"  edit sites the change added (1):\n    Order in {OUTSIDE} (outside its repositories: statement at 7)\n" \
           in said, said
    assert "✗ coupling gate FAILS: shop_tables pairs outside the repositories that build a statement, over the " \
           "tables on both sides (+1)" in said, said
    unchanged(tree)


@pytest.mark.parametrize("kind", list(NO_STATEMENT))
def test_a_new_annotation_row_or_declaration_outside_the_repositories_is_reported_never_failed(
        tmp_path: pathlib.Path, kind: UseKind) -> None:
    """An annotation on a row a repository handed back is correct code, and where rows are made or a
    class is held as data is no rule of the gate: each is reported and named, and fails nothing."""
    tree = Tree(tmp_path, EDIT)
    tree.put({OUTSIDE: NO_STATEMENT[kind]})
    status, said = tree.gate()
    assert status == 0 and "FAILS" not in said and "statements outside" not in said, said
    assert "  (table, file) pairs outside the repositories, over the tables on both sides: 1 → 2 (+1, +100.0%) " \
           "— worse, reported only\n" in said, said
    assert f"  edit sites the change added (1):\n    Order in {OUTSIDE} (outside its repositories: {kind})\n" \
           in said, said
    unchanged(tree)


def test_a_file_that_names_a_table_and_starts_building_a_statement_on_it_fails(tmp_path: pathlib.Path) -> None:
    """No site is added: the store already holds `Item` as data, and now queries it as well."""
    tree = Tree(tmp_path, EDIT)
    tree.put({f"{SHOP}/store.py": "import sqlalchemy as sa\n\n" + EDIT[f"{SHOP}/store.py"]
              + "LATEST = sa.select(models.Item).limit(1)\n"})
    status, said = tree.gate()
    assert status == 1, said
    assert "  pairs outside the repositories that build a statement, over the tables on both sides: 0 → 1 (+1) " \
           "— FAILS\n" in said, said
    assert f"  statements outside the repositories the change added (1):\n    Item in {SHOP}/store.py " \
           f"(statement at 8; declaration)\n" in said, said
    assert "edit sites the change" not in said, said
    unchanged(tree)


def test_moving_a_statement_into_the_repository_is_rewarded(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**EDIT, OUTSIDE: STATEMENT})
    tree.put({OUTSIDE: NO_STATEMENT[UseKind.ANNOTATION],
              f"{SHOP}/repositories/orders.py": STATEMENT})
    status, said = tree.gate()
    assert status == 0, said
    assert "  pairs outside the repositories that build a statement, over the tables on both sides: 1 → 0 " \
           "(-1, -100.0%) — better\n" in said, said
    assert f"  statements outside the repositories the change removed (1):\n    Order in {OUTSIDE} (statement at 7)\n" \
           in said, said
    assert f"  edit sites the change added (1):\n    Order in {SHOP}/repositories/orders.py\n" in said, said
    assert "  better: shop_tables pairs outside the repositories that build a statement, over the tables on both " \
           "sides fell by 1 (-1, -100.0%)" in said, said
    unchanged(tree)


def test_moving_a_declaration_into_the_repository_is_reported_as_better(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, EDIT)
    tree.put({f"{SHOP}/store.py": "from shop.enums import Carrier\n\nFROM = Carrier.POST\n",
              f"{SHOP}/repositories/items.py": "from shop.models import Item\n\nWRITES = Item\n"})
    status, said = tree.gate()
    assert status == 0, said
    assert "  (table, file) pairs outside the repositories, over the tables on both sides: 1 → 0 (-1, -100.0%) " \
           "— better, reported only\n" in said, said
    assert f"  edit sites the change added (1):\n    Item in {SHOP}/repositories/items.py\n" in said, said
    assert f"  edit sites the change removed (1):\n    Item in {SHOP}/store.py (outside its repositories: " \
           f"declaration)\n" in said, said
    unchanged(tree)


def test_a_name_in_a_comment_or_a_string_is_no_site(tmp_path: pathlib.Path) -> None:
    """In each language; then the same name in code, to show the check sees a site when there is one."""
    tree = Tree(tmp_path, EDIT)
    tree.put({f"{SHOP}/notes.py": "from shop import models\n\n# models.Order, read in its repository\n"
                                  "USED = models\nSAID = \"Order\"\n",
              f"{KIT}/Other.swift": "// Carrier is the shop's\npublic struct Other { let said = \"Carrier\" }\n",
              f"{WEB_LIB}/x.ts": "// Carrier is the shop's\nexport const x = \"Carrier\";\n"})
    status, said = tree.gate()
    assert status == 0, said
    assert "shop_tables" not in said and "closed_sets" not in said and "edit sites" not in said, said
    tree.put({f"{SHOP}/notes.py": "from shop import models\n\nUSED = models.Order\n"})
    status, said = tree.gate()
    assert status == 0 and f"    Order in {SHOP}/notes.py (outside its repositories: declaration)\n" in said, said
    unchanged(tree)


def test_a_set_named_in_python_and_swift_counts_as_two_languages(tmp_path: pathlib.Path) -> None:
    """The app names the set by an alias of the generated type, and a file names the alias."""
    tree = Tree(tmp_path, EDIT)
    tree.put({f"{KIT}/ClosedSets.swift": "public typealias Carrier = Components.Schemas.Carrier\n",
              f"{KIT}/Panel.swift": "public struct Panel { let carrier: Carrier }\n"})
    status, said = tree.gate()
    assert status == 0, said
    assert "  sets named in more than one language: 0 → 1 (+1) — worse, reported only\n" in said, said
    assert f"  edit sites the change added (2):\n    Carrier in {KIT}/ClosedSets.swift\n" \
           f"    Carrier in {KIT}/Panel.swift\n" in said, said
    unchanged(tree)


def test_typescript_names_a_set_through_the_generated_file_never_by_a_name_alone(tmp_path: pathlib.Path) -> None:
    """An import of the generated declaration is a site and the generated file is not; a declaration
    that shares the set's name and lists other members is another thing, in TypeScript and Swift. The
    generated declaration is openapi-typescript's type of the set, `components['schemas']['Carrier']`,
    and the list of its members beside it."""
    tree = Tree(tmp_path, {**EDIT, GENERATED_TS: "export type components = {\n    schemas: {\n"
                                                 "        readonly Carrier: \"post\" | \"courier\";\n    };\n};\n"
                                                 "export type Carrier = components['schemas']['Carrier'];\n"
                                                 "export const Carrier = [\"post\",\"courier\"] as const;\n"})
    tree.put({f"{WEB_LIB}/picture.ts": "export type Carrier = \"van\" | \"bike\";\n",
              f"{KIT}/Picture.swift": "public enum Carrier: String { case van, bike }\n"})
    status, said = tree.gate()
    assert status == 0 and "closed_sets" not in said, said
    tree.put({f"{WEB_LIB}/sources.ts": "import type { Carrier } from \"./api/types.generated\";\n\n"
                                       "export const first: Carrier = \"post\";\n"})
    status, said = tree.gate()
    assert f"  edit sites the change added (1):\n    Carrier in {WEB_LIB}/sources.ts\n" in said, said
    assert "  sets named in more than one language: 0 → 1 (+1) — worse, reported only\n" in said, said
    unchanged(tree)


def test_a_new_table_whose_one_outside_site_is_where_it_is_wired_passes(tmp_path: pathlib.Path) -> None:
    """A table the change adds is absent at the base: its sites are its first, named and reported,
    even one outside the repositories that builds a statement on it."""
    tree = Tree(tmp_path, EDIT)
    invoice = "\n\nclass Invoice(Base):\n    __tablename__ = \"invoices\"\n"
    tree.put({f"{SHOP}/models.py": EDIT[f"{SHOP}/models.py"] + invoice,
              f"{SHOP}/store.py": "from sqlalchemy import insert\n\n" + EDIT[f"{SHOP}/store.py"]
                                  + "INVOICES = insert(models.Invoice)\n",
              f"{SHOP}/repositories/stock.py": "from shop.models import Invoice, Order, Item\n\n"
                                               "READ = (Invoice, Order, Item)\n"})
    status, said = tree.gate()
    assert status == 0 and "FAILS" not in said and "statements outside" not in said, said
    assert "  (table, file) pairs outside the repositories: 1 → 2 (+1, +100.0%) — worse, reported only\n" \
           in said, said
    assert "  pairs outside the repositories that build a statement: 0 → 1 (+1) — worse, reported only\n" \
           in said, said
    assert f"    Invoice in {SHOP}/store.py (outside its repositories, a table on one side only: statement at 8)\n" \
           in said, said
    assert "over the tables on both sides" not in said, said
    unchanged(tree)


def test_the_sites_report_names_each_table_and_set_with_its_files(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, EDIT)
    status, said = tree.run("--sites")
    assert status == 0, said
    assert f"  Item (shop_tables): 2 files, 1 outside its repositories\n    {SHOP}/store.py  (declaration)\n" \
           f"    {SHOP}/repositories/stock.py  (repositories: declaration)\n" in said, said
    assert f"  Carrier ({SHOP}/enums.py; python): 1 files\n    {SHOP}/store.py  (python)\n" in said, said


def test_the_sites_report_on_one_name_shows_only_it(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**EDIT, OUTSIDE: STATEMENT})
    status, said = tree.run("--sites", "Order")
    assert status == 0, said
    assert said == (f"  Order (shop_tables): 2 files, 1 outside its repositories\n    {OUTSIDE}  (statement at 7)\n"
                    f"    {SHOP}/repositories/stock.py  (repositories: declaration)\n"), said
    status, said = tree.run("--sites", "Carrier")
    assert status == 0 and said.startswith(f"  Carrier ({SHOP}/enums.py; python): 1 files\n"), said
    status, said = tree.run("--sites", "Invoice")
    assert status == 2 and said == "✗ coupling: no table or closed set is named Invoice\n", said


#: How a made-up file outside the repositories takes the shop's tables, as the shop's files do.
TAKES = "from shop.models import Order, Item\n"
STATEMENTS, ROWS = frozenset({UseKind.STATEMENT}), frozenset({UseKind.CONSTRUCTION})
DATA, TYPES = frozenset({UseKind.DECLARATION}), frozenset({UseKind.ANNOTATION})
#: One file outside the repositories for each way a file uses a table's class, and the kinds its uses
#: of `Order` are filed under.
USES: dict[str, tuple[str, frozenset[UseKind]]] = {
    "column": (TAKES + "OPEN = Order.status\n", STATEMENTS),
    "column_of_a_column": (TAKES + "KEY = Order.status.key\n", STATEMENTS),
    "select": ("from sqlalchemy import select\n" + TAKES + "QUERY = select(Order)\n", STATEMENTS),
    "package_alias": ("import sqlalchemy as sa\nfrom shop import models\n\n"
                      "QUERY = sa.delete(models.Order)\n", STATEMENTS),
    "dialect": ("from sqlalchemy.dialects.postgresql import insert as upsert\n" + TAKES
                + "ROWS = upsert(Order).values(name=\"x\")\n", STATEMENTS),
    "keyword": ("from sqlalchemy.orm import aliased\n" + TAKES + "OTHER = aliased(element=Order)\n", STATEMENTS),
    "method_of_a_statement": ("from sqlalchemy import select\n" + TAKES
                              + "QUERY = select(Item.id).where(Item.id > 0).join(Order)\n", STATEMENTS),
    "constructed": (TAKES + "ROW = Order(name=\"x\")\n", ROWS),
    "constructed_through_the_module": ("from shop import models\n\nROW = models.Order(name=\"x\")\n",
                                       ROWS),
    "tuple": (TAKES + "READS = (Order, Item)\n", DATA),
    "dict_key": (TAKES + "WHY = {Order: \"kept\"}\n", DATA),
    "our_function": ("from shop.scope import reads\n" + TAKES + "reads(Order)\n", DATA),
    "class_attribute": (TAKES + "\n\nclass Step:\n    table = Order\n", DATA),
    "returned": (TAKES + "\n\ndef table() -> type:\n    return Order\n", DATA),
    "parameter": (TAKES + "\n\ndef name(row: Order) -> str:\n    return row.name\n", TYPES),
    "return_or_none": (TAKES + "\n\ndef first() -> Order | None:\n    return None\n", TYPES),
    "variable": (TAKES + "ROWS: list[Order] = []\n", TYPES),
    "callable": ("from collections.abc import Callable\n" + TAKES + "Named = Callable[[Order], str]\n", TYPES),
    "generic_base": ("from shop.store import Rows\n" + TAKES
                     + "\n\nclass OrderRows(Rows[str, Order]):\n    pass\n", TYPES),
    "type_var": ("from typing import TypeVar\n" + TAKES + "R = TypeVar(\"R\", Order, Item)\n", TYPES),
    "type_var_bound": ("import typing\n" + TAKES + "R = typing.TypeVar(\"R\", bound=Order)\n", TYPES),
    "cast": ("from typing import cast\n" + TAKES + "ROW = cast(Order, None)\n", TYPES),
    "only_while_type_checking": ("from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    " + TAKES
                                 + "\n\ndef name(row: Order) -> str:\n    return row.name\n", TYPES),
    "two_kinds": (TAKES + "\n\ndef made() -> Order:\n    return Order(name=\"x\")\n", ROWS | TYPES),
}
#: What the reader cannot see (`TableUses`), each as it is filed: a statement it misses, a lookup it
#: reads as a type, and the attribute rule's over-count.
UNSEEN: dict[str, tuple[str, frozenset[UseKind]]] = {
    "receiver_of_unknown_type": (TAKES + "\n\nasync def held(session: object) -> object:\n"
                                         "    return await session.get(Order, 1)\n", DATA),
    "class_held_in_a_name": ("from sqlalchemy import select\n" + TAKES + "TABLE = Order\nQUERY = select(TABLE)\n",
                             DATA),
    "statement_held_in_a_name": ("from sqlalchemy import select\n" + TAKES
                                 + "QUERY = select(Item.id)\nJOINED = QUERY.join(Order)\n", DATA),
    "lookup_keyed_by_the_class": (TAKES + "ROWS = {}\nFOUND = ROWS[Order]\n", TYPES),
    "attribute_that_is_no_column": (TAKES + "KIND = Order.id_kind\n", STATEMENTS),
}


def filed(tmp_path: pathlib.Path, uses: Mapping[str, tuple[str, frozenset[UseKind]]]) -> dict[str, frozenset[UseKind]]:
    """Each of `uses` as a file of its own outside the repositories, and the kinds its uses of `Order`
    are filed under."""
    tree = Tree(tmp_path, {**EDIT, **{f"{SHOP}/use_{case}.py": text for case, (text, _) in uses.items()}})
    kinds = tree.survey().edit_sites.kinds
    return {case: frozenset(kinds[((f"{SHOP}/models.py", "Order"), f"{SHOP}/use_{case}.py")]) for case in uses}


def test_each_use_of_a_table_is_filed_under_its_kind(tmp_path: pathlib.Path) -> None:
    """Every form each kind is recognised by, on a small tree; a file whose uses fall in two kinds has
    both."""
    assert filed(tmp_path, USES) == {case: kinds for case, (_, kinds) in USES.items()}


def test_a_pair_with_two_kinds_is_counted_once_under_the_stronger(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**EDIT, OUTSIDE: USES["two_kinds"][0]})
    status, said = tree.run("--sites", "Order")
    assert status == 0 and f"    {OUTSIDE}  (construction; annotation)\n" in said, said
    numbers = tree.survey().edit_sites.table_numbers[TablesName.SHOP]
    assert (numbers.pairs_outside_repositories, numbers.statement_pairs, numbers.construction_pairs,
            numbers.declaration_pairs, numbers.annotation_pairs) == (2, 0, 1, 1, 0), numbers


def test_what_the_reader_cannot_see_is_filed_as_the_docstring_says(tmp_path: pathlib.Path) -> None:
    """Each blind spot `TableUses` names, held as it is, so nobody reads the statement count as wider
    than it is; were the reader taught one of them, this turns red and the docstring changes with it."""
    assert filed(tmp_path, UNSEEN) == {case: kinds for case, (_, kinds) in UNSEEN.items()}


def test_the_four_kinds_split_the_pairs_and_each_has_its_count() -> None:
    """One count per kind, named after it: a kind added without its count turns this red."""
    counted = {name.removesuffix("_pairs") for name in TableSites.model_fields if name.endswith("_pairs")}
    assert counted == {kind.value for kind in UseKind}
    assert UseKind.strongest([UseKind.ANNOTATION, UseKind.CONSTRUCTION, UseKind.DECLARATION]) is UseKind.CONSTRUCTION


# ── Enumeration sites: the places that list a closed set's members ───────────────────────────────

#: A made-up shop with two closed sets that share a member (`post`), the generated Swift and TypeScript
#: of each as the generators write them, and the app's aliases: no place lists a member yet.
SETS = {
    f"{SHOP}/enums.py": ("from enum import StrEnum\n\n\nclass Carrier(StrEnum):\n    POST = \"post\"\n"
                         "    COURIER = \"courier\"\n    PARCEL_LOCKER = \"parcel_locker\"\n\n\n"
                         "class Channel(StrEnum):\n    POST = \"post\"\n    PHONE = \"phone\"\n"),
    GENERATED_SWIFT: ("public enum Components {\n    public enum Schemas {\n"
                      "        @frozen public enum Carrier: String, Codable, Hashable, Sendable, CaseIterable {\n"
                      "            case post = \"post\"\n            case courier = \"courier\"\n"
                      "            case parcelLocker = \"parcel_locker\"\n        }\n"
                      "        @frozen public enum Channel: String, Codable, Hashable, Sendable, CaseIterable {\n"
                      "            case post = \"post\"\n            case phone = \"phone\"\n        }\n    }\n}\n"),
    f"{KIT}/ClosedSets.swift": ("public typealias Carrier = Components.Schemas.Carrier\n"
                                "public typealias Channel = Components.Schemas.Channel\n"),
    GENERATED_TS: ("export type components = {\n    schemas: {\n"
                   "        readonly Carrier: \"post\" | \"courier\" | \"parcel_locker\";\n"
                   "        readonly Channel: \"post\" | \"phone\";\n    };\n};\n"
                   "export type Carrier = components['schemas']['Carrier'];\n"
                   "export type Channel = components['schemas']['Channel'];\n"),
}
#: Each kind in each language, over `Carrier` (three members), a trailing comment on the line each
#: place starts on naming it: a place that names every member, and one that names some.
KINDS = {
    f"{SHOP}/use.py": (
        "from typing import assert_never\n\nfrom shop.enums import Carrier\n\n\n"
        "def title(p: Carrier) -> str:\n"
        "    match p:  # branch, every member\n"
        "        case Carrier.POST:\n            return \"Post\"\n"
        "        case Carrier.COURIER | Carrier.PARCEL_LOCKER:\n            return \"Other\"\n\n\n"
        "def short(p: Carrier) -> str:\n"
        "    match p:  # branch, a catch-all\n"
        "        case Carrier.POST:\n            return \"p\"\n        case _:\n            return \"?\"\n\n\n"
        "NAMES = {Carrier.POST: \"Post\", Carrier.COURIER: \"Courier\", Carrier.PARCEL_LOCKER: \"Locker\"}  # table, every\n"
        "FAST = (Carrier.POST, Carrier.COURIER)  # table, some\n\n\n"
        "def rank(p: Carrier) -> int:\n"
        "    if p == Carrier.POST:  # ladder\n        return 1\n"
        "    elif p is Carrier.COURIER:\n        return 2\n    else:\n        return 3\n\n\n"
        "def fast(p: Carrier) -> bool:\n"
        "    return p in (Carrier.POST, Carrier.COURIER)  # membership\n\n\n"
        "def long(p: Carrier) -> str:\n"
        "    match p:  # branch, a default that raises\n"
        "        case Carrier.POST:\n            return \"Post\"\n"
        "        case Carrier.COURIER | Carrier.PARCEL_LOCKER:\n            return \"Other\"\n"
        "        case _:\n            assert_never(p)\n\n\n"
        "def order(p: Carrier) -> int:\n"
        "    if p == Carrier.POST:  # ladder, its else raises\n        return 1\n"
        "    elif p == Carrier.COURIER:\n        return 2\n    else:\n        raise ValueError(p)\n"),
    f"{SHOP}/copies.py": ("from enum import StrEnum\n\n\n"
                          "class Carrier(StrEnum):  # declaration\n    POST = \"post\"\n    COURIER = \"courier\"\n"),
    f"{APP}/Use.swift": (
        "struct Use {\n"
        "    func title(_ p: Carrier) -> String {\n"
        "        switch p { // branch, every member\n"
        "        case .post: return \"Post\"\n        case .courier, .parcelLocker: return \"Other\"\n        }\n    }\n"
        "    func short(_ p: Carrier) -> String {\n"
        "        switch p { // branch, a catch-all\n"
        "        case .post: return \"p\"\n        default: return \"?\"\n        }\n    }\n"
        "    let names: [Carrier: String] = [.post: \"Post\", .courier: \"Courier\", .parcelLocker: \"Locker\"] "
        "// table, every\n"
        "    let fast: [Carrier] = [.post, .courier] // table, some\n"
        "    func rank(_ p: Carrier) -> Int {\n"
        "        if p == .post { return 1 } else if p == .courier { return 2 } else { return 3 } // ladder\n    }\n"
        "    func isFast(_ p: Carrier) -> Bool { [.post, .courier].contains(p) } // membership\n"
        "    func long(_ p: Carrier) -> String {\n"
        "        switch p { // branch, a default that raises\n"
        "        case .post: return \"Post\"\n        case .courier, .parcelLocker: return \"Other\"\n"
        "        default: fatalError(\"a carrier this build does not know\")\n        }\n    }\n"
        "    func order(_ p: Carrier) -> Int {\n"
        "        if p == .post { return 1 } else if p == .courier { return 2 } else { preconditionFailure() } "
        "// ladder, its else raises\n    }\n"
        "}\n"),
    f"{APP}/Copy.swift": "enum Carrier: String { // declaration\n    case post, courier\n}\n",
    f"{WEB_LIB}/use.ts": (
        "import type { Carrier } from \"./api/types.generated\";\n\n"
        "export function title(p: Carrier): string {\n"
        "  switch (p) { // branch, every member\n"
        "    case \"post\":\n      return \"Post\";\n    case \"courier\":\n    case \"parcel_locker\":\n"
        "      return \"Other\";\n  }\n}\n\n"
        "export function short(p: Carrier): string {\n"
        "  switch (p) { // branch, a catch-all\n"
        "    case \"post\":\n      return \"p\";\n    default:\n      return \"?\";\n  }\n}\n\n"
        "export const NAMES: Record<Carrier, string> = { post: \"Post\", courier: \"Courier\", "
        "parcel_locker: \"Locker\" }; // table, every\n"
        "export const FAST: readonly Carrier[] = [\"post\", \"courier\"]; // table, some\n\n"
        "export function rank(p: Carrier): number {\n"
        "  if (p === \"post\") return 1; // ladder\n  else if (p === \"courier\") return 2;\n  else return 3;\n}\n\n"
        "export const isFast = (p: Carrier): boolean => [\"post\", \"courier\"].includes(p); // membership\n\n"
        "export function long(p: Carrier): string {\n"
        "  switch (p) { // branch, a default that raises\n"
        "    case \"post\":\n      return \"Post\";\n    case \"courier\":\n    case \"parcel_locker\":\n"
        "      return \"Other\";\n    default: {\n      const unknown: never = p;\n"
        "      throw new Error(\"a carrier this page does not know: \" + String(unknown));\n    }\n  }\n}\n\n"
        "export function order(p: Carrier): number {\n"
        "  if (p === \"post\") return 1; // ladder, its else raises\n  else if (p === \"courier\") return 2;\n"
        "  else throw new Error(p);\n}\n"),
    f"{WEB_LIB}/copy_of.ts": "export type Carrier = \"post\" | \"courier\"; // declaration\n",
}
#: What each marked place is: its kind, how many of the three members it names, and what takes the
#: rest: a silent catch-all, a default that raises, or nothing.
MARKED: dict[str, tuple[ListingKind, int, CatchAll | None]] = {
    "branch, every member": (ListingKind.BRANCH, 3, None),
    "branch, a catch-all": (ListingKind.BRANCH, 1, CatchAll.SILENT),
    "branch, a default that raises": (ListingKind.BRANCH, 3, CatchAll.LOUD),
    "table, every": (ListingKind.TABLE, 3, None),
    "table, some": (ListingKind.TABLE, 2, None),
    "ladder": (ListingKind.LADDER, 2, CatchAll.SILENT),
    "ladder, its else raises": (ListingKind.LADDER, 2, CatchAll.LOUD),
    "membership": (ListingKind.LADDER, 2, None),
    "declaration": (ListingKind.DECLARATION, 2, None),
}
#: One enumeration site as these tests hold it: (path, line, kind, members named, what takes the rest).
Site = tuple[str, int, ListingKind, int, CatchAll | None]


def marked(files: Mapping[str, str]) -> set[Site]:
    """Each place `files` marks with a comment of `MARKED`, as (path, line, kind, members named, caught)."""
    found: set[Site] = set()
    for path, text in files.items():
        for number, line in enumerate(text.splitlines(), start=1):
            for mark, (kind, named, caught) in MARKED.items():
                if line.rstrip().endswith(f"# {mark}") or line.rstrip().endswith(f"// {mark}"):
                    found.add((path, number, kind, named, caught))
    return found


def enumerated(root: pathlib.Path, name: str, test: bool = False) -> set[Site]:
    """The enumeration sites of the set named `name` in the tree at `root`, production's or the tests'."""
    sites, _ = Survey(Checkout(RepoTree(root)), SURVEYED).enumerations.found
    [defined] = [d for d in sites if d[1] == name]
    return {(s.path, s.line, s.kind, s.named, s.caught) for s in sites[defined] if s.test is test}


def test_each_kind_of_enumeration_site_is_recognised_in_each_language(tmp_path: pathlib.Path) -> None:
    """A branch, a table, a ladder (an `if` chain, and a membership test of a literal) and a hand-written
    declaration, in Python, Swift and TypeScript, each where it starts and with what it names."""
    tree = Tree(tmp_path, {**SETS, **KINDS})
    found = enumerated(tree.root, "Carrier")
    assert found == marked(KINDS), sorted(found ^ marked(KINDS))
    assert {(path[-3:], kind) for path, _, kind, _, _ in found} >= {
        (suffix, kind) for suffix in (".py", "ift", ".ts") for kind in ListingKind}
    assert enumerated(tree.root, "Channel") == set()


def test_a_site_naming_every_member_must_be_edited_and_one_naming_some_is_looked_at(tmp_path: pathlib.Path) -> None:
    """The one rule for every kind: every member named and nothing taking the rest is an edit a new
    member needs; some named, or a catch-all, is a place to look. The stored numbers count them so."""
    tree = Tree(tmp_path, {**SETS, **KINDS})
    survey = tree.survey()
    sites, _ = survey.enumerations.found
    [carrier] = [d for d in sites if d[1] == "Carrier"]
    costs = {(s.path, s.line): s.cost() for s in sites[carrier]}
    musts = {(path, line) for path, line, _, named, caught in marked(KINDS)
             if named == 3 and caught is not CatchAll.SILENT}
    assert {at for at, cost in costs.items() if cost is Cost.MUST} == musts and len(musts) == 9, costs
    numbers = survey.document().enumeration_sites
    assert numbers is not None
    assert (numbers.sites, numbers.mean_must_edit, numbers.most_must_edit, numbers.most_should_look,
            numbers.must_edit_in_more_than_one_language, numbers.silent_catch_alls,
            numbers.loud_defaults) == (27, 4.5, 9, 18, 1, 6, 6), numbers


def test_a_generated_file_is_never_an_enumeration_site(tmp_path: pathlib.Path) -> None:
    """The same places, in a file a generator writes (`Surveyed.generated`), are none: the generator is
    what is edited."""
    generated = {f"{KIT}/Definitions/Use.swift": KINDS[f"{APP}/Use.swift"],
                 f"{WEB_LIB}/admin/admin.generated.ts": KINDS[f"{WEB_LIB}/use.ts"].replace("./api/", "../api/"),
                 GENERATED_PYTHON: KINDS[f"{SHOP}/use.py"]}
    tree = Tree(tmp_path, {**SETS, **generated})
    assert enumerated(tree.root, "Carrier") == set()
    beside = {f"{KIT}/Use.swift": generated[f"{KIT}/Definitions/Use.swift"],
              f"{WEB_LIB}/admin/admined.ts": generated[f"{WEB_LIB}/admin/admin.generated.ts"],
              f"{SHOP}/sourced.py": generated[GENERATED_PYTHON]}
    tree.put(beside)
    found = enumerated(tree.root, "Carrier")
    assert {path for path, *_ in found} == set(beside), found


#: Files that name both sets, or a Swift enum that is no set and has two of `Carrier`'s cases.
OVERLAPPING = {
    f"{APP}/Shown.swift": "enum Shown { case post, courier }\n",
    f"{APP}/Both.swift": (
        "struct Both {\n"
        "    func one(_ p: Carrier, _ s: Channel) -> Int {\n"
        "        switch p { // post alone: Carrier's and Channel's\n"
        "        case .post: return 1\n        default: return 0\n        }\n    }\n"
        "    func two(_ p: Carrier) -> Int {\n"
        "        switch p { // every member of Carrier\n"
        "        case .post, .parcelLocker: return 1\n        case .courier: return 2\n        }\n    }\n"
        "    func three(_ s: Channel) -> Int {\n"
        "        switch s { // every member of Channel\n"
        "        case .post: return 1\n        case .phone: return 2\n        }\n    }\n"
        "    func four(_ p: Carrier) -> Int {\n"
        "        switch p { // Shown's cases too\n"
        "        case .post, .courier: return 1\n        default: return 0\n        }\n    }\n"
        "    func five(_ p: Carrier) -> Int {\n"
        "        switch p { // written under the set's name\n"
        "        case Carrier.post, Carrier.courier: return 1\n        default: return 0\n        }\n    }\n"
        "}\n"),
    f"{WEB_LIB}/both.ts": (
        "import type { Carrier, Channel } from \"./api/types.generated\";\n\n"
        "export function one(x: Carrier | Channel): number {\n"
        "  switch (x) { // post alone: Carrier's and Channel's\n"
        "    case \"post\":\n      return 1;\n    default:\n      return 0;\n  }\n}\n\n"
        "export function two(s: Channel): number {\n"
        "  switch (s) { // every member of Channel\n"
        "    case \"post\":\n      return 1;\n    case \"phone\":\n      return 2;\n  }\n}\n"),
    # `post` alone, in a file that names only Carrier: Carrier's, though Channel has the member too.
    f"{WEB_LIB}/only.ts": (
        "import type { Carrier } from \"./api/types.generated\";\n\n"
        "export function f(p: Carrier): number {\n"
        "  switch (p) { // post alone, only Carrier named\n"
        "    case \"post\":\n      return 1;\n    default:\n      return 0;\n  }\n}\n"),
    # Carrier's members, in a file that names only Channel: no set's.
    f"{WEB_LIB}/only_channel.ts": (
        "import type { Channel } from \"./api/types.generated\";\n\n"
        "export function f(s: Channel, other: string): number {\n"
        "  switch (other) { // Carrier's members, only Channel named\n"
        "    case \"post\":\n      return 1;\n    case \"courier\":\n      return 2;\n  }\n  return 0;\n}\n"),
}


def line_of(text: str, mark: str) -> int:
    return next(n for n, line in enumerate(text.splitlines(), start=1) if line.rstrip().endswith(mark))


def test_a_swift_member_switch_and_a_typescript_literal_switch_are_attributed_only_when_one_set_fits(
        tmp_path: pathlib.Path) -> None:
    """Swift's `.post` and TypeScript's `"post"` name no set: a place is the set's when its file names
    the set and every value is the set's member. `post` alone, in a file that names both sets, is both
    sets' and is left out, never guessed; in a file that names one, it is that one's. A Swift place whose
    cases an enum that is no set has too is left out, unless written under the set's name. A place
    whose values are a set the file does not name is no site."""
    tree = Tree(tmp_path, {**SETS, **OVERLAPPING})
    swift, ts = OVERLAPPING[f"{APP}/Both.swift"], OVERLAPPING[f"{WEB_LIB}/both.ts"]
    only = OVERLAPPING[f"{WEB_LIB}/only.ts"]
    assert enumerated(tree.root, "Carrier") == {
        (f"{APP}/Both.swift", line_of(swift, "every member of Carrier"), ListingKind.BRANCH, 3, None),
        (f"{APP}/Both.swift", line_of(swift, "written under the set's name"), ListingKind.BRANCH, 2, CatchAll.SILENT),
        (f"{WEB_LIB}/only.ts", line_of(only, "post alone, only Carrier named"), ListingKind.BRANCH, 1, CatchAll.SILENT)}
    assert enumerated(tree.root, "Channel") == {
        (f"{APP}/Both.swift", line_of(swift, "every member of Channel"), ListingKind.BRANCH, 2, None),
        (f"{WEB_LIB}/both.ts", line_of(ts, "every member of Channel"), ListingKind.BRANCH, 2, None)}
    _, ambiguous = tree.survey().enumerations.found
    assert {(a.path, a.line, a.sets, a.enums) for a in ambiguous} == {
        (f"{APP}/Both.swift", line_of(swift, "post alone: Carrier's and Channel's"), ("Carrier", "Channel"),
         ("Shown",)),
        (f"{APP}/Both.swift", line_of(swift, "Shown's cases too"), ("Carrier",), ("Shown",)),
        (f"{WEB_LIB}/both.ts", line_of(ts, "post alone: Carrier's and Channel's"), ("Carrier", "Channel"), ())}


#: What the enumeration reader cannot see (`Enumerations`, `source_graph.ListingReading`), each as it is
#: filed: a file of its own, the set it is about, and the sites of that set found in it.
UNSEEN_SITES: dict[str, tuple[str, str, str, frozenset[tuple[ListingKind, int, CatchAll | None]]]] = {
    # A file that never writes the set's name: the value is reached through a member.
    "file_that_does_not_name_the_set": (
        f"{APP}/Far.swift", "struct Far {\n    func f(_ x: Holder) -> Int {\n        switch x.carrier {\n"
                            "        case .post: return 1\n        case .courier, .parcelLocker: return 2\n"
                            "        }\n    }\n}\n", "Carrier", frozenset()),
    # A TypeScript switch over another string type whose values are all one named set's: attributed.
    "typescript_other_string_type": (
        f"{WEB_LIB}/mood.ts", "import type { Carrier } from \"./api/types.generated\";\n\n"
                              "type Mood = \"post\" | \"courier\";\n\nexport function f(m: Mood, p: Carrier): number {\n"
                              "  switch (m) {\n    case \"post\":\n      return 1;\n    case \"courier\":\n      return 2;\n"
                              "  }\n}\n", "Carrier", frozenset({(ListingKind.BRANCH, 2, None)})),
    # A comparison outside an `if` chain's condition.
    "comparison_outside_an_if": (
        f"{WEB_LIB}/outside.ts", "import type { Carrier } from \"./api/types.generated\";\n\n"
                                 "export const fast = (p: Carrier): boolean => p === \"post\" || p === \"courier\";\n",
        "Carrier", frozenset()),
    # A Swift `guard`, and `if case`.
    "guard_and_if_case": (
        f"{APP}/Guarded.swift", "struct Guarded {\n    func f(_ p: Carrier) -> Int {\n"
                                "        guard p == .post || p == .courier else { return 0 }\n"
                                "        if case .post = p { return 1 } else if case .courier = p { return 2 }\n"
                                "        return 3\n    }\n}\n", "Carrier", frozenset()),
    # Separate Python `if` statements, no `elif`.
    "python_separate_ifs": (
        f"{SHOP}/separate.py", "from shop.enums import Carrier\n\n\ndef f(p: Carrier) -> int:\n"
                               "    if p == Carrier.POST:\n        return 1\n    if p == Carrier.COURIER:\n"
                               "        return 2\n    return 3\n", "Carrier", frozenset()),
    # A Python string compared with a member's value: no member is named.
    "python_string_compared": (
        f"{SHOP}/strings.py", "from shop.enums import Carrier\n\n\ndef f(p: Carrier) -> int:\n"
                              "    match p:\n        case \"post\":\n            return 1\n        case \"courier\":\n"
                              "            return 2\n    return 3\n", "Carrier", frozenset()),
    # A switch whose cases are values held in names.
    "cases_held_in_names": (
        f"{WEB_LIB}/held.ts", "import type { Carrier } from \"./api/types.generated\";\n\n"
                              "const FIRST = \"post\";\nconst SECOND = \"courier\";\n\nexport function f(p: Carrier): number {\n"
                              "  switch (p) {\n    case FIRST:\n      return 1;\n    case SECOND:\n      return 2;\n"
                              "  }\n  return 0;\n}\n", "Carrier", frozenset()),
    # A literal built in pieces.
    "literal_built_in_pieces": (
        f"{WEB_LIB}/pieces.ts", "import type { Carrier } from \"./api/types.generated\";\n\n"
                                "const FIRST: Carrier[] = [\"post\"];\n"
                                "export const ALL: Carrier[] = [...FIRST, \"courier\", \"parcel_locker\"];\n",
        "Carrier", frozenset()),
    # Both branches of a Swift `#if`, read as if both were compiled.
    "both_branches_of_an_if_directive": (
        f"{APP}/Directive.swift", "struct Directive {\n#if DEBUG\n    let shown: [Carrier] = [.post, .courier]\n#else\n"
                                  "    let shown: [Carrier] = [.post, .courier, .parcelLocker]\n#endif\n}\n",
        "Carrier", frozenset({(ListingKind.TABLE, 2, None), (ListingKind.TABLE, 3, None)})),
    # Every member of a set of two named by chance is still every member: an edit by the rule.
    "small_set_complete_by_coincidence": (
        f"{SHOP}/pair.py", "from shop.enums import Channel\n\nBOTH = (Channel.POST, Channel.PHONE)\n",
        "Channel", frozenset({(ListingKind.TABLE, 2, None)})),
    # Of a catch-all's arm. Python: a raise through a function other than `assert_never` is no raise.
    "python_raise_through_another_function": (
        f"{SHOP}/fail.py", "from shop.enums import Carrier\n\n\ndef fail(p: Carrier) -> None:\n"
                           "    raise ValueError(p)\n\n\ndef f(p: Carrier) -> int:\n    match p:\n"
                           "        case Carrier.POST:\n            return 1\n        case _:\n            fail(p)\n"
                           "    return 0\n", "Carrier", frozenset({(ListingKind.BRANCH, 1, CatchAll.SILENT)})),
    # Python: a function of ours named `assert_never` is trusted by its name, though it does not raise.
    "python_assert_never_trusted_by_name": (
        f"{SHOP}/ours.py", "from shop.enums import Carrier\n\n\ndef assert_never(p: Carrier) -> None:\n"
                           "    print(p)\n\n\ndef f(p: Carrier) -> int:\n    match p:\n"
                           "        case Carrier.POST:\n            return 1\n        case _:\n"
                           "            assert_never(p)\n    return 0\n",
        "Carrier", frozenset({(ListingKind.BRANCH, 1, CatchAll.LOUD)})),
    # Python: a raise that a `return` before it in the arm may skip is silent.
    "python_raise_after_a_return": (
        f"{SHOP}/early.py", "from shop.enums import Carrier\n\n\ndef f(p: Carrier, q: bool) -> int:\n"
                            "    match p:\n        case Carrier.POST:\n            return 1\n        case _:\n"
                            "            if q:\n                return 0\n            raise ValueError(p)\n",
        "Carrier", frozenset({(ListingKind.BRANCH, 1, CatchAll.SILENT)})),
    # Swift: a raise nested deeper than the arm's own level is not read, though both paths raise.
    "swift_raise_nested_in_an_if": (
        f"{APP}/Nested.swift", "struct Nested {\n    func f(_ p: Carrier, _ q: Bool) -> Int {\n        switch p {\n"
                               "        case .post: return 1\n"
                               "        default: if q { fatalError(\"a\") } else { fatalError(\"b\") }\n"
                               "        }\n    }\n}\n", "Carrier", frozenset({(ListingKind.BRANCH, 1, CatchAll.SILENT)})),
    # Swift: a `return` anywhere in the arm, even in a closure, makes it silent.
    "swift_return_in_a_closure": (
        f"{APP}/Closure.swift", "struct Closure {\n    func f(_ p: Carrier) -> Int {\n        switch p {\n"
                                "        case .post: return 1\n"
                                "        default:\n            let g = { () -> Int in return 0 }\n"
                                "            fatalError(\"\\(g())\")\n        }\n    }\n}\n",
        "Carrier", frozenset({(ListingKind.BRANCH, 1, CatchAll.SILENT)})),
    # TypeScript: a call to a function that throws is no raise; only `throw` is read.
    "typescript_never_helper": (
        f"{WEB_LIB}/helper.ts", "import type { Carrier } from \"./api/types.generated\";\n\n"
                                "function assertNever(x: never): never {\n  throw new Error(String(x));\n}\n\n"
                                "export function f(p: Carrier): number {\n  switch (p) {\n    case \"post\":\n"
                                "      return 1;\n    default:\n      return assertNever(p as never);\n  }\n}\n",
        "Carrier", frozenset({(ListingKind.BRANCH, 1, CatchAll.SILENT)})),
}


def test_what_the_enumeration_reader_cannot_see_is_filed_as_its_docstrings_say(tmp_path: pathlib.Path) -> None:
    """Each blind spot `Enumerations` and `ListingReading` name, held as it is filed, so nobody reads the
    cost of adding a member as wider than it is; were the reader taught one, this turns red and the
    docstrings change with it."""
    tree = Tree(tmp_path, {**SETS, **{path: text for path, text, _, _ in UNSEEN_SITES.values()}})
    found = {name: enumerated(tree.root, name) for name in ("Carrier", "Channel")}
    filed_as = {case: frozenset((kind, named, caught) for at, _, kind, named, caught in found[name] if at == path)
                for case, (path, _, name, _) in UNSEEN_SITES.items()}
    assert filed_as == {case: expected for case, (_, _, _, expected) in UNSEEN_SITES.items()}


def test_an_unopened_file_is_no_enumeration_site_and_is_said_to_be_left_out(tmp_path: pathlib.Path) -> None:
    """The file `Surveyed.unopened` names holds a switch over a set: no site is reported there, the same
    switch beside it is one, and `--sites` says the file was left out, with why. It still names the set
    through its import lines, as before."""
    switch = KINDS[f"{WEB_LIB}/use.ts"].replace("./api/", "../api/")
    tree = Tree(tmp_path, {**SETS, UNOPENED_FILE: switch, BESIDE: switch})
    found = enumerated(tree.root, "Carrier")
    assert {path for path, *_ in found} == {BESIDE}, found
    survey = tree.survey()
    assert UNOPENED_FILE in survey.edit_sites.sites[(f"{SHOP}/enums.py", "Carrier")]
    numbers = survey.document().enumeration_sites
    assert numbers is not None and numbers.sets_named_by_an_unopened_file == 1, numbers
    status, said = tree.run("--sites", "Carrier")
    assert status == 0 and f"      left out: {UNOPENED_FILE} names it and is not opened past its import lines " \
                           f"({SURVEYED.why_unopened(UNOPENED_FILE)})\n" in said, said
    assert said.count(UNOPENED_FILE) == 2, said  # among the files that name the set, and left out


#: An exhaustive Swift switch over `Carrier` and a table of every member: two sites that must be edited
#: to add a member, and no catch-all.
EXHAUSTIVE_SWIFT = ("struct Use {\n    func title(_ p: Carrier) -> String {\n        switch p {\n"
                    "        case .post: return \"Post\"\n        case .courier, .parcelLocker: return \"Other\"\n"
                    "        }\n    }\n"
                    "    let names: [Carrier: String] = [.post: \"Post\", .courier: \"Courier\", .parcelLocker: \"Locker\"]\n"
                    "}\n")


def test_a_new_must_edit_site_is_reported_never_failed(tmp_path: pathlib.Path) -> None:
    """A new measure is read before it gates: a change that adds an exhaustive switch moves the cost,
    and fails nothing."""
    tree = Tree(tmp_path, SETS)
    tree.put({f"{APP}/Use.swift": EXHAUSTIVE_SWIFT})
    status, said = tree.gate()
    assert status == 0 and "FAILS" not in said, said
    assert "enumeration_sites:\n" in said and "  production sites that must be edited to add a member, on average: " \
                                              "0.0 → 1.0 (+1.0) — worse, reported only\n" in said, said
    unchanged(tree)


#: Catch-alls in each language, each marked on the line its place starts on with what its arm does: a
#: raise in any of the forms the reader knows is loud; a return, a `break`, nothing, Swift's
#: `assertionFailure` (dropped from a release build) and a `never` check that does not throw are silent.
ARMS = {
    f"{SHOP}/arms.py": (
        "import typing\n\nfrom shop.enums import Carrier\n\n\n"
        "def a(p: Carrier) -> int:\n    match p:  # loud\n        case Carrier.POST:\n            return 1\n"
        "        case _:\n            raise ValueError(p)\n\n\n"
        "def b(p: Carrier) -> int:\n    match p:  # loud\n        case Carrier.POST:\n            return 1\n"
        "        case other:\n            print(other)\n            raise ValueError(other)\n\n\n"
        "def c(p: Carrier) -> int:\n    match p:  # loud\n        case Carrier.POST:\n            return 1\n"
        "        case _:\n            return typing.assert_never(p)\n\n\n"
        "def d(p: Carrier) -> int:\n    match p:  # silent\n        case Carrier.POST:\n            return 1\n"
        "        case _:\n            return 0\n\n\n"
        "def e(p: Carrier) -> None:\n    match p:  # silent\n        case Carrier.POST:\n            print(p)\n"
        "        case _:\n            pass\n\n\n"
        "def g(p: Carrier) -> int:\n"
        "    return 1 if p == Carrier.POST else 2 if p == Carrier.COURIER else typing.assert_never(p)  # loud\n\n\n"
        "def h(p: Carrier) -> int:\n    return 1 if p == Carrier.POST else 2 if p == Carrier.COURIER else 3  # silent\n"),
    f"{APP}/Arms.swift": (
        "struct Arms {\n    enum Failure: Error { case unknown }\n"
        "    func a(_ p: Carrier) -> Int {\n        switch p { // loud\n        case .post: return 1\n"
        "        default: fatalError(\"unknown\")\n        }\n    }\n"
        "    func b(_ p: Carrier) throws -> Int {\n        switch p { // loud\n        case .post: return 1\n"
        "        case let other: print(other); throw Failure.unknown\n        }\n    }\n"
        "    func c(_ p: Carrier) -> Int {\n        switch p { // loud\n        case .post: return 1\n"
        "        case _: preconditionFailure(\"unknown\")\n        }\n    }\n"
        "    func d(_ p: Carrier) -> Int {\n        switch p { // silent\n        case .post: return 1\n"
        "        default: assertionFailure(\"unknown\"); return 0\n        }\n    }\n"
        "    func e(_ p: Carrier) {\n        switch p { // silent\n        case .post: print(p)\n"
        "        default: break\n        }\n    }\n"
        "    func g(_ p: Carrier) -> Int {\n        switch p { // silent\n        case .post: return 1\n"
        "        default: assertionFailure(\"unknown\")\n        }\n    }\n"
        "    func h(_ p: Carrier) throws -> Int {\n"
        "        if p == .post { return 1 } else if p == .courier { return 2 } else { throw Failure.unknown } // loud\n"
        "    }\n}\n"),
    f"{WEB_LIB}/arms.ts": (
        "import type { Carrier } from \"./api/types.generated\";\n\n"
        "export function a(p: Carrier): number {\n  switch (p) { // loud\n    case \"post\":\n      return 1;\n"
        "    default:\n      throw new Error(p);\n  }\n}\n\n"
        "export function b(p: Carrier): number {\n  switch (p) { // silent\n    case \"post\":\n      return 1;\n"
        "    default: {\n      const unknown: never = p as never;\n      return unknown;\n    }\n  }\n}\n\n"
        "export function c(p: Carrier): number {\n  switch (p) { // silent\n    case \"post\":\n      return 1;\n"
        "    default:\n      return 0;\n  }\n}\n\n"
        "export function d(p: Carrier): number {\n  if (p === \"post\") return 1; // loud\n"
        "  else if (p === \"courier\") return 2;\n  else { throw new Error(p); }\n}\n\n"
        "export function e(p: Carrier): number {\n  if (p === \"post\") return 1; // silent\n"
        "  else if (p === \"courier\") return 2;\n  else return 3;\n}\n"),
}


def test_a_catch_all_is_silent_or_loud_by_what_its_arm_does(tmp_path: pathlib.Path) -> None:
    """Each catch-all of `ARMS`, read for what its arm does, in each language: every marked place is
    found, with the reading its mark says, and only those."""
    tree = Tree(tmp_path, {**SETS, **ARMS})
    marks = {"loud": CatchAll.LOUD, "silent": CatchAll.SILENT}
    expected = {(path, number): caught for path, text in ARMS.items()
                for number, line in enumerate(text.splitlines(), start=1)
                for mark, caught in marks.items() if line.rstrip().endswith((f"# {mark}", f"// {mark}"))}
    found = {(path, line): caught for path, line, _, _, caught in enumerated(tree.root, "Carrier")}
    assert found == expected, sorted(set(found.items()) ^ set(expected.items()))
    assert {path[-3:] for path, _ in found} == {".py", "ift", ".ts"} and set(found.values()) == set(CatchAll)


#: A TypeScript switch over `Carrier` whose default returns: the catch-all an author would add.
SILENT_SWITCH = ("import type { Carrier } from \"./api/types.generated\";\n\n"
                 "export function short(p: Carrier): string {\n  switch (p) {\n    case \"post\":\n      return \"p\";\n"
                 "    default:\n      return \"?\";\n  }\n}\n")


def test_a_change_that_adds_a_silent_catch_all_fails_and_names_it(tmp_path: pathlib.Path) -> None:
    """The catch-all gate, broken from outside as an author would break it: a new switch whose default
    returns fails, and is named; the same switch whose default throws passes; and a new set's first silent
    catch-all fails too, as new code gets none."""
    tree = Tree(tmp_path, SETS)
    tree.put({f"{WEB_LIB}/short.ts": SILENT_SWITCH})
    status, said = tree.gate()
    assert status == 1 and "  production sites with a silent catch-all: 0 → 1 (+1) — FAILS\n" in said, said
    assert "  silent catch-alls the change added (1):\n" \
           f"    {WEB_LIB}/short.ts:4  branch (typescript), 1 of 3, catch-all: should look at (Carrier)\n" in said, said
    assert said.rstrip().endswith("✗ coupling gate FAILS: enumeration_sites production sites with a silent "
                                  "catch-all (+1)"), said
    unchanged(tree)
    tree.put({f"{WEB_LIB}/short.ts": SILENT_SWITCH.replace("return \"?\";", "throw new Error(p);")})
    status, said = tree.gate()
    assert status == 0 and "FAILS" not in said, said
    assert "  production sites whose default raises: 0 → 1 (+1) — moved\n" in said, said
    unchanged(tree)
    kinds = (SETS[f"{SHOP}/enums.py"] + "\n\nclass Kind(StrEnum):\n    FIRST = \"first\"\n    SECOND = \"second\"\n")
    tree.put({f"{SHOP}/enums.py": kinds,
              f"{SHOP}/kinds.py": ("from shop.enums import Kind\n\n\ndef rank(k: Kind) -> int:\n"
                                   "    match k:\n        case Kind.FIRST:\n            return 1\n        case _:\n"
                                   "            return 2\n")})
    status, said = tree.gate()
    assert status == 1 and f"    {SHOP}/kinds.py:5  branch (python), 1 of 2, catch-all: should look at (Kind)\n" \
                           in said, said
    unchanged(tree)


def test_the_sites_report_ranks_the_costliest_sets_with_their_sites(tmp_path: pathlib.Path) -> None:
    tree = Tree(tmp_path, {**SETS, **KINDS})
    status, said = tree.run("--sites")
    assert status == 0, said
    assert "closed sets, the costliest to add a member to first (2 of 2):\n" \
           f"  Carrier ({SHOP}/enums.py)\n    adding a member: 9 production sites must be edited (3 python, 3 " \
           "swift, 3 typescript), 18 should be looked at; in tests 0 and 0\n" in said, said
    use = KINDS[f"{APP}/Use.swift"]
    assert f"      {APP}/Use.swift:{line_of(use, 'branch, a catch-all')}  branch (swift), 1 of 3, catch-all: " \
           "should look at\n" in said, said
    assert f"      {APP}/Use.swift:{line_of(use, 'branch, a default that raises')}  branch (swift), 3 of 3, a default " \
           "that raises: must edit\n" in said, said
