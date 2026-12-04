"""THE REPOSITORY'S FILES THROUGH GIT — the one way a tool reads them, across a gitlink.

A repository may mount another as a git submodule, at a path that once held a folder. Every reader
of the filesystem keeps working, because the checkout serves the same bytes at the same path. A
reader of git does not: `ls-files`, `ls-tree`, `cat-file`, `show`, `archive`, `diff`, `grep` and
`log` stop at a gitlink, so a file of the submodule read that way vanishes, and some readers would
say so silently ("nothing changed", "unchanged", "cited nowhere"). Every git read of the
repository's files goes through `RepoTree`, which follows each gitlink into its submodule at the
commit the gitlink pins. A repository that uses it can hold every git read of its tree to it with a
check of its own.

WITHOUT A GITLINK, every method runs one git command and returns its bytes: `files()` is
`git ls-files -z` (with `--recurse-submodules`, which changes nothing
without a submodule); `read_all` is one `git cat-file --batch`; `archive` is `git archive`;
`changed` is `git diff --no-renames --name-only -z`; `dirty` is `git diff --quiet HEAD`;
`history` is `git log --format=%H -n <count>`; `grep` is `git grep`; `since` is `git diff
--name-status -M <commit>` with the untracked files of `git ls-files --others --exclude-standard`.
A gitlink adds a read in its submodule, and nothing else. `merge_base`, `parents`, `upstream`,
`branch` and `resolve` name commits and read no tree.

A MOUNT is a path whose files are read from one repository at one commit (`Mount`): a FOLDER of
this repository, read at the commit being read, or a GITLINK, read in the submodule's checkout at
the commit it pins. Its kind is parsed from the object type `git ls-tree` prints (`ObjectType`),
never decided by a string compare of ours. A commit pair can straddle the cut-over (the folder at
the old commit, the gitlink at the new): `changed` then compares the two listings by blob, which
is the content's hash in both repositories, and `history` compares the file's bytes.

A SUBMODULE THAT IS NOT CHECKED OUT cannot be read, and the read raises `CheckoutAbsent` naming the
command that fixes it. It never answers from what it can see: that is the silent miss this module
exists to remove.

Pathspecs are literal paths (git's `--literal-pathspecs`), so the same path means the same thing
in this repository and inside a submodule; `grep` alone passes its caller's arguments to git as
they are.
"""
from __future__ import annotations

import io
import pathlib
import subprocess
import tarfile
from collections.abc import Mapping, Sequence
from enum import IntEnum, StrEnum
from typing import NamedTuple

from regression_linter.config import Rename
from regression_linter.settings import REPO_TREE


class Renamed:
    """What a repository has renamed: folders, and the documents and files that carried a prefix in their own
    name. A commit from before a rename has the file under the name it had then (`before`), and a tool that reads
    two commits compares the same file by the name it has today (`today`)."""

    def __init__(self, renames: tuple[Rename, ...]) -> None:
        #: Oldest first: what a path began with, and what it begins with since.
        self.renames = renames

    def today(self, path: str) -> str:
        """The name a file has today, given the name it had at any commit."""
        for rename in self.renames:
            if path.startswith(rename.was):
                path = rename.now + path.removeprefix(rename.was)
        return path

    def before(self, path: str) -> tuple[str, ...]:
        """Every earlier name of a file, given today's: the latest first."""
        earlier: list[str] = []
        for rename in reversed(self.renames):
            if path.startswith(rename.now):
                path = rename.was + path.removeprefix(rename.now)
                earlier.append(path)
        return tuple(earlier)


class GitFailed(Exception):
    """git refused a read: an unknown revision, or a directory that is no repository."""


class CheckoutAbsent(Exception):
    """A gitlink's submodule is not checked out here, so its files cannot be read."""


class GrepRefused(Exception):
    """A grep of the working tree was asked for output it cannot carry across a submodule: no
    path to prefix (`-h`), or pathspecs, which are this repository's and not the submodule's."""


