"""THE CONFIGURATION: what a repository that uses the package hands it, as models the package declares.

The package reads nothing of a repository from a module constant: the repository binds these models once, in a
settings module of its own, and hands each tool the group it reads.
"""
from __future__ import annotations

from typing import NewType

#: A file's path from the repo root, with `/` between parts.
RepoPath = NewType("RepoPath", str)
