#!/usr/bin/env python3
"""THE WAYS IN: every way a person or an AI gets into MatterBoard, read from the source, never typed
(Aaron, 2026-11-26: "can you make sure that we're testing the cli/mcp/gui routes for getting into the
product?"). The canary asks each of the deployed system on every local deploy
(`prototypes/local/canary_ways_in.py`), and `tools/ci/tests/test_ways_in.py` holds every member
here to a stage of it, or to a sentence saying why it is not one.

THE FOUR SURFACES, each from where it is defined:

- `server`: every route of the minimum server (`tools/ci/generators/server_routes.py`, an AST pass) whose
  handler resolves no credential or answers a request with none (`public`), every route an AI's token is
  taken at (`Credential.AI`), and every route whose handler MAKES A SESSION: it issues a credential
  (`Sessions.issue`) or sets a cookie of one (`with_cookie`, `with_console`), itself or through what it
  is handed (`Reached`);
- `web`: every page and route handler of matter-web, on each host that serves it, as `edge_routes.json`
  lists them (generated from matter-web's `app/` by `tools/ci/generators/edge_policy.py`, and held to it);
- `cli`: every command of `mb` whose handler, or a class it names, holds the path of one of the
  server's ways in;
- `vault`: every string of the Vault's Swift sources that is the path of one of the server's ways in.

For each server route it also reads which of the limiter's policies the route charges (`RatePolicy`,
by the `.charge(RatePolicy.X, ...)` the handler reaches), so what a run spends of each limited door is
derived, never guessed.

    prototypes/server/.venv/bin/python -m tools.ci.quality.ways_in     # the table, one way in a line
"""
from __future__ import annotations

import ast
import json
import operator
import pathlib
import re
import sys
from collections.abc import Iterator, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from tools.casa.egress_sinks import Deployable, Population
from tools.ci.generators.server_routes import Credential, ServerRoute, ServerRoutes
from tools.ci.root import REPO

PROTOTYPES = REPO / "prototypes"
EDGE_ROUTES = (PROTOTYPES / "deploy" / "terraform" / "modules" / "edge" / "caddyfile"
               / "edge_routes.json")
MB = PROTOTYPES / "local" / "mb"
VAULT_SOURCES = PROTOTYPES / "app" / "Sources"


class Surface(StrEnum):
    """Where a way in is (`canary_ways_in.Surface`, which the test holds equal)."""
    SERVER = "server"
    WEB = "web"
    CLI = "cli"
    VAULT = "vault"


class Why(StrEnum):
    """Why a server route is a way in."""
    PUBLIC = "public"            # its handler resolves no credential, or answers a request with none
    AI = "ai"                    # an AI's token is taken there
    MAKES_SESSION = "makes_session"   # its handler issues a credential, or sets a cookie of one
    HANDED = "handed"            # listed by hand in `HANDED`, with why: no reading of its handler can tell


#: Server routes that are ways in although nothing their handler reaches says so, each with why: where
#: derivation cannot see it, and only there. Each must still be a route of the server (the test).
HANDED: dict[str, str] = {
    "POST /api/connect-code": (
        "it mints the one-time code that POST /api/connect-code/redeem turns into a session for a browser or "
        "the Vault's window: the code is the way in, made by a session, and the route issues no credential "
        "itself, so no reading of its handler finds it"),
}


