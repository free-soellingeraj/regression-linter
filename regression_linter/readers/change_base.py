"""THE BASE A CHANGE IS MEASURED FROM, and what the change is since it.

Every tool that judges a change needs the same two answers, so they are written here once: which
commit the change started from, and which paths it changed since then.

THE BASE. `ref` is the branch a repository's work is cut from and merged into (`Repository.base`). A
change in the working tree started at its merge-base with it (`fork_point`). A commit started at its
first parent when it is a merge; otherwise at its merge-base with the branch it came from, which is
the branch it tracks when that is another branch, and `ref` when it tracks none or only its own copy
on a remote; and at its first parent when that merge-base is the commit itself, as on the base
branch's own tip (`of_commit`). Every tool takes `--base` to say otherwise.

Every git read goes through `repo_tree.py`.
"""
from __future__ import annotations

from regression_linter.readers.repo_tree import Change, RepoTree

#: What separates a remote's name from its branch's in `<remote>/<branch>`.
REMOTE_SEPARATOR = "/"


class NoBase(Exception):
    """No commit to measure from: the base branch is absent here, or the commit has no parent."""


class ChangeBase:
    """The base of a change, and the change since it, in one repository."""

    def __init__(self, tree: RepoTree, ref: str) -> None:
        self.tree, self.ref = tree, ref

    def fork_point(self) -> str:
        """Where the working tree's change started: HEAD's merge-base with the base branch."""
        found = self.tree.merge_base("HEAD", self.ref) if self.tree.resolve(self.ref) else None
        if found is None:
            raise NoBase(f"{self.ref} is not a commit here, or shares no history with HEAD: "
                         "fetch it, or pass --base")
        return found

    def came_from(self) -> str:
        """The branch the checked-out branch was cut from: the one it tracks, unless that is its
        own copy on a remote, and else the base branch."""
        upstream, branch = self.tree.upstream(), self.tree.branch()
        if upstream is None or branch is None or upstream.split(REMOTE_SEPARATOR, 1)[-1] == branch:
            return self.ref
        return upstream

    def of_commit(self, rev: str = "HEAD") -> str:
        """Where the commit `rev` started: its first parent if it is a merge, else its merge-base
        with the branch it came from, else (on that branch's own tip) its first parent."""
        parents = self.tree.parents(rev)
        if len(parents) > 1:
            return parents[0]
        origin = self.came_from()
        found = self.tree.merge_base(rev, origin) if self.tree.resolve(origin) else None
        if found is not None and found != self.tree.resolve(rev):
            return found
        if not parents:
            raise NoBase(f"{rev} has no parent and {origin} gives it no base: pass --base")
        return parents[0]

    def changes(self, base: str | None = None) -> tuple[Change, ...]:
        """What the working tree changed since `base`, or since `fork_point` when none is given."""
        return self.tree.since(self.fork_point() if base is None else base)
