"""THE MINIMUM SET — one manifest says which files may exist, by stage, in reading order.

Aaron, 2026-11-19: "This code needs to be human reviewed. The entire thing. So I want the minimum
code set to go from ingest to obligations." The plan is `docs/plans/minimum-e2e.md`;
§2.2 there specifies this file. `tools/ci/quality/minimum_set.toml` names every file of the minimum: its
stage (`Stage`) and its kind (`FileKind`). What a file is for is said once, in its own header. Two things
read it and nothing else decides their population: the shape scan (`tools/ci/quality/minimum_shape.py`) and
the outside count below. (A book and a ledger of what was read were made from it until 2026-12-03: "remove
the review notes and just keep them in github".)

THE OUTSIDE COUNT. Every tracked source file under a product root (`PRODUCT_ROOTS`) that the
manifest does not name is outside the minimum. `SourceRule` says what a source file is: code by
its suffix or its name, or a script by its shebang; never a test (tests are not counted, §5), and
never prose or configuration. The count is kept per top folder (`prototypes/<component>`,
`tools/<folder>`, and `tools` for the files directly in it) against `tools/ci/quality/outside_baseline.json`,
a floor that may only fall: a rise is red, a fall is red until written down with

    prototypes/server/.venv/bin/python -m tools.ci.quality.minimum_set --write

which REFUSES to write if any number would go up (the rule of `tools/ci/quality/structure_ratchet.py`). It
ends at zero, when the tree is the manifest (§6).

THE CHECKS (`Checks`, held by `tools/ci/tests/test_minimum_set.py`): the manifest's stage keys are
`Stage`, both ways; every path is tracked; every stage has a file, except the stages
`NOT_YET_WRITTEN` names, exactly; every GENERATED file's generator is in the manifest and its
test is tracked; and every path stage has exactly one step in the end-to-end test, found by AST
from its class, once that test exists (`E2E_PENDING`).

Nothing here imports the code it describes: the manifest is TOML, and the end-to-end test is
read by AST.
"""
from __future__ import annotations

import argparse
import ast
import functools
import json
import pathlib
import sys
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum
from typing import ClassVar, NewType, Self

from pydantic import BaseModel, ConfigDict, Field, RootModel, model_validator

from tools.ci.readers.repo_tree import RepoTree
from tools.ci.root import ON_A_FALL, REPO

MANIFEST = REPO / "tools" / "ci" / "quality" / "minimum_set.toml"
OUTSIDE_BASELINE = REPO / "tools" / "ci" / "quality" / "outside_baseline.json"
REGENERATE = "prototypes/server/.venv/bin/python -m tools.ci.quality.minimum_set --write"
FALLEN = ON_A_FALL.format(command=REGENERATE)

#: A file's path from the repo root, with `/` between parts.
RepoPath = NewType("RepoPath", str)


class Stage(StrEnum):
    """The chapters of the minimum (plan §2.2, §3, §5). The manifest lists them in reading order;
    the nine of `PATH_STAGES` are the path a message takes, each one step of the end-to-end test."""
    TRUST = "trust"
    ACCOUNTS = "accounts"
    INGEST = "ingest"
    STORE = "store"
    TRIAGE = "triage"
    MATTERS = "matters"
    THREADS = "threads"
    OBLIGATIONS = "obligations"
    OWNER_READS = "owner_reads"
    AI_READS = "ai_reads"
    PLATFORM = "platform"
    VAULT_APP = "vault_app"
    CONNECTORS = "connectors"
    SUPPORT = "support"
    DEPLOY = "deploy"


#: The path from ingest to obligations and the two reads of it, in the end-to-end test's order
#: (plan §10.1).
PATH_STAGES: tuple[Stage, ...] = (
    Stage.ACCOUNTS, Stage.INGEST, Stage.STORE, Stage.TRIAGE, Stage.MATTERS, Stage.THREADS,
    Stage.OBLIGATIONS, Stage.OWNER_READS, Stage.AI_READS)


class FileKind(StrEnum):
    """How a manifest file is read (plan §2.2)."""
    CODE = "code"            # read
    PROMPT = "prompt"        # read: a model's instructions are behaviour
    GENERATED = "generated"  # not read: it names its generator and the test that compares it
    SUPPORT = "support"      # read in its own chapter: the harness, the vectors, the ratchets
    DEPLOY = "deploy"        # read in its own chapter: Terraform, Dockerfiles, ci-local.sh

    @property
    def shown(self) -> bool:
        """Whether the book shows the file whole."""
        return self is not FileKind.GENERATED