class ObjectType(StrEnum):
    """The type `git ls-tree` prints for an entry of a tree: a file, a directory or a gitlink."""
    BLOB = "blob"
    TREE = "tree"
    COMMIT = "commit"

    @property
    def mount(self) -> MountKind | None:
        """The mount an entry of this type is; None for a file."""
        match self:
            case ObjectType.BLOB:
                return None
            case ObjectType.TREE:
                return MountKind.FOLDER
            case ObjectType.COMMIT:
                return MountKind.GITLINK


class MountKind(StrEnum):
    """What a mount is at a commit, named by the object type of its entry."""
    FOLDER = ObjectType.TREE.value
    GITLINK = ObjectType.COMMIT.value


class Status(IntEnum):
    """The exit status of `git diff --quiet` and `git grep`: git's protocol, not ours. Anything
    else is a failure."""
    YES = 0
    NO = 1


class Mount(NamedTuple):
    """A path whose files are read from one repository at one commit: for a FOLDER, this repository
    at the commit being read; for a GITLINK, the submodule at the commit the gitlink pins."""
    path: str
    kind: MountKind
    commit: str


class Entry(NamedTuple):
    """One entry of `git ls-tree`: its mode, its object type and its object name."""
    mode: str
    type: ObjectType
    name: str


class ChangeKind(StrEnum):
    """What a change did to one path, by the letter `git diff --name-status` prints: git's
    protocol, not ours."""
    ADDED = "A"
    COPIED = "C"
    DELETED = "D"
    MODIFIED = "M"
    RENAMED = "R"
    TYPE = "T"
    UNMERGED = "U"

    @property
    def moved(self) -> bool:
        """Whether git prints the path it came from before the path it is at."""
        return self in (ChangeKind.RENAMED, ChangeKind.COPIED)


class Change(NamedTuple):
    """One path the working tree changed since a commit; `was` is where a rename or a copy came
    from, and None otherwise."""
    kind: ChangeKind
    path: str
    was: str | None = None