class WayIn(BaseModel):
    """One way in: its surface, its name there (a route's line, a page's host and file, a command, a
    Vault file and path), why a server route is one, and the limiter's policies a server route charges."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    surface: Surface
    name: str
    why: tuple[Why, ...] = ()
    charges: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return self.surface + " " + self.name


# ── what a handler reaches ────────────────────────────────────────────────────────────────────
#: The calls that make a session: a credential issued (`Sessions.issue`), or a cookie of one set.
SESSION_CALLS = frozenset({"issue", "with_cookie", "with_console"})
CHARGE = "charge"
RATE_POLICY = "RatePolicy"


class Classes:
    """Every class of a package, by name, with the class each of its injected attributes is: the
    attribute `self._x`, assigned from the `__init__` parameter annotated `X`, is an `X`."""

    def __init__(self, sources: Sequence[pathlib.Path]) -> None:
        self.by_name: dict[str, ast.ClassDef] = {}
        for path in sources:
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, ast.ClassDef):
                    self.by_name.setdefault(node.name, node)

    @staticmethod
    def methods(owner: ast.ClassDef) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
        return {item.name: item for item in owner.body if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)}

    def injected(self, owner: ast.ClassDef) -> dict[str, str]:
        """`owner`'s attributes, by name, that its `__init__` assigns from an annotated parameter: the
        class name each is."""
        init = self.methods(owner).get("__init__")
        if init is None:
            return {}
        annotated = {a.arg: ast.unparse(a.annotation) for a in init.args.args if a.annotation is not None}
        out: dict[str, str] = {}
        for statement in ast.walk(init):
            match statement:
                case ast.Assign(targets=[ast.Tuple(elts=targets)], value=ast.Tuple(elts=values)):
                    pairs = list(zip(targets, values))
                case ast.Assign(targets=[target], value=value):
                    pairs = [(target, value)]
                case _:
                    continue
            for target, value in pairs:
                match target, value:
                    case ast.Attribute(value=ast.Name(id="self"), attr=attr), ast.Name(id=param) if param in annotated:
                        out[attr] = annotated[param]
        return out


class Reached:
    """Every call a route's handler reaches: its own, those of the methods it calls on `self` (its
    routes class's), and those of the methods it calls on an attribute that class was handed, followed
    the same way, as far as `DEPTH`. Read, never run."""
    DEPTH = 4

    def __init__(self, classes: Classes) -> None:
        self.classes = classes

    def calls(self, owner: ast.ClassDef, body: ast.AST) -> tuple[set[str], set[str]]:
        """The names of the methods `body` reaches, in `owner`'s class, and the limiter's policies it
        charges (`.charge(RatePolicy.X, …)`)."""
        names: set[str] = set()
        charges: set[str] = set()
        self._walk(owner, body, names, charges, set(), 0)
        return names, charges

    def _walk(self, owner: ast.ClassDef, body: ast.AST, names: set[str], charges: set[str],
              seen: set[tuple[str, str]], depth: int) -> None:
        injected = self.classes.injected(owner)
        own = self.classes.methods(owner)
        for node in ast.walk(body):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            names.add(node.func.attr)
            if node.func.attr == CHARGE:
                charges.update(arg.attr for arg in node.args if isinstance(arg, ast.Attribute)
                               and isinstance(arg.value, ast.Name) and arg.value.id == RATE_POLICY)
            if depth >= self.DEPTH:
                continue
            match node.func.value:
                case ast.Name(id="self") if node.func.attr in own:
                    self._follow(owner, own[node.func.attr], names, charges, seen, depth)
                case ast.Attribute(value=ast.Name(id="self"), attr=attr) if attr in injected:
                    handed = self.classes.by_name.get(injected[attr])
                    method = None if handed is None else self.classes.methods(handed).get(node.func.attr)
                    if handed is not None and method is not None:
                        self._follow(handed, method, names, charges, seen, depth)

    def _follow(self, owner: ast.ClassDef, method: ast.FunctionDef | ast.AsyncFunctionDef, names: set[str],
                charges: set[str], seen: set[tuple[str, str]], depth: int) -> None:
        key = (owner.name, method.name)
        if key not in seen:
            seen.add(key)
            self._walk(owner, method, names, charges, seen, depth + 1)


# ── the four surfaces ─────────────────────────────────────────────────────────────────────────
class Server:
    """The server's ways in, from the source under `root` (`sources`, the CASA map's population)."""

    def __init__(self, root: pathlib.Path, sources: Sequence[pathlib.Path]) -> None:
        self.root, self.sources = root, sources
        self.classes = Classes(sources)
        self.reached = Reached(self.classes)

    @classmethod
    def real(cls) -> Server:
        return cls(Deployable.SERVER.root, Population.sources(Deployable.SERVER))

    @classmethod
    def under(cls, root: pathlib.Path) -> Server:
        """The server whose package is in `root` (a copy, for a test that breaks it)."""
        return cls(root, sorted(p for p in root.rglob("*.py") if "tests" not in p.relative_to(root).parts))

    def handler(self, route: ServerRoute) -> tuple[ast.ClassDef, ast.FunctionDef | ast.AsyncFunctionDef]:
        """The handler of `route`, and the routes class it is declared in, read again from its module."""
        owner_name, *nested = route.site.split(".")
        owner = self.classes.by_name[owner_name]
        node: ast.AST = owner
        for name in nested:
            node = next(item for item in ast.iter_child_nodes(node)
                        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and item.name == name)
        assert isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        return owner, node

    def ways(self) -> tuple[WayIn, ...]:
        out = []
        for route in ServerRoutes.of(self.root, self.sources).routes:
            owner, handler = self.handler(route)
            names, charges = self.reached.calls(owner, handler)
            why = ((Why.PUBLIC,) if route.credential.public else ()) + \
                  ((Why.AI,) if route.credential is Credential.AI else ()) + \
                  ((Why.MAKES_SESSION,) if names & SESSION_CALLS else ()) + \
                  ((Why.HANDED,) if route.line in HANDED else ())
            if why:
                out.append(WayIn(surface=Surface.SERVER, name=route.line, why=why, charges=tuple(sorted(charges))))
        return tuple(out)

    def charges(self) -> dict[str, tuple[str, ...]]:
        """Every route's line, and the limiter's policies its handler charges: every route, a way in or not."""
        out = {}
        for route in ServerRoutes.of(self.root, self.sources).routes:
            owner, handler = self.handler(route)
            out[route.line] = tuple(sorted(self.reached.calls(owner, handler)[1]))
        return out


class Web:
    """The web's ways in: every page and route handler, on each host, from `edge_routes.json`."""
    KINDS = ("page", "handler")

    @staticmethod
    def ways(routes: pathlib.Path = EDGE_ROUTES) -> tuple[WayIn, ...]:
        listed = json.loads(routes.read_text(encoding="utf-8"))["routes"]
        return tuple(WayIn(surface=Surface.WEB, name=host + " " + route["template"])
                     for route in listed if route["kind"] in Web.KINDS for host in route["hosts"])


