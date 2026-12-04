"""THE PUBLISHED VAULT AGAINST THE PROTOCOL — can the Vault the local server offers read what it sends?

2026-11-20: the local server began sending `trust.logged` in `GET /api/mirror/home` (transparency
log PR c). The Vault published to it was 0.87.1, built before that, and its closed parser of the
trust anchors (`TrustAnchors(json:)`, `try f.done()`) refused the whole home answer: the Vault said
the server was unreachable, never offered "Create encryption key", and the owner was stuck on the
download page for hours, until 0.87.2 was published. Nothing said the published Vault was older
than the protocol the deployed server spoke.

THE PROPERTY: the Vault the owner runs can read every protocol model the deployed server sends.
After every apply of the local system (`prototypes/local/system.sh`, `apply_system`)
this compares the protocol surface at the commit the published Vault was built from with the
surface at this checkout's HEAD, which the apply deployed, and WARNS when they differ.

THE COMMIT the published Vault was built from is `source_commit` in the local releases folder's
`latest.json`. `publish-vault.sh` writes it from what `build_app.sh` stamped into the app
(`INGESTSCALE_COMMIT`), not from the checkout's HEAD at publishing: 0.87.2 was built at 7cb98c10e
and published after a merge. Every reader of `latest.json` ignores a field it does not use: the
Vault's updater (`parseUpdateManifest`, Updates.swift), the homeserver's feed (`_Manifest`,
matterboard_release_feed.py) and the minimum server's (`PublishedManifest`, a `Body`, domains.py),
both `extra="ignore"`.

THE SURFACE is derived from the checkout, never listed (`ProtocolSurface`):

  * every file under `prototypes/app/Sources/MatterBoardSealed/`: the closed models
    the Vault parses every answer of the server and the node with;
  * every vectors file the Vault is held to. `prototypes/node/vectors/` holds what
    each implementation of the protocol checks itself against (the node's README); the files the
    Vault checks itself against are the ones a test of the Vault
    (`prototypes/app/tests/**/*.swift`) names by its path. A vectors file no Vault test
    names is another implementation's contract (the pipe check's personal types, the web's
    tools), and a change to it changes nothing the Vault parses. A test that names the vectors
    folder where no vectors file follows fails the derivation, so a path built at run time cannot
    take a file out of the surface without a word.

A WARNING, NEVER A GATE (Aaron: a local deploy needs no gate; attestation is displayed, not
enforced). The apply is done when this runs, and `system.sh` ignores the exit status: 1 when it
warned, 0 when it did not. A comparison it cannot make (no commit recorded, a commit this checkout
does not hold) is a warning too, since silence would claim a match nobody checked. Nothing
published is one plain line, so a wrong path is seen rather than passing quietly.

WHAT IT DOES NOT SEE: a change to what the server sends that touches neither the Vault's parsers
nor the vectors it is held to (then no implementation was told of it either); uncommitted changes
in the checkout that deployed (HEAD is compared); and a Vault built from a checkout with
uncommitted changes, which `build_app.sh` stamps with its HEAD alone.

    prototypes/server/.venv/bin/python -m tools.ci.quality.vault_protocol \\
        --published ~/.matterboard-local/releases/latest.json

Nothing here imports the code it compares: it reads files and asks git, through `RepoTree`
for the trees.
"""
from __future__ import annotations

import argparse
import pathlib
import shlex
import subprocess
import sys
from collections.abc import Iterator, Sequence
from enum import StrEnum
from typing import ClassVar, NewType

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from tools.ci.readers.repo_tree import RepoTree
from tools.ci.root import REPO

#: A path from the repo root, with `/` between parts.
RepoPath = NewType("RepoPath", str)
#: A commit's full name, forty hex.
Commit = NewType("Commit", str)

#: The closed models the Vault parses the server's and the node's answers with.
SEALED = RepoPath("prototypes/app/Sources/MatterBoardSealed")
#: The Vault's tests: the vectors files they name are the ones the Vault is held to.
VAULT_TESTS = RepoPath("prototypes/app/tests")
#: The node's vectors, which every implementation of the protocol checks itself against.
VECTORS = RepoPath("prototypes/node/vectors")
#: The local system's scripts, where the publish commands start.
LOCAL = RepoPath("prototypes/local")
#: Where a test of the Vault names a file from: `prototypes/`, which the tests find from their own
#: file (`Repo.prototypes`, MatterBoardSealedTests/Support.swift).
NAMED_FROM = "prototypes/"


