"""`repo_tree.py` follows a real gitlink into its submodule, at the commit it pins.

Two throwaway repositories in a temporary folder: a LIBRARY, and an APP that holds the library's
tree first as a folder (`lib/`, the era before the cut-over) and then as a real submodule at the
same path, pinned to one library commit and then bumped to the next. Every method of `RepoTree` is
held in both eras and across the move, and each case that git alone gets wrong is shown wrong first,
so the test proves the gap it closes rather than a behaviour git already had.
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
from typing import NamedTuple

import pytest

from regression_linter.config import Rename
from regression_linter.readers.repo_tree import (
    CheckoutAbsent, GrepRefused, Mount, MountKind, Renamed, RepoTree,
)

#: What every git command of the setup runs with: no hooks, no signing, an author, and a local
#: path allowed as a submodule's URL.
SETUP = ("-c", "user.name=test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
         "-c", "protocol.file.allow=always", "-c", "init.defaultBranch=main")
MOD = "pkg/mod.py"
VECTOR = "vectors/a.json"
README = "README.md"
#: A made-up rename of a folder, as a repository would hand it.
RENAME = Rename(was="services/store/", now="services/shop/")


class Commits(NamedTuple):
    """The app repository's history: the folder era, the cut-over, the bump."""
    folder: str    # lib/ is a folder holding the library tree at P1
    cutover: str   # lib/ is a gitlink to P1, the same bytes
    bump: str      # lib/ is a gitlink to P2, where vectors/a.json changed
    p1: str
    p2: str