#: The kinds read in a chapter of their own, and that chapter. Held both ways: a SUPPORT file
#: is in the support chapter and the support chapter holds only SUPPORT files.
OWN_CHAPTER: Mapping[FileKind, Stage] = {
    FileKind.SUPPORT: Stage.SUPPORT,
    FileKind.DEPLOY: Stage.DEPLOY,
}

#: The stages no file of the minimum is in yet, each with the PR of plan §8 that writes its first
#: file. Held exact: a stage listed here that gains a file is red until its entry is deleted, and
#: an empty stage not listed here is red. Every file of these stages is new code (plan §5); a
#: file to be written joins the manifest in the PR that writes it.
NOT_YET_WRITTEN: Mapping[Stage, str] = {}

#: The end-to-end test (plan §10.1): `srv/tests/test_e2e_minimum.py`, `srv/` being
#: `prototypes/server/server/` (plan, the paths paragraph). Its class's
#: step methods are named exactly the path stages, in order.
E2E_TEST = RepoPath("prototypes/server/server/tests/test_e2e_minimum.py")
E2E_CLASS = "TestMinimumPath"
PY_SUFFIX = ".py"
#: Why the test does not exist yet; None once it does. While it is set, no tracked file may
#: define `E2E_CLASS`: the day one does, this is red until the step check is switched on.
E2E_PENDING: str | None = None

#: The folders whose source files are either in the manifest or outside it (plan §2.2, item 4).
PRODUCT_ROOTS: tuple[str, ...] = ("prototypes", "tools")


class SourceRule:
    """What a source file is, for the outside count: code, by suffix or name, or a script by its
    shebang; never a test, prose or configuration."""
    #: Code by suffix. Prose (`.md`, `.txt`) and configuration (`.json`, `.toml`, `.yaml`,
    #: `.hcl`, `.conf`) are not source; a prompt is in the manifest by name when it is minimum.
    SUFFIXES = frozenset({".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".mts", ".swift", ".sh",
                          ".tf", ".tftpl", ".sql", ".css", ".html", ".mako"})
    #: A Dockerfile, by its name or as `<name>.Dockerfile`.
    DOCKERFILE = "Dockerfile"
    #: A file in a directory of one of these names is a test.
    TEST_DIRS = frozenset({"tests", "Tests", "__tests__"})
    #: A file whose name starts or ends so is a test.
    TEST_PREFIXES = ("test_",)
    TEST_ENDINGS = ("_test.py", "_test.sh", ".test.ts", ".test.tsx", ".test.mjs", ".spec.ts",
                    "Tests.swift")
    TEST_NAMES = frozenset({"conftest.py"})
    SHEBANG = b"#!"

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root

    def is_test(self, path: RepoPath) -> bool:
        p = pathlib.PurePosixPath(path)
        return (bool(self.TEST_DIRS & set(p.parts[:-1])) or p.name in self.TEST_NAMES
                or p.name.startswith(self.TEST_PREFIXES) or p.name.endswith(self.TEST_ENDINGS))

    def is_code(self, path: RepoPath) -> bool:
        p = pathlib.PurePosixPath(path)
        if p.suffix in self.SUFFIXES or p.name == self.DOCKERFILE \
                or p.suffix == "." + self.DOCKERFILE:
            return True
        if p.suffix:
            return False
        with (self.root / path).open("rb") as f:
            return f.read(len(self.SHEBANG)) == self.SHEBANG

    def is_source(self, path: RepoPath) -> bool:
        return not self.is_test(path) and self.is_code(path)

    @staticmethod
    def top_folder(path: RepoPath) -> RepoPath:
        """`prototypes/<component>`, `tools/<folder>`, or the product root itself for a file
        directly in it."""
        parts = pathlib.PurePosixPath(path).parts
        return RepoPath("/".join(parts[:2]) if len(parts) > 2 else parts[0])


class TomlFile(BaseModel):
    """A list kept as TOML: parsed once, at the boundary, into its model. Each
    subclass names its home; its entries are keyed by path, and a path is listed once."""
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    HOME: ClassVar[pathlib.Path]

    @classmethod
    def parse(cls, text: str) -> Self:
        return cls.model_validate(tomllib.loads(text))

    @classmethod
    def load(cls, path: pathlib.Path | None = None) -> Self:
        """The file at `path`, or at its home when no path is given."""
        return cls.parse((path or cls.HOME).read_text(encoding="utf-8"))

    @staticmethod
    def twice(paths: Sequence[RepoPath]) -> list[RepoPath]:
        """The paths listed more than once, sorted."""
        return sorted({p for p in paths if paths.count(p) > 1})