class Outcome(StrEnum):
    """What the comparison found."""
    NOTHING_PUBLISHED = "nothing_published"  # no latest.json: one plain line
    UNREADABLE = "unreadable"                # latest.json names no commit: a warning
    COMMIT_UNKNOWN = "commit_unknown"        # a commit this checkout does not hold: a warning
    SAME = "same"                            # the surface is the same: silent
    CHANGED = "changed"                      # the surface changed: a warning with the files

    @property
    def warns(self) -> bool:
        """Whether the finding is a warning, printed loud on standard error."""
        match self:
            case Outcome.UNREADABLE | Outcome.COMMIT_UNKNOWN | Outcome.CHANGED:
                return True
            case Outcome.NOTHING_PUBLISHED | Outcome.SAME:
                return False


class PublishedVault(BaseModel):
    """The local releases folder's `latest.json`: the two fields this reads. The rest is the
    updater's (`file`, `sha256`, `dmg`, ...)."""
    model_config = ConfigDict(extra="ignore", frozen=True)

    version: str
    #: What `build_app.sh` stamped into the app, as `publish-vault.sh` recorded it: a commit's
    #: name in hex, short or full.
    source_commit: str = Field(pattern="^[0-9a-f]{7,40}$")


class SurfaceUnresolved(Exception):
    """The surface cannot be derived: a test of the Vault names the vectors folder where no vectors
    file follows, or a side of the surface is empty."""


class CommandsMissing(Exception):
    """README.md holds no command block under the publish heading, so a warning would say what
    is wrong and not what to do."""


class ProtocolSurface(BaseModel):
    """What the Vault parses the server's and the node's answers with, at a checkout."""
    model_config = ConfigDict(frozen=True)

    #: The vectors files the Vault's tests name, from the repo root.
    vectors: tuple[RepoPath, ...]

    @classmethod
    def derive(cls, repo: pathlib.Path) -> ProtocolSurface:
        """The surface of the checkout at `repo`. Raises `SurfaceUnresolved` when a test names the
        vectors folder where no vectors file follows, or either side of the surface is empty."""
        if not any((repo / SEALED).rglob("*.swift")):
            raise SurfaceUnresolved(f"{SEALED} holds no Swift file: the Vault's parsers moved")
        folder = repo / VECTORS
        files = [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()]
        named = VECTORS.removeprefix(NAMED_FROM) + "/"
        held: set[str] = set()
        for test in sorted((repo / VAULT_TESTS).rglob("*.swift")):
            text = test.read_text(encoding="utf-8")
            for at in cls._after(text, named):
                found = [f for f in files if text.startswith(f, at)]
                if not found:
                    raise SurfaceUnresolved(
                        f"{test.relative_to(repo).as_posix()} names {named} followed by "
                        f"{text[at:at + 40]!r}, which is no file in {VECTORS}: name the file "
                        "whole, so the Vault's surface holds it")
                held.add(max(found, key=len))
        if not held:
            raise SurfaceUnresolved(f"no test under {VAULT_TESTS} names a file in {VECTORS}")
        return cls(vectors=tuple(RepoPath(f"{VECTORS}/{f}") for f in sorted(held)))

    @staticmethod
    def _after(text: str, needle: str) -> Iterator[int]:
        """The offset just past each occurrence of `needle` in `text`."""
        at = text.find(needle)
        while at >= 0:
            yield at + len(needle)
            at = text.find(needle, at + 1)

    @property
    def pathspecs(self) -> tuple[RepoPath, ...]:
        """The paths to compare: the parsers' folder, whole, and each vectors file."""
        return (SEALED, *self.vectors)


class Git:
    """A checkout's history, asked of git; its trees read through `RepoTree`, which follows a
    gitlink into its submodule at its pin."""

    def __init__(self, repo: pathlib.Path) -> None:
        self.repo = repo
        self.tree = RepoTree(repo)

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)

    def find(self, name: str) -> Commit | None:
        """The commit `name` names, in full; None when this checkout holds no commit by it."""
        done = self._run("rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}")
        if done.returncode == 1 and not done.stdout:
            return None
        done.check_returncode()
        return Commit(done.stdout.strip())

    def resolve(self, name: str) -> Commit:
        """The commit `name` names, in full; git's own error when there is none."""
        done = self._run("rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}")
        done.check_returncode()
        return Commit(done.stdout.strip())

    def changed(self, old: Commit, new: Commit, paths: Sequence[RepoPath]) -> tuple[RepoPath, ...]:
        """Every file under `paths` that differs between the two commits' trees, inside a gitlink
        too, and across a folder that became one (`RepoTree.changed`); a rename is the old path and
        the new one."""
        return tuple(RepoPath(p) for p in self.tree.changed(old, new, paths))


