"""THE STANDARD LIBRARY'S LOGGER: whether a module calls `logging.getLogger`.

A site is a call to `getLogger` through any alias of the `logging` module or a name imported from it, found by AST,
never by importing. A repository with one logging pipeline (a structured logger, an event name and keyword fields)
counts the modules that still bind the standard library's logger. Made to run on any tree, it is
handed a parsed module; the baseline it kept and its command line are gone.
"""
from __future__ import annotations

import ast


def calls_get_logger(tree: ast.Module) -> bool:
    """Say whether a module calls `logging.getLogger`, through an alias or a `from` import.

    Args:
        tree: The module's syntax tree.

    Returns:
        Whether it does.
    """
    modules = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
               for a in n.names if a.name == "logging"}
    names = {a.asname or a.name for n in ast.walk(tree)
             if isinstance(n, ast.ImportFrom) and n.module == "logging"
             for a in n.names if a.name == "getLogger"}
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if (isinstance(f, ast.Attribute) and f.attr == "getLogger"
                and isinstance(f.value, ast.Name) and f.value.id in modules):
            return True
        if isinstance(f, ast.Name) and f.id in names:
            return True
    return False