class RepoTree:
    """The files of the repository at `root`, read at a commit, from the index or from the working
    tree, across every gitlink. Every path given or returned is from `root`, with `/` between
    parts; `renames` are the repository's, oldest first."""

    #: `git grep`'s options that leave no path at the start of an output line.
    GREP_NO_PATH = REPO_TREE.repo_tree_grep_no_path
    #: Ends git's options; in `grep`, what follows the last one is pathspecs.
    END_OF_OPTIONS = REPO_TREE.repo_tree_end_of_options
    #: The mode git gives a gitlink in the index: git's protocol, not ours.
    GITLINK_MODE = REPO_TREE.repo_tree_gitlink_mode
    #: What `trailers` has git write before each commit and between two values, as git's format writes each, and
    #: as it reads back.
    COMMIT_MARK, COMMIT = "%x1e", "\x1e"
    VALUE_MARK, VALUE = "%x1f", "\x1f"

    def __init__(self, root: pathlib.Path, renames: tuple[Rename, ...] = ()) -> None:
        self.root = root
        self.renamed = Renamed(renames)

    def _git(self, args: Sequence[str], stdin: bytes = b"", ok: frozenset[int] = frozenset({0}),
             literal: bool = True) -> subprocess.CompletedProcess[bytes]:
        """`git -C <root> <args>`, pathspecs literal unless told otherwise; raises `GitFailed` with
        git's own words on an exit status not in `ok`."""
        done = subprocess.run(["git", *(("--literal-pathspecs",) if literal else ()),
                               "-C", str(self.root), *args],
                              input=stdin, capture_output=True, check=False)
        if done.returncode not in ok:
            raise GitFailed(f"git -C {self.root} {' '.join(args)}: "
                            f"{done.stderr.decode('utf-8', 'replace').strip()}")
        return done

    def _entries(self, sha: str, *paths: str, recursive: bool = True) -> dict[str, Entry]:
        """`git ls-tree` at `sha`, by path: every file and gitlink when `recursive`, else the
        entry of each path named."""
        args = ["ls-tree", "-z", "--full-tree", *(("-r",) if recursive else ()), sha, "--", *paths]
        entries: dict[str, Entry] = {}
        for line in self._git(args).stdout.decode("utf-8").split("\0"):
            if line:
                meta, path = line.split("\t", 1)
                mode, kind, name = meta.split(" ")
                entries[path] = Entry(mode, ObjectType(kind), name)
        return entries

    def mounts(self, sha: str) -> Mapping[str, Mount]:
        """Every gitlink in `sha`'s tree, by its path: what a read at `sha` must follow."""
        return {path: Mount(path, MountKind.GITLINK, entry.name)
                for path, entry in self._entries(sha).items()
                if entry.type.mount is MountKind.GITLINK}

    def mount(self, sha: str, path: str) -> Mount | None:
        """What the directory `path` is at `sha`: a FOLDER (its files read here, at `sha`), a
        GITLINK (read in the submodule, at its pin); None when `sha` has no directory there."""
        entry = self._entries(sha, path, recursive=False).get(path)
        kind = None if entry is None else entry.type.mount
        match kind:
            case MountKind.FOLDER:
                return Mount(path, kind, sha)
            case MountKind.GITLINK:
                return Mount(path, kind, entry.name)
            case None:
                return None

    def submodule(self, mount: Mount) -> RepoTree:
        """The checkout a GITLINK's files are read from. Raises `CheckoutAbsent` when it is not
        checked out here."""
        checkout = self.root / mount.path
        if not (checkout / ".git").exists():
            raise CheckoutAbsent(
                f"{mount.path} is a gitlink to {mount.commit} and is not checked out in {self.root}, "
                f"so its files cannot be read; run: git submodule update --init {mount.path}")
        return RepoTree(checkout)

    @staticmethod
    def inside(path: str, mount: str) -> str | None:
        """`path` from inside the directory `mount`: "" for `mount` itself; None when `path` is
        not in it."""
        if path == mount:
            return ""
        return path.removeprefix(mount + "/") if path.startswith(mount + "/") else None

    def _holding(self, path: str, mounts: Mapping[str, Mount]) -> Mount | None:
        """The gitlink `path` is at or inside; None when it is in this repository's own tree."""
        return next((m for m in mounts.values() if self.inside(path, m.path) is not None), None)

    def _index_gitlinks(self) -> tuple[Mount, ...]:
        """Every gitlink in the index (`git ls-files --stage`, mode 160000), at the commit it
        pins there."""
        staged = self._git(["ls-files", "-z", "--stage"]).stdout.decode("utf-8")
        found: list[Mount] = []
        for line in staged.split("\0"):
            if line:
                meta, path = line.split("\t", 1)
                mode, name, _stage = meta.split(" ")
                if mode == self.GITLINK_MODE:
                    found.append(Mount(path, MountKind.GITLINK, name))
        return tuple(found)

    def _require_checkouts(self) -> None:
        """Raise `CheckoutAbsent` for a gitlink in the index whose submodule is not checked out:
        what reads the working state through git would otherwise skip it without a word."""
        for mount in self._index_gitlinks():
            self.submodule(mount)

    def files(self, sha: str | None = None) -> tuple[str, ...]:
        """Every file at `sha`, or in the index when `sha` is None (`git ls-files`), with each
        gitlink replaced by its submodule's files under its path. Raises `CheckoutAbsent` for a
        gitlink whose submodule is not checked out, which git would list as one entry or not
        at all."""
        if sha is None:
            self._require_checkouts()
            listed = self._git(["ls-files", "-z", "--recurse-submodules"]).stdout.decode("utf-8")
            return tuple(p for p in listed.split("\0") if p)
        found: list[str] = []
        for path, entry in self._entries(sha).items():
            match entry.type.mount:
                case MountKind.GITLINK:
                    inner = self.submodule(Mount(path, MountKind.GITLINK, entry.name))
                    found.extend(f"{path}/{p}" for p in inner.files(entry.name))
                case MountKind.FOLDER | None:
                    found.append(path)
        return tuple(found)

    def read_all(self, sha: str, paths: Sequence[str]) -> Mapping[str, bytes]:
        """Each path's bytes at `sha`, through one `git cat-file --batch` per repository read; a
        path `sha` does not have is absent from the answer. A file of a folder renamed since `sha`
        (`Renamed`) is read under the name it had there, and answered under the name it was asked by."""
        found = dict(self._read_named(sha, paths))
        earlier = {before: p for p in paths if p not in found for before in self.renamed.before(p)}
        for before, data in self._read_named(sha, list(earlier)).items():
            found.setdefault(earlier[before], data)
        return {p: found[p] for p in paths if p in found}

    def _read_named(self, sha: str, paths: Sequence[str]) -> Mapping[str, bytes]:
        """Each path's bytes at `sha`, by the names `sha` has."""
        mounts = self.mounts(sha) if paths else {}
        found = dict(self._batch(sha, [p for p in paths if self._holding(p, mounts) is None]))
        for mount in mounts.values():
            within = {inner: p for p in paths if (inner := self.inside(p, mount.path))}
            if within:
                read = self.submodule(mount)._read_named(mount.commit, list(within))
                found.update((within[inner], data) for inner, data in read.items())
        return {p: found[p] for p in paths if p in found}

    def _batch(self, sha: str, paths: Sequence[str]) -> Mapping[str, bytes]:
        """`git cat-file --batch` of each `<sha>:<path>`, in this repository alone."""
        if not paths:
            return {}
        out = self._git(["cat-file", "--batch"],
                        stdin="".join(f"{sha}:{p}\n" for p in paths).encode("utf-8")).stdout
        found: dict[str, bytes] = {}
        at = 0
        for path in paths:
            end = out.index(b"\n", at)
            header = out[at:end].split()
            at = end + 1
            if header[-1] == b"missing":
                continue
            size = int(header[2])
            found[path] = out[at:at + size]
            at += size + 1
        return found

    def read(self, sha: str, path: str) -> bytes | None:
        """One file's bytes at `sha`; None when `sha` does not have it."""
        return self.read_all(sha, [path]).get(path)

    def archive(self, sha: str, into: pathlib.Path) -> None:
        """Write `sha`'s tree into the directory `into` (`git archive`), and each gitlink's tree at
        its pin under its path."""
        tar = self._git(["archive", sha]).stdout
        with tarfile.open(fileobj=io.BytesIO(tar)) as opened:
            opened.extractall(into, filter="data")
        for mount in self.mounts(sha).values():
            self.submodule(mount).archive(mount.commit, into / mount.path)

    def changed(self, old: str, new: str, paths: Sequence[str]) -> tuple[str, ...]:
        """Every file under `paths` (all of them when empty) that differs between the two commits'
        trees, in path order; a rename is the old path and the new one (`git diff --no-renames
        --name-only`). A file of a folder renamed whole (`Renamed`) is one file, by the name it has
        today, and is listed when its bytes differ. Inside a gitlink the submodule is compared
        between the two pins; a mount that is a folder at one commit and a gitlink at the other is
        compared file by file, by blob."""
        listed = self._changed_named(old, new, [*paths, *(was for p in paths for was in self.renamed.before(p))])
        names: dict[str, set[str]] = {}
        for path in listed:
            names.setdefault(self.renamed.today(path), set()).add(path)
        moved = [path for path, under in names.items() if under != {path}]
        before, after = self.read_all(old, moved), self.read_all(new, moved)
        return tuple(sorted(p for p in names if p not in before or p not in after or before[p] != after[p]))

    def _changed_named(self, old: str, new: str, paths: Sequence[str]) -> tuple[str, ...]:
        """The files that differ between the two commits, by the names the commits have."""
        mounts = {**self.mounts(old), **self.mounts(new)}
        listed = self._git(["diff", "--no-renames", "--name-only", "-z", old, new, "--", *paths])
        found = [p for p in listed.stdout.decode("utf-8").split("\0")
                 if p and self._holding(p, mounts) is None]
        if not mounts:
            return tuple(found)
        for at in mounts:
            specs = self._pathspecs_inside(at, paths)
            if specs:
                found.extend(f"{at}/{p}" for p in self._changed_inside(at, old, new, specs))
        return tuple(sorted(found))

    def since(self, base: str) -> tuple[Change, ...]:
        """Every path the working tree changed since the commit `base`, staged or not, renames
        found (`git diff --name-status -M`), and each file git neither tracks nor ignores as
        ADDED (`git ls-files --others --exclude-standard`). Inside a gitlink, its checkout against
        the commit `base` pins there; a gitlink that was not one at `base` has every file MODIFIED,
        since no pair of commits compares it."""
        gitlinks = self._index_gitlinks()
        for mount in gitlinks:
            self.submodule(mount)
        listed = self._git(["diff", "--name-status", "-M", "-z", base]).stdout.decode("utf-8")
        words = [w for w in listed.split("\0") if w]
        found: list[Change] = []
        while words:
            kind = ChangeKind(words.pop(0)[0])
            was = words.pop(0) if kind.moved else None
            found.append(Change(kind, words.pop(0), was))
        others = self._git(["ls-files", "-z", "--others", "--exclude-standard"]).stdout.decode("utf-8")
        found += [Change(ChangeKind.ADDED, p) for p in others.split("\0") if p]
        found = [c for c in found if c.path not in {m.path for m in gitlinks}]
        for mount in gitlinks:
            then, inner = self.mount(base, mount.path), self.submodule(mount)
            if then is None or then.kind is not MountKind.GITLINK:
                found += [Change(ChangeKind.MODIFIED, f"{mount.path}/{p}") for p in inner.files()]
                continue
            for c in inner.since(then.commit):
                was = None if c.was is None else f"{mount.path}/{c.was}"
                found.append(Change(c.kind, f"{mount.path}/{c.path}", was))
        return tuple(found)

    def merge_base(self, one: str, other: str) -> str | None:
        """The best common ancestor of two commits; None when they share none."""
        done = self._git(["merge-base", one, other], ok=frozenset(Status))
        return done.stdout.decode("utf-8").strip() or None

    def parents(self, rev: str) -> tuple[str, ...]:
        """The parents of the commit `rev` names, first parent first."""
        listed = self._git(["rev-list", "--parents", "-n", "1", rev]).stdout.decode("utf-8").split()
        return tuple(listed[1:])

    def trailers(self, base: str, head: str, key: str) -> tuple[tuple[str, ...], ...]:
        """Read one trailer's values in each commit after a base up to a head, merges left out, by git's own trailer
        reading.

        Args:
            base: The commit before the first read.
            head: The last commit read.
            key: The trailer's key (`Co-Authored-By`).

        Returns:
            Each commit's values of that trailer, newest commit first; none for a commit without it.
        """
        form = f"--format={self.COMMIT_MARK}%(trailers:key={key},valueonly,separator={self.VALUE_MARK})"
        span = f"{base}..{head}"
        written = self._git(["log", "--no-merges", form, span]).stdout.decode("utf-8")
        commits = written.split(self.COMMIT)[1:]
        values = [commit.strip().split(self.VALUE) for commit in commits]
        found = [tuple(filter(None, each)) for each in values]
        return tuple(found)

    def upstream(self) -> str | None:
        """The branch the checked-out branch tracks (`@{upstream}`); None when it tracks none."""
        done = self._git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
                         ok=frozenset({0, 128}))
        return done.stdout.decode("utf-8").strip() or None

    def branch(self) -> str | None:
        """The checked-out branch's name; None on a detached HEAD."""
        done = self._git(["symbolic-ref", "--quiet", "--short", "HEAD"], ok=frozenset(Status))
        return done.stdout.decode("utf-8").strip() or None

    def resolve(self, rev: str) -> str | None:
        """The full name of the commit `rev` names; None when it names none here."""
        done = self._git(["rev-parse", "--verify", "--quiet", rev + "^{commit}"], ok=frozenset(Status))
        return done.stdout.decode("utf-8").strip() or None

    def _pathspecs_inside(self, mount: str, paths: Sequence[str]) -> tuple[str, ...]:
        """`paths` as pathspecs inside the directory `mount`: ("",), all of it, when there are none
        or one is at or above it; the rest of each path that is inside it; () when none reaches."""
        if not paths or any(self.inside(mount, p) is not None for p in paths):
            return ("",)
        return tuple(rest for p in paths if (rest := self.inside(p, mount)) is not None)

    def _changed_inside(self, at: str, old: str, new: str, specs: Sequence[str]) -> tuple[str, ...]:
        """The files that differ inside the mount at `at`, as paths from inside it."""
        before, after = self.mount(old, at), self.mount(new, at)
        both = (before.kind if before else None, after.kind if after else None)
        match both:
            case (MountKind.GITLINK, MountKind.GITLINK):
                return self.submodule(after).changed(before.commit, after.commit,
                                                     [s for s in specs if s])
            case _:
                left, right = self._listing(before), self._listing(after)
                return tuple(p for p in sorted({*left, *right}) if left.get(p) != right.get(p)
                             and any(self.inside(p, s) is not None or not s for s in specs))

    def _listing(self, mount: Mount | None) -> Mapping[str, Entry]:
        """Every file of a mount, from inside it, with its mode and blob; empty for no mount."""
        if mount is None:
            return {}
        match mount.kind:
            case MountKind.FOLDER:
                return {p.removeprefix(mount.path + "/"): e
                        for p, e in self._entries(mount.commit, mount.path).items()}
            case MountKind.GITLINK:
                return self.submodule(mount)._entries(mount.commit)

    def dirty(self, path: str) -> bool:
        """Whether the working tree's copy of `path` differs from HEAD's (`git diff --quiet HEAD`).
        Inside a gitlink, HEAD's copy is the file at the commit HEAD pins."""
        mount = self._holding(path, self.mounts("HEAD"))
        tree, base, rest = ((self, "HEAD", path) if mount is None else
                            (self.submodule(mount), mount.commit, self.inside(path, mount.path)))
        done = tree._git(["diff", "--quiet", base, "--", *([rest] if rest else [])],
                         ok=frozenset(Status))
        return Status(done.returncode) is Status.NO

    def history(self, path: str, count: int, rev: str = "HEAD") -> tuple[str, ...]:
        """The last `count` commits of this repository reachable from `rev` that changed `path`,
        newest first (`git log --format=%H -n <count> <rev> -- <path>`). For a path inside a
        gitlink at `rev`, or in a folder that was renamed (`Renamed`), a commit counts when the
        file's bytes differ from its first parent's: so a commit that moved the pin and the file
        with it, and one that changed it while it was a folder, both count, and one that only
        renamed its folder does not."""
        mount = self._holding(path, self.mounts(rev))
        earlier = self.renamed.before(path)
        if mount is None and not earlier:
            listed = self._git(["log", "--format=%H", "-n", str(count), rev, "--", path])
            return tuple(listed.stdout.decode("utf-8").split())
        listed = self._git(["log", "--format=%H %P", rev, "--", path, *([mount.path] if mount else earlier)])
        found: list[str] = []
        for line in listed.stdout.decode("utf-8").splitlines():
            commit, *parents = line.split()
            before = self.read(parents[0], path) if parents else None
            if self.read(commit, path) != before:
                found.append(commit)
                if len(found) == count:
                    break
        return tuple(found)

    def grep(self, args: Sequence[str], untracked: bool = False) -> str:
        """`git grep <args>`'s output, paths from `root`; "" when nothing matches. Over every
        tracked file, each gitlink's at its checkout's index (`--recurse-submodules`); with
        `untracked`, over the working tree's files that are not ignored (`--untracked`), which git
        will not do across a submodule, so each checkout is grepped on its own and its paths
        prefixed. `args` are git's own and are passed as they are: pathspec magic included.
        Raises `CheckoutAbsent` for a submodule that is not checked out."""
        self._require_checkouts()
        if not untracked:
            return self._git(["grep", "--recurse-submodules", *args], ok=frozenset(Status),
                             literal=False).stdout.decode("utf-8")
        if self.GREP_NO_PATH & set(args) or self.END_OF_OPTIONS in args:
            raise GrepRefused(f"git grep --untracked {' '.join(args)}: across a submodule its "
                              "output needs a path on every line and no pathspec")
        out = [self._git(["grep", "--untracked", *args], ok=frozenset(Status),
                         literal=False).stdout.decode("utf-8")]
        for mount in self.mounts("HEAD").values():
            inner = self.submodule(mount).grep(args, untracked=True)
            out.append("".join(f"{mount.path}/{line}\n" for line in inner.splitlines()))
        return "".join(out)