class PublishCommands(BaseModel):
    """The commands that build the local Vault and publish it, as README.md gives them under
    `HEADING`, after a `cd` to where they start."""
    model_config = ConfigDict(frozen=True)

    HEADING: ClassVar[str] = "### Publish it to the local download page"
    #: A Markdown code block's indent.
    INDENT: ClassVar[str] = "    "

    lines: tuple[str, ...]

    @classmethod
    def read(cls, repo: pathlib.Path) -> PublishCommands:
        """The first code block under `HEADING` in the checkout's README.md. Raises
        `CommandsMissing` when the heading or its block is gone."""
        readme = repo / LOCAL / "README.md"
        text = readme.read_text(encoding="utf-8").splitlines()
        if cls.HEADING not in text:
            raise CommandsMissing(f"{readme} has no {cls.HEADING!r}")
        block: list[str] = []
        for line in text[text.index(cls.HEADING) + 1:]:
            if line.startswith(cls.INDENT):
                block.append(line.removeprefix(cls.INDENT))
            elif block or line.startswith("#"):
                break
        if not block:
            raise CommandsMissing(f"{readme} has no command block under {cls.HEADING!r}")
        return cls(lines=(f"cd {shlex.quote(str(repo / LOCAL))}", *block))


class Finding(BaseModel):
    """What the comparison found, and the lines to print for it."""
    model_config = ConfigDict(frozen=True)

    outcome: Outcome
    lines: tuple[str, ...]
    #: The files that differ, for CHANGED.
    changed: tuple[RepoPath, ...] = ()


class PublishedVaultCheck:
    """The published local Vault against the protocol of the checkout that deployed the server."""

    #: The 2026-11-20 incident, as the warning tells it.
    WHY: ClassVar[tuple[str, ...]] = (
        "A Vault that cannot parse an answer refuses all of it: on 2026-11-20 the server began",
        "sending `trust.logged`, the published 0.87.1 refused the home answer, said the server was",
        "unreachable, and never offered \"Create encryption key\".",
    )

    def __init__(self, repo: pathlib.Path, commands: PublishCommands) -> None:
        self.repo = repo
        self.git = Git(repo)
        self.commands = commands

    def judge(self, latest: pathlib.Path, head: str = "HEAD") -> Finding:
        """Compare the Vault `latest` names with the checkout at `head`."""
        if not latest.is_file():
            return Finding(outcome=Outcome.NOTHING_PUBLISHED, lines=(
                f"no Vault is published to the local server ({latest}): nothing to compare",))
        try:
            published = PublishedVault.model_validate_json(latest.read_bytes())
        except ValidationError:
            return self._warning(Outcome.UNREADABLE, (
                f"{latest} does not name the commit the published Vault was built from",
                "(`source_commit`, which publish-vault.sh records), so its protocol cannot be",
                "compared with the server's.",
            ))
        built = self.git.find(published.source_commit)
        if built is None:
            return self._warning(Outcome.COMMIT_UNKNOWN, (
                f"It is {published.version}, built from {published.source_commit}, a commit this "
                "checkout does not hold,",
                "so its protocol cannot be compared with the server's.",
            ))
        deployed = self.git.resolve(head)
        changed = self.git.changed(built, deployed, ProtocolSurface.derive(self.repo).pathspecs)
        if not changed:
            return Finding(outcome=Outcome.SAME, lines=())
        return self._warning(Outcome.CHANGED, (
            f"It is {published.version}, built from {built[:9]}; the server was deployed from "
            f"{deployed[:9]}. Between them",
            "the protocol the Vault parses with changed:",
            *(f"  {path}" for path in changed),
        ), changed)

    def _warning(self, outcome: Outcome, reason: tuple[str, ...],
                 changed: tuple[RepoPath, ...] = ()) -> Finding:
        return Finding(outcome=outcome, changed=changed, lines=(
            "",
            "WARNING: the Vault published to the local server may not read what this server sends.",
            *(f"  {line}" for line in (*reason, *self.WHY)),
            "  Build and publish it from this checkout (README.md, "
            f"{PublishCommands.HEADING.lstrip('# ')!r}):",
            "",
            *(f"    {line}" for line in self.commands.lines),
            "",
            "  A warning, not a gate: the apply is done (tools/ci/quality/vault_protocol.py).",
            "",
        ))


class Cli:
    """`python -m tools.ci.quality.vault_protocol --published <latest.json>`: the comparison, said."""

    @staticmethod
    def main(argv: Sequence[str]) -> int:
        ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
        ap.add_argument("--published", type=pathlib.Path, required=True,
                        help="the local releases folder's latest.json")
        args = ap.parse_args(argv)
        finding = PublishedVaultCheck(REPO, PublishCommands.read(REPO)).judge(args.published)
        if finding.lines:
            print(*finding.lines, sep="\n", file=sys.stderr if finding.outcome.warns else sys.stdout)
        return 1 if finding.outcome.warns else 0


if __name__ == "__main__":
    sys.exit(Cli.main(sys.argv[1:]))