class StageEntry(BaseModel):
    """One chapter, by its key: what each is, is said once, on `Stage`."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: Stage


class FileEntry(BaseModel):
    """One file of the minimum: where it is, its chapter and its kind. A GENERATED file names its
    generator and the test that regenerates and compares it."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: RepoPath
    stage: Stage
    kind: FileKind
    generator: RepoPath | None = None
    test: RepoPath | None = None

    @model_validator(mode="after")
    def _kind_fits(self) -> FileEntry:
        named = self.generator is not None and self.test is not None
        if (self.kind is FileKind.GENERATED) != named:
            raise ValueError(f"{self.path}: a GENERATED file names its generator and its test, "
                             "and no other kind names either")
        if self.generator is None and self.test is not None:
            raise ValueError(f"{self.path}: a test without a generator")
        own = OWN_CHAPTER.get(self.kind)
        if own is not None and own is not self.stage:
            raise ValueError(f"{self.path}: a {self.kind} file is read in the {own} chapter")
        if own is None and self.stage in OWN_CHAPTER.values():
            raise ValueError(f"{self.path}: the {self.stage} chapter holds only "
                             f"{self.stage} files")
        return self


class Manifest(TomlFile):
    """`tools/ci/quality/minimum_set.toml`: the stages in reading order, then the files, each stage's in
    its reading order."""
    HOME = MANIFEST

    stages: tuple[StageEntry, ...] = Field(alias="stage")
    files: tuple[FileEntry, ...] = Field(alias="file")

    @model_validator(mode="after")
    def _unique(self) -> Manifest:
        keys = [s.key for s in self.stages]
        if len(keys) != len(set(keys)):
            raise ValueError("a stage is listed twice")
        twice = self.twice([f.path for f in self.files])
        if twice:
            raise ValueError(f"listed twice: {twice}")
        return self

    @functools.cached_property
    def paths(self) -> frozenset[RepoPath]:
        return frozenset(f.path for f in self.files)

    @functools.cached_property
    def by_path(self) -> Mapping[RepoPath, FileEntry]:
        return {f.path: f for f in self.files}

    def stage(self, key: Stage) -> StageEntry:
        return next(s for s in self.stages if s.key is key)

    def files_of(self, key: Stage) -> tuple[FileEntry, ...]:
        """A stage's files, in reading order."""
        return tuple(f for f in self.files if f.stage is key)

    def of_kind(self, *kinds: FileKind) -> tuple[FileEntry, ...]:
        return tuple(f for f in self.files if f.kind in kinds)

    def absolute(self, suffix: str) -> list[pathlib.Path]:
        """The CODE files with this suffix, as absolute paths: what the structure, annotation and
        logger ratchets hold of the minimum (plan §7.3)."""
        return [REPO / f.path for f in self.of_kind(FileKind.CODE)
                if pathlib.PurePosixPath(f.path).suffix == suffix]


class Tree(BaseModel):
    """The repo's tracked files, as `git ls-files` lists them (through `RepoTree`, so a submodule's
    files are listed under its path), and which are source."""
    model_config = ConfigDict(frozen=True)

    root: pathlib.Path
    tracked: frozenset[RepoPath]

    @classmethod
    def of(cls, root: pathlib.Path = REPO) -> Tree:
        return cls(root=root, tracked=frozenset(RepoPath(p) for p in RepoTree(root).files()))

    @functools.cached_property
    def rule(self) -> SourceRule:
        return SourceRule(self.root)

    @functools.cached_property
    def sources(self) -> frozenset[RepoPath]:
        """Every tracked source file under a product root."""
        return frozenset(p for p in self.tracked
                         if pathlib.PurePosixPath(p).parts[0] in PRODUCT_ROOTS
                         and self.rule.is_source(p))

    def read(self, path: RepoPath) -> str:
        return (self.root / path).read_text(encoding="utf-8")