class Repos:
    """The two repositories, built once."""

    def __init__(self, root: pathlib.Path) -> None:
        self.library = root / "library"
        self.app = root / "app"
        self.library.mkdir()
        self.app.mkdir()

    @staticmethod
    def git(where: pathlib.Path, *args: str) -> str:
        return subprocess.run(["git", *SETUP, "-C", str(where), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, where: pathlib.Path, message: str) -> str:
        self.git(where, "add", "-A")
        self.git(where, "commit", "-q", "-m", message)
        return self.git(where, "rev-parse", "HEAD")

    @staticmethod
    def write(at: pathlib.Path, files: dict[str, str]) -> None:
        for path, text in files.items():
            (at / path).parent.mkdir(parents=True, exist_ok=True)
            (at / path).write_text(text, encoding="utf-8")

    def build(self) -> Commits:
        library_files = {MOD: "VERSION = 1\n", VECTOR: '{"v": 1}\n', README: "the lib: needle\n"}
        self.git(self.library, "init", "-q")
        self.write(self.library, library_files)
        p1 = self.commit(self.library, "P1")
        self.write(self.library, {VECTOR: '{"v": 2}\n'})
        p2 = self.commit(self.library, "P2")

        self.git(self.app, "init", "-q")
        self.write(self.app, {"app.py": "needle = 'app'\n"})
        self.write(self.app / "lib", library_files)
        folder = self.commit(self.app, "the lib as a folder")

        self.git(self.app, "rm", "-r", "-q", "lib")
        shutil.rmtree(self.app / "lib", ignore_errors=True)
        self.git(self.app, "submodule", "add", "-q", str(self.library), "lib")
        self.git(self.app / "lib", "checkout", "-q", p1)
        cutover = self.commit(self.app, "the lib as a submodule at P1")

        self.git(self.app / "lib", "checkout", "-q", p2)
        bump = self.commit(self.app, "bump the lib to P2")
        return Commits(folder, cutover, bump, p1, p2)


@pytest.fixture(scope="module")
def repos(tmp_path_factory: pytest.TempPathFactory) -> tuple[Repos, Commits]:
    built = Repos(tmp_path_factory.mktemp("repo-tree"))
    return built, built.build()


@pytest.fixture(scope="module")
def tree(repos: tuple[Repos, Commits]) -> RepoTree:
    return RepoTree(repos[0].app)


def lib(path: str) -> str:
    return f"lib/{path}"


# --- the gap: git alone stops at the gitlink ----------------------------------------------------

def test_git_alone_does_not_see_inside_the_gitlink(repos: tuple[Repos, Commits]) -> None:
    """What every case below closes, shown on these repositories."""
    built, at = repos
    assert built.git(built.app, "ls-tree", "-r", "--name-only", at.bump) == ".gitmodules\napp.py\nlib"
    assert built.git(built.app, "diff", "--name-only", at.cutover, at.bump, "--", lib(VECTOR)) == ""
    assert built.git(built.app, "ls-files", "--", lib(MOD)) == ""


# --- mounts ---------------------------------------------------------------------------------------

def test_mounts_in_both_eras(tree: RepoTree, repos: tuple[Repos, Commits]) -> None:
    at = repos[1]
    assert tree.mounts(at.folder) == {}
    assert tree.mounts(at.cutover) == {"lib": Mount("lib", MountKind.GITLINK, at.p1)}
    assert tree.mounts(at.bump) == {"lib": Mount("lib", MountKind.GITLINK, at.p2)}
    assert tree.mount(at.folder, "lib") == Mount("lib", MountKind.FOLDER, at.folder)
    assert tree.mount(at.bump, "lib") == Mount("lib", MountKind.GITLINK, at.p2)
    assert tree.mount(at.bump, "absent") is None


# --- files ----------------------------------------------------------------------------------------

def test_files_at_a_commit_follow_the_gitlink(tree: RepoTree, repos: tuple[Repos, Commits]) -> None:
    at = repos[1]
    libs = {lib(MOD), lib(VECTOR), lib(README)}
    assert set(tree.files(at.folder)) == {"app.py", *libs}
    assert set(tree.files(at.cutover)) == {".gitmodules", "app.py", *libs}
    assert "lib" not in tree.files(at.bump)


def test_files_in_the_index_follow_the_gitlink(tree: RepoTree) -> None:
    assert set(tree.files()) == {".gitmodules", "app.py", lib(MOD), lib(VECTOR), lib(README)}


# --- read -----------------------------------------------------------------------------------------

def test_read_follows_the_gitlink_at_its_pin(tree: RepoTree, repos: tuple[Repos, Commits]) -> None:
    at = repos[1]
    assert tree.read(at.folder, lib(VECTOR)) == b'{"v": 1}\n'
    assert tree.read(at.cutover, lib(VECTOR)) == b'{"v": 1}\n', "the pin is P1, not the checkout"
    assert tree.read(at.bump, lib(VECTOR)) == b'{"v": 2}\n'
    assert tree.read(at.bump, lib("absent.txt")) is None
    assert tree.read(at.bump, "lib") is None, "a gitlink is not a file"
    both = tree.read_all(at.bump, ["app.py", lib(MOD), "absent"])
    assert both == {"app.py": b"needle = 'app'\n", lib(MOD): b"VERSION = 1\n"}


# --- archive --------------------------------------------------------------------------------------

@pytest.mark.parametrize("era", ["folder", "cutover", "bump"])
def test_archive_carries_the_submodule_tree(tree: RepoTree, repos: tuple[Repos, Commits],
                                            tmp_path: pathlib.Path, era: str) -> None:
    at = repos[1]
    sha = getattr(at, era)
    tree.archive(sha, tmp_path)
    assert (tmp_path / "app.py").is_file()
    assert (tmp_path / lib(MOD)).read_text(encoding="utf-8") == "VERSION = 1\n"
    want = '{"v": 2}\n' if sha == at.bump else '{"v": 1}\n'
    assert (tmp_path / lib(VECTOR)).read_text(encoding="utf-8") == want


# --- changed --------------------------------------------------------------------------------------

def test_changed_across_a_bump(tree: RepoTree, repos: tuple[Repos, Commits]) -> None:
    at = repos[1]
    assert tree.changed(at.cutover, at.bump, [lib(VECTOR)]) == (lib(VECTOR),)
    assert tree.changed(at.cutover, at.bump, ["lib/vectors"]) == (lib(VECTOR),)
    assert tree.changed(at.cutover, at.bump, ["lib"]) == (lib(VECTOR),)
    assert tree.changed(at.cutover, at.bump, []) == (lib(VECTOR),)
    assert tree.changed(at.cutover, at.bump, [lib(MOD), "app.py"]) == ()


def test_changed_across_the_move(tree: RepoTree, repos: tuple[Repos, Commits]) -> None:
    """The folder became a gitlink to the same bytes: nothing inside changed. Then the pin moved."""
    at = repos[1]
    assert tree.changed(at.folder, at.cutover, ["lib"]) == ()
    assert tree.changed(at.folder, at.cutover, []) == (".gitmodules",)
    assert tree.changed(at.folder, at.bump, [lib(VECTOR), lib(MOD)]) == (lib(VECTOR),)
    assert tree.changed(at.bump, at.folder, ["lib/vectors"]) == (lib(VECTOR),)


# --- history --------------------------------------------------------------------------------------

def test_history_counts_the_commits_that_changed_the_file(tree: RepoTree,
                                                          repos: tuple[Repos, Commits]) -> None:
    """git alone names the cut-over (the path left the tree) and never the bump; the file's bytes
    changed at the bump and when the folder was made, and not at the cut-over."""
    built, at = repos
    alone = built.git(built.app, "log", "--format=%H", at.bump, "--", lib(VECTOR)).split()
    assert alone == [at.cutover, at.folder]
    assert tree.history(lib(VECTOR), 5, at.bump) == (at.bump, at.folder)
    assert tree.history(lib(VECTOR), 1, at.bump) == (at.bump,)
    assert tree.history(lib(MOD), 5, at.bump) == (at.folder,)
    assert tree.history("app.py", 5, at.bump) == (at.folder,)


# --- the working tree: dirty and grep -------------------------------------------------------------

@pytest.fixture(scope="module")
def worked(repos: tuple[Repos, Commits], tree: RepoTree) -> RepoTree:
    """The checkout with a change inside the submodule and untracked files on both sides."""
    built = repos[0]
    built.write(built.app / "lib", {README: "the lib: needle, changed\n",
                                         "untracked.txt": "needle in the lib\n"})
    built.write(built.app, {"loose.txt": "needle loose\n"})
    return tree


def test_dirty_sees_a_change_inside_the_gitlink(worked: RepoTree, repos: tuple[Repos, Commits]) -> None:
    built = repos[0]
    quiet = subprocess.run(["git", "-C", str(built.app), "diff", "--quiet", "HEAD", "--",
                            lib(README)], check=False)
    assert quiet.returncode == 0, "git alone calls the changed file clean"
    assert worked.dirty(lib(README))
    assert not worked.dirty(lib(MOD))
    assert worked.dirty("lib")
    assert not worked.dirty("app.py")


def test_grep_of_tracked_files_follows_the_gitlink(worked: RepoTree) -> None:
    assert set(worked.grep(["-l", "-F", "needle"]).split()) == {"app.py", lib(README)}
    assert worked.grep(["-l", "-F", "needle", "--", ":(exclude)app.py"]).split() == [lib(README)]
    assert worked.grep(["-l", "-F", "absent words"]) == ""


def test_grep_of_untracked_files_follows_the_gitlink(worked: RepoTree, repos: tuple[Repos, Commits]) -> None:
    built = repos[0]
    alone = built.git(built.app, "grep", "--untracked", "-l", "-F", "needle").split()
    assert lib("untracked.txt") not in alone, "git alone does not look inside the submodule"
    found = set(worked.grep(["-l", "-F", "-e", "needle"], untracked=True).split())
    assert found == {"app.py", "loose.txt", lib(README), lib("untracked.txt")}


@pytest.mark.parametrize("args", [["-h", "needle"], ["-l", "needle", "--", "app.py"]])
def test_grep_of_untracked_files_refuses_what_it_cannot_carry(worked: RepoTree, args: list[str]) -> None:
    with pytest.raises(GrepRefused):
        worked.grep(args, untracked=True)


# --- a submodule that is not checked out ----------------------------------------------------------

def test_a_missing_checkout_is_refused_by_name(repos: tuple[Repos, Commits],
                                               tmp_path: pathlib.Path) -> None:
    built, at = repos
    clone = tmp_path / "clone"
    built.git(tmp_path, "clone", "-q", str(built.app), str(clone))
    alone = built.git(clone, "ls-files", "--recurse-submodules").split()
    assert lib(MOD) not in alone, "git alone lists the index without the submodule's files"
    bare = RepoTree(clone)
    with pytest.raises(CheckoutAbsent, match="git submodule update --init lib"):
        bare.read(at.bump, lib(VECTOR))
    with pytest.raises(CheckoutAbsent):
        bare.files(at.bump)
    with pytest.raises(CheckoutAbsent):
        bare.files()
    with pytest.raises(CheckoutAbsent):
        bare.grep(["-l", "-F", "needle"])
    assert bare.read(at.bump, "app.py") == b"needle = 'app'\n"


# --- a folder that was renamed --------------------------------------------------------------------

def test_a_file_of_a_renamed_folder_is_read_where_the_commit_kept_it(tmp_path: pathlib.Path) -> None:
    """A folder the tree is told was renamed, renamed in a throwaway repository: the commit from before is read by
    today's name, and the file's history goes back through the rename."""
    was, now = RENAME.was, RENAME.now
    old, new = was + "mod.py", now + "mod.py"
    renamed = Renamed((RENAME,))
    assert (renamed.today(old), renamed.before(new)[0]) == (new, old)
    built = Repos(tmp_path)
    built.git(built.app, "init", "-q")
    built.write(built.app, {old: "x = 1\n", "app.py": "y = 1\n"})
    first = built.commit(built.app, "before the rename")
    (built.app / now).parent.mkdir(parents=True, exist_ok=True)
    built.git(built.app, "mv", was.rstrip("/"), now.rstrip("/"))
    second = built.commit(built.app, "the rename")
    tree = RepoTree(built.app, renames=(RENAME,))
    assert RepoTree(built.app).read(first, new) is None, "a tree told of no rename reads no earlier name"
    assert tree.read(first, new) == b"x = 1\n" == tree.read(second, new)
    assert tree.read(second, old) is None, "today's tree has no file under the earlier name"
    assert tree.read_all(first, [new, "app.py", "absent.py"]) == {new: b"x = 1\n", "app.py": b"y = 1\n"}
    assert tree.history(new, 5, second) == (first,), "the rename moved it and changed no byte of it"
    assert tree.changed(first, second, []) == () == tree.changed(first, second, [new]), "moved, and the same bytes"
    built.write(built.app, {new: "x = 2\n"})
    third = built.commit(built.app, "after the rename")
    assert tree.changed(first, third, []) == (new,) == tree.changed(first, third, [now.rstrip("/")])
    assert tree.history(new, 5, third) == (third, first)