class Cli:
    """`mb`'s commands that hold the path of a server's way in: in the handler's class, or in a class
    of `mb` it names (one step), read by AST from `mb` (`Tree.NOUNS`, `Tree.ALONE`, `FILE_TOOLS`)."""

    def __init__(self, source: pathlib.Path = MB) -> None:
        self.tree = ast.parse(source.read_text(encoding="utf-8"))
        self.classes = {node.name: node for node in self.tree.body if isinstance(node, ast.ClassDef)}

    def commands(self) -> dict[str, str]:
        """Every command, by its words (`account login`, `status`), and its handler class's name: each verb of
        each noun (`Tree.NOUNS`), each tool of the storage server's under its noun and verb (`FILE_TOOLS`, whose
        handler is `FileCall`), and each command that is one word (`Tree.ALONE`, by its handler's own `name`)."""
        tree = self.classes["Tree"]
        out: dict[str, str] = {}
        for noun in self._table(tree.body, "NOUNS"):
            match noun:
                case ast.Call(func=ast.Name(id="Noun"), args=[ast.Constant(value=str(name)), _help, ast.Tuple(elts=verbs)]):
                    for verb in verbs:
                        match verb:
                            case ast.Call(func=ast.Name(id="Verb"),
                                          args=[ast.Constant(value=str(word)), _said, ast.Name(id=handler), *_]):
                                out[name + " " + word] = handler
        for tool in self._table(self.tree.body, "FILE_TOOLS"):
            match tool:
                case ast.Call(func=ast.Name(id="FileTool"),
                              args=[ast.Constant(value=str(name)), ast.Constant(value=str(word)), *_]):
                    out[name + " " + word] = "FileCall"
        for alone in self._table(tree.body, "ALONE"):
            match alone:
                case ast.Name(id=handler):
                    out[self._named(handler)] = handler
        return out

    @staticmethod
    def _table(body: list[ast.stmt], name: str) -> list[ast.expr]:
        """The members of the tuple `name` is declared as, in `body`."""
        for node in body:
            match node:
                case ast.AnnAssign(target=ast.Name(id=found), value=ast.Tuple(elts=members)) if found == name:
                    return members
        raise LookupError("mb declares no " + name)

    def _named(self, handler: str) -> str:
        """The command a handler is, by the `name` its class declares."""
        for node in self.classes[handler].body:
            match node:
                case ast.Assign(targets=[ast.Tuple(elts=[ast.Name(id="name"), *_])],
                                value=ast.Tuple(elts=[ast.Constant(value=str(named)), *_])):
                    return named
                case ast.Assign(targets=[ast.Name(id="name")], value=ast.Constant(value=str(named))):
                    return named
        raise LookupError(handler + " declares no name")

    def strings(self, name: str) -> set[str]:
        """Every string in class `name`, and in each class of `mb` it names."""
        owner = self.classes[name]
        named = {node.id for node in ast.walk(owner) if isinstance(node, ast.Name)} & set(self.classes) - {name}
        return {node.value for cls in (owner, *(self.classes[n] for n in named)) for node in ast.walk(cls)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)}

    def ways(self, paths: frozenset[str]) -> tuple[WayIn, ...]:
        return tuple(WayIn(surface=Surface.CLI, name=command) for command, handler in sorted(self.commands().items())
                     if self.strings(handler) & paths)