class Outside(RootModel[dict[RepoPath, int]]):
    """The source files outside the manifest, counted per top folder: only folders above zero,
    sorted. Also the shape of `tools/ci/quality/outside_baseline.json`."""

    @classmethod
    def of(cls, tree: Tree, manifest: Manifest) -> Outside:
        counts: dict[RepoPath, int] = {}
        for path in tree.sources - manifest.paths:
            top = SourceRule.top_folder(path)
            counts[top] = counts.get(top, 0) + 1
        return cls(dict(sorted(counts.items())))

    @classmethod
    def load(cls, path: pathlib.Path = OUTSIDE_BASELINE) -> Outside:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))

    def dump(self, path: pathlib.Path = OUTSIDE_BASELINE) -> None:
        path.write_text(json.dumps(dict(sorted(self.root.items())), indent=1) + "\n",
                        encoding="utf-8")

    @property
    def total(self) -> int:
        return sum(self.root.values())


class OutsideVerdict(BaseModel):
    """The tree's outside count judged against the floor. Empty lists mean green."""
    model_config = ConfigDict(frozen=True)

    rose: tuple[str, ...] = ()
    fell: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not (self.rose or self.fell)

    @classmethod
    def judge(cls, now: Outside, floor: Outside) -> OutsideVerdict:
        rose: list[str] = []
        fell: list[str] = []
        for top in sorted(set(now.root) | set(floor.root)):
            n, had = now.root.get(top, 0), floor.root.get(top, 0)
            if n > had:
                rose.append(f"ROSE {top}: {n} source files outside the manifest, floor {had}. "
                            "A new file joins tools/ci/quality/minimum_set.toml in the PR that writes it; "
                            "or it is not minimum, and is not written (plan §2.2, §11)")
            elif n < had:
                fell.append(f"FELL {top}: {had} -> {n}. {FALLEN}")
        return cls(rose=tuple(rose), fell=tuple(fell))


class EndToEnd:
    """The end-to-end test's class, read by AST: the one place the path is proved."""

    def __init__(self, tree: Tree) -> None:
        self.tree = tree

    @staticmethod
    def test_class(text: str) -> ast.ClassDef | None:
        """The `E2E_CLASS` defined at the top of `text`, or None when it defines none."""
        for node in ast.parse(text).body:
            match node:
                case ast.ClassDef(name=name) if name == E2E_CLASS:
                    return node
        return None

    @staticmethod
    def methods(cls_node: ast.ClassDef) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
        """The class's methods, in source order."""
        for node in cls_node.body:
            match node:
                case ast.FunctionDef() | ast.AsyncFunctionDef():
                    yield node

    @staticmethod
    def steps(cls_node: ast.ClassDef) -> tuple[str, ...]:
        """The class's method names, in source order."""
        return tuple(node.name for node in EndToEnd.methods(cls_node))

    @staticmethod
    def step_source(text: str, stage: Stage) -> str | None:
        """The whole source of the step named `stage`, or None when the class has none."""
        cls_node = EndToEnd.test_class(text)
        if cls_node is None:
            return None
        step = next((m for m in EndToEnd.methods(cls_node) if m.name == stage), None)
        return None if step is None else ast.get_source_segment(text, step, padded=True)

    @functools.cached_property
    def defined_in(self) -> tuple[RepoPath, ...]:
        """Every tracked Python file that defines `E2E_CLASS` at its top level."""
        out: list[RepoPath] = []
        for path in sorted(self.tree.tracked):
            if pathlib.PurePosixPath(path).suffix != PY_SUFFIX:
                continue
            text = self.tree.read(path)
            if E2E_CLASS in text and self.test_class(text) is not None:
                out.append(path)
        return tuple(out)

    def problems(self) -> list[str]:
        if E2E_PENDING is not None:
            return [f"{p} now defines {E2E_CLASS}: set E2E_PENDING to None in "
                    "tools/ci/quality/minimum_set.py so its steps are checked" for p in self.defined_in]
        if self.defined_in != (E2E_TEST,):
            return [f"{E2E_CLASS} is defined in {list(self.defined_in)}, not exactly at "
                    f"{E2E_TEST}: move E2E_TEST with it"]
        cls_node = self.test_class(self.tree.read(E2E_TEST))
        steps = self.steps(cls_node) if cls_node is not None else ()
        out = [f"{E2E_TEST}: {E2E_CLASS} has {steps.count(s)} steps named {s.value!r}, not one"
               for s in PATH_STAGES if steps.count(s) != 1]
        ordered = tuple(s for s in steps if s in PATH_STAGES)
        if not out and ordered != PATH_STAGES:
            out.append(f"{E2E_TEST}: the steps run {list(ordered)}, not the path's order "
                       f"{[s.value for s in PATH_STAGES]}")
        return out


