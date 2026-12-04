#!/usr/bin/env python3
"""Refuse to ship a public document that still carries an open drafting marker.

The minimum server serves PRIVACY.md, TERMS.md and ABOUT.md (its `legal/`) as the Privacy Policy,
the Terms of Service and the application information page. A draft carries bracketed markers for what is not
settled yet: ``[DECIDE: …]`` (a call for Aaron), ``[COUNSEL: …]`` (a question for counsel) and
``[SET AT …]`` (a value fixed only when the release is cut, such as Privacy 1.3's effective date,
Aaron's d6 of 2026-11-10). Each is fine on a branch and wrong in front of a customer. The old server's prod deploy
(`deploy-local.sh`) ran this and stopped while any remained; it was deleted with that server
(minimum E26), and no deploy of the minimum's calls this yet.

    python -m tools.ci.quality.public_docs_ready [repo_root]    # standard library only, any Python 3.9+

Exit 0 when every served document is clean; 1, naming each marker and its line, when not.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from tools.ci.root import REPO

#: The documents the server serves to the public, relative to the repository root.
SERVED: tuple[str, ...] = (
    "prototypes/server/legal/PRIVACY.md",
    "prototypes/server/legal/TERMS.md",
    "prototypes/server/legal/ABOUT.md",
)

#: The opening of every drafting marker a served document may not carry. Plain prefixes, matched
#: as text: a marker is ours, written in exactly this form.
MARKERS: tuple[str, ...] = ("[DECIDE", "[COUNSEL", "[SET AT")


@dataclass(frozen=True)
class OpenMarker:
    """One drafting marker still in a served document: where it is, and its text."""
    path: str
    line: int
    text: str


def open_markers(root: Path) -> list[OpenMarker]:
    """Every drafting marker in the served documents under `root`, in document and line order.
    A served document that is missing is an error of its own (`FileNotFoundError`): a check that
    cannot read its input must not pass."""
    found: list[OpenMarker] = []
    for rel in SERVED:
        for number, line in enumerate((root / rel).read_text(encoding="utf-8").splitlines(), 1):
            if any(marker in line for marker in MARKERS):
                found.append(OpenMarker(path=rel, line=number, text=line.strip()[:160]))
    return found


def main(argv: list[str]) -> int:
    """Print each open marker and return 1, or return 0 when there are none."""
    root = Path(argv[1]) if len(argv) > 1 else REPO
    markers = open_markers(root)
    for m in markers:
        print(f"  {m.path}:{m.line}: {m.text}", file=sys.stderr)
    if markers:
        print(f"error: {len(markers)} open drafting marker(s) in the public documents; settle "
              f"them before this ships to customers", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