class Vault:
    """The Vault's calls to a server's way in: each Swift file's string literals that are such a path."""
    LITERAL = re.compile(r'"(/[^"\\]*)"')

    @staticmethod
    def ways(paths: frozenset[str], sources: pathlib.Path = VAULT_SOURCES) -> tuple[WayIn, ...]:
        out = set()
        for path in sorted(sources.rglob("*.swift")):
            for literal in Vault.LITERAL.findall(path.read_text(encoding="utf-8")):
                if literal in paths:
                    out.add(WayIn(surface=Surface.VAULT, name=path.name + " " + literal))
        return tuple(sorted(out, key=operator.attrgetter("name")))


class WaysIn:
    """Every way in, on every surface: the population the canary is held to."""

    @staticmethod
    def paths(server: Sequence[WayIn]) -> frozenset[str]:
        """The server's ways in by their paths, those with no `{…}`: what another surface names."""
        return frozenset(way.name.split(" ", 1)[1] for way in server if "{" not in way.name)

    @classmethod
    def every(cls, server: Server | None = None, web: pathlib.Path = EDGE_ROUTES, mb: pathlib.Path = MB,
              vault: pathlib.Path = VAULT_SOURCES) -> tuple[WayIn, ...]:
        found = (server or Server.real()).ways()
        paths = cls.paths(found)
        return (*found, *Web.ways(web), *Cli(mb).ways(paths), *Vault.ways(paths, vault))

    @staticmethod
    def table(ways: Sequence[WayIn]) -> Iterator[str]:
        for way in ways:
            yield (way.key + ("  [" + ", ".join(way.why) + "]" if way.why else "")
                   + ("  charges " + ", ".join(way.charges) if way.charges else ""))

    @classmethod
    def main(cls) -> int:
        """The table, one way in a line: its key, why a server route is one, and what it charges."""
        for line in cls.table(cls.every()):
            print(line)
        return 0


if __name__ == "__main__":
    sys.exit(WaysIn.main())