class Checks:
    """Every check of plan §2.2 over the manifest and the tree, each returning its problems as
    sentences: empty means it holds."""

    def __init__(self, manifest: Manifest, tree: Tree) -> None:
        self.manifest, self.tree = manifest, tree

    def stage_keys(self) -> list[str]:
        listed = [s.key for s in self.manifest.stages]
        out = [f"Stage.{s.name} is not a stage of the manifest" for s in Stage if s not in listed]
        return out

    def untracked(self) -> list[str]:
        return [f"{f.path} is in the manifest and not tracked by git (moved or deleted?)"
                for f in self.manifest.files if f.path not in self.tree.tracked]

    def empty_stages(self) -> list[str]:
        out: list[str] = []
        for s in Stage:
            has = bool(self.manifest.files_of(s))
            if has and s in NOT_YET_WRITTEN:
                out.append(f"stage {s} has a file now: delete its NOT_YET_WRITTEN entry")
            elif not has and s not in NOT_YET_WRITTEN:
                out.append(f"stage {s} has no file in the manifest")
        return out

    def generated(self) -> list[str]:
        out: list[str] = []
        for f in self.manifest.of_kind(FileKind.GENERATED):
            if f.generator not in self.manifest.paths:
                out.append(f"{f.path}: its generator {f.generator} is not in the manifest")
            if f.test not in self.tree.tracked:
                out.append(f"{f.path}: its test {f.test} is not tracked")
        return out

    def end_to_end(self) -> list[str]:
        return EndToEnd(self.tree).problems()

    def all(self) -> Iterator[str]:
        yield from self.stage_keys()
        yield from self.untracked()
        yield from self.empty_stages()
        yield from self.generated()
        yield from self.end_to_end()


class Floor:
    """Writing the outside floor: lower only, or create when absent."""

    @staticmethod
    def write(now: Outside, path: pathlib.Path = OUTSIDE_BASELINE) -> tuple[bool, str]:
        if not path.exists():
            return False, f"{path} is absent; --write only lowers an existing floor (see --init)"
        verdict = OutsideVerdict.judge(now, Outside.load(path))
        if verdict.rose:
            return False, ("REFUSED: writing would raise the floor.\n" + "\n".join(verdict.rose))
        now.dump(path)
        return True, "\n".join(verdict.fell) or "the floor already matches the tree"

    @staticmethod
    def init(now: Outside, path: pathlib.Path = OUTSIDE_BASELINE) -> tuple[bool, str]:
        if path.exists():
            return False, f"{path} exists; use --write, which can only lower it"
        now.dump(path)
        return True, f"wrote {path}"


class FloorAction(StrEnum):
    """What a command line may do to a floor that only falls: this file's outside count, and
    `tools/ci/quality/minimum_shape.py`'s NOT_YET_SHAPED."""
    WRITE = "write"
    INIT = "init"

    @property
    def meaning(self) -> str:
        match self:
            case FloorAction.WRITE:
                return "lower the floor to the tree; refuses any raise"
            case FloorAction.INIT:
                return "create the floor from the tree when it is absent"

    @staticmethod
    def flags(ap: argparse.ArgumentParser) -> argparse._MutuallyExclusiveGroup:
        """`--write` and `--init`, one at most, as `dest="floor"`; the group, for more."""
        group = ap.add_mutually_exclusive_group()
        for action in FloorAction:
            group.add_argument(f"--{action}", dest="floor", action="store_const", const=action,
                               help=action.meaning)
        return group

    @staticmethod
    def said(ok: bool, message: str) -> int:
        print(message)
        return 0 if ok else 1


class Cli:
    """`python -m tools.ci.quality.minimum_set [--write | --init]`: the checks and the outside count."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
        FloorAction.flags(ap)
        args = ap.parse_args(argv)
        manifest, tree = Manifest.load(), Tree.of()
        now = Outside.of(tree, manifest)
        match args.floor:
            case FloorAction.WRITE:
                return FloorAction.said(*Floor.write(now))
            case FloorAction.INIT:
                return FloorAction.said(*Floor.init(now))
        problems = list(Checks(manifest, tree).all())
        print(f"manifest: {len(manifest.files)} files in {len(manifest.stages)} stages; "
              f"outside: {now.total} source files")
        if not OUTSIDE_BASELINE.exists():
            print(*problems, f"no floor at {OUTSIDE_BASELINE}; create it with --init", sep="\n")
            return 1
        verdict = OutsideVerdict.judge(now, Outside.load())
        for line in (*problems, *verdict.rose, *verdict.fell):
            print(line)
        return 0 if verdict.ok and not problems else 1


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
