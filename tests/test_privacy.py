"""The privacy part, on made-up repositories in Python, TypeScript and Swift: each kind of sink call is found in its
function and none where there is none; which of them a personal value reaches, rule by rule and blind spot by blind
spot; a write through a method repositories share, and a statement that writes a table's rows; the rules of a group
whose annotations are not trusted; the shape and the order of the data; and the settings, each missing one refused by
its name."""
from __future__ import annotations

import json
import pathlib
import subprocess
import textwrap

import pytest

from regression_linter.data import build
from regression_linter.quality.area import Measured
from regression_linter.quality.privacy import READINGS, Fact, LanguageReading, SwiftSource, SwiftUnreadable
from regression_linter.quality.table import BadSettings, Settings
from regression_linter.readers.languages import Language

ROOT = pathlib.Path(__file__).resolve().parents[1]


def repository(root: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    """A made-up repository holding `files`, each tracked."""
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def facts(root: pathlib.Path) -> dict[str, Measured]:
    """The privacy part's metrics, by name."""
    return {each.name: each for each in build(root, "privacy").metrics}


def keys(measured: Measured) -> set[str]:
    """Every instance's key, `#n` taken off."""
    return {key.split("#")[0] for instances in measured.sites.values() for key in instances}


# ── the made-up repository: a typed core, a group that reads it, and a group whose annotations are not trusted ─────
PERSONAL = {"models": [
    {"name": "NoteRow", "module": "ledger.models", "personal": ["text"], "kept": ["id"]},
    {"name": "TopicRow", "module": "ledger.models", "personal": ["title"], "kept": ["id"]},
    {"name": "AccountRow", "module": "ledger.models", "personal": ["name"], "kept": ["id"]},
    {"name": "RuleRow", "module": "ledger.models", "personal": [], "kept": ["id", "domain"]},
    {"name": "NoteOut", "module": "ledger.tools", "personal": ["text"], "kept": ["id"]},
    {"name": "NotesFound", "module": "ledger.tools", "personal": ["notes"], "kept": []},
]}

CORE = {
    "core/ledger/__init__.py": "",
    "core/ledger/personal.json": json.dumps(PERSONAL),
    "core/ledger/ids.py": "class Ident(str):\n    pass\n",
    "core/ledger/types.py": textwrap.dedent('''\
        from typing import Annotated

        RANDOM = object()
        TokenId = Annotated[str, RANDOM]
        '''),
    "core/ledger/domains.py": textwrap.dedent('''\
        from enum import StrEnum


        class Outcome(StrEnum):
            GONE = "gone"
        '''),
    "core/ledger/models.py": textwrap.dedent('''\
        from sqlalchemy.orm import DeclarativeBase


        class Base(DeclarativeBase):
            pass


        class FileTable(Base):
            pass


        class ServerTable(Base):
            pass


        class NoteRow(FileTable):
            id: str
            text: str


        class TopicRow(FileTable):
            id: str
            title: str


        class RuleRow(FileTable):
            id: str
            domain: str


        class AccountRow(ServerTable):
            id: str
            name: str
        '''),
    "core/ledger/tools.py": textwrap.dedent('''\
        from pydantic import BaseModel


        class NoteOut(BaseModel):
            id: str
            text: str


        class NotesFound(BaseModel):
            notes: list[NoteOut]
        '''),
    "core/ledger/web.py": textwrap.dedent('''\
        from enum import StrEnum

        from pydantic import BaseModel


        class Verb(StrEnum):
            GET = "GET"
            POST = "POST"


        class WebRequest(BaseModel):
            verb: Verb
            url: str
            body: bytes = b""


        class WebClient:
            def send(self, request: WebRequest) -> None:
                ...
        '''),
    "core/ledger/log.py": textwrap.dedent('''\
        class Logger:
            def info(self, event: str) -> None:
                ...


        class LogLine:
            def say(self, log: Logger) -> None:
                ...


        def get_logger(name: str) -> Logger:
            ...
        '''),
    "core/ledger/crypto.py": "def encrypt(key: bytes, data: bytes, extra: bytes) -> bytes:\n    ...\n",
    "core/ledger/repositories/__init__.py": "",
    "core/ledger/repositories/base.py": textwrap.dedent('''\
        from typing import Generic, TypeVar

        from advanced_alchemy.repository import SQLAlchemyAsyncRepository
        from sqlalchemy import ColumnElement

        M = TypeVar("M")


        class Repository(SQLAlchemyAsyncRepository[M], Generic[M]):
            async def drop_where(self, held: ColumnElement[bool]) -> None:
                for row in await self.get_many(held):
                    await self.session.delete(row)
        '''),
}

#: Each kind of sink call a Python function makes, the one call in it.
SINK_KINDS = {
    "network": "import httpx\n\n\ndef send(x):\n    httpx.post('https://example.org', content=x)\n",
    "subprocess": "import subprocess\n\n\ndef send(x):\n    subprocess.run(['curl', x])\n",
    "log": "import logging\nlog = logging.getLogger(__name__)\n\n\ndef send(x):\n    log.info('x %s', x)\n",
    "response": "from starlette.responses import Response\n\n\ndef send(x) -> Response:\n    return Response(x)\n",
    "disk": "def send(x):\n    open('out.txt', 'w').write(x)\n",
    "bucket": "from ledger.objects import BlobStore\n\n\ndef send(store: BlobStore, x):\n    store.put('name', x)\n",
}
#: Calls that leave nothing: a file read, a database in memory, a logger's call that is no level, a constant.
NO_SINKS = textwrap.dedent('''\
    import logging
    import sqlite3

    log = logging.getLogger(__name__)


    def quiet(path):
        open(path).read()
        open(path, mode="r").read()
        sqlite3.connect(":memory:")
        log.setLevel(10)
        return 1
    ''')

FLOW_PREAMBLE = textwrap.dedent('''\
    import json

    from ledger.crypto import encrypt
    from ledger.web import Verb, WebClient, WebRequest
    from ledger.log import LogLine, get_logger
    from ledger.models import NoteRow, TopicRow
    from ledger.tools import NoteOut

    log = get_logger("ledger.fixture")


    class Note(LogLine):
        n: str
    ''')

#: Each rule of the flow and each blind spot it states, as a typed module would write it, with the prediction: does a
#: personal value reach the sink in the function named?
FLOWS = {
    "an_alias": ("def an_alias(note: NoteRow) -> None:\n    t = note.text\n    Note(n=t).say(log)\n", True),
    "a_length": ("def a_length(note: NoteRow) -> None:\n    Note(n=len(note.text)).say(log)\n", False),
    "a_kept_field": ("def a_kept_field(note: NoteRow) -> None:\n    Note(n=str(note.id)).say(log)\n", False),
    "an_f_string_sent": ("def an_f_string_sent(topic: TopicRow, client: WebClient) -> None:\n"
                         "    client.send(WebRequest(verb=Verb.GET, url=f'https://example.org/{topic.title}'))\n",
                         True),
    "an_id_sent": ("def an_id_sent(note: NoteRow, client: WebClient) -> None:\n"
                   "    client.send(WebRequest(verb=Verb.GET, url='https://example.org/' + str(note.id)))\n",
                   False),
    "an_element": ("def an_element(notes: tuple[NoteRow, ...]) -> None:\n    Note(n=notes[0].text).say(log)\n", True),
    "a_dump": ("def a_dump(out: NoteOut) -> None:\n    Note(n=out.model_dump_json()).say(log)\n", True),
    "a_foreign_call": ("def a_foreign_call(note: NoteRow) -> None:\n    Note(n=json.dumps(note.text)).say(log)\n", True),
    "a_declared_return": ("def newest() -> NoteRow:\n    ...\n\n\n"
                          "def a_declared_return() -> None:\n    Note(n=newest().text).say(log)\n", True),
    "a_kept_return": ("def count(note: NoteRow) -> int:\n    ...\n\n\n"
                      "def a_kept_return(note: NoteRow) -> None:\n    Note(n=str(count(note))).say(log)\n", False),
    "a_comparison": ("def a_comparison(note: NoteRow) -> None:\n"
                     "    Note(n=str(0 if note.text is None else 1)).say(log)\n", False),
    "a_comparison_s_operand": ("def a_comparison_s_operand(note: NoteRow) -> None:\n"
                               "    Note(n=note.text if note.text is not None else '').say(log)\n", True),
    "encrypted": ("def encrypted(note: NoteRow, client: WebClient, key: bytes) -> None:\n"
               "    client.send(WebRequest(verb=Verb.POST, url='https://example.org', "
               "body=encrypt(key, note.text.encode(), b'')))\n", False),
    "Retainer.say": ("class Retainer:\n    def __init__(self, note: NoteRow) -> None:\n        self._kept = note.text\n\n"
                   "    def say(self) -> None:\n        Note(n=self._kept).say(log)\n", True),
    "a_declared_member": ("from ledger.domains import Outcome\n\n\nclass Answer(Exception):\n"
                          "    outcome: Outcome\n    detail: str\n\n\ndef judged(note: NoteRow) -> Answer:\n    ...\n\n\n"
                          "def a_declared_member(note: NoteRow) -> None:\n    Note(n=judged(note).outcome).say(log)\n",
                          False),
    "a_declared_text": ("from ledger.domains import Outcome\n\n\nclass Answer(Exception):\n"
                        "    outcome: Outcome\n    detail: str\n\n\ndef judged(note: NoteRow) -> Answer:\n    ...\n\n\n"
                        "def a_declared_text(note: NoteRow) -> None:\n    Note(n=judged(note).detail).say(log)\n", True),
    "reflection": ("def reflection(note: NoteRow) -> None:\n    Note(n=getattr(note, 'te' + 'xt')).say(log)\n", True),
    # The blind spots: a value through a module-level variable, and a callback called later. Predicted NOT seen.
    "drained_queue": ("QUEUE: list[str] = []\n\n\ndef queued(note: NoteRow) -> None:\n"
                      "    QUEUE.append(note.text)\n\n\ndef drained_queue() -> None:\n    Note(n=QUEUE.pop()).say(log)\n",
                      False),
    "called_back": ("def registered(note: NoteRow, loop) -> None:\n    loop.call_soon(called_back, note.text)\n\n\n"
                    "def called_back(text) -> None:\n    Note(n=text).say(log)\n", False),
}

SHARED_PREAMBLE = textwrap.dedent('''\
    from collections.abc import Sequence
    from typing import Generic, TypeVar

    from sqlalchemy import ColumnElement

    from ledger.models import NoteRow, RuleRow
    from ledger.repositories.base import Repository

    W = TypeVar("W", NoteRow, RuleRow)


    class Swapping(Generic[W]):
        async def swap_all(self, held: ColumnElement[bool], rows: Sequence[W]) -> None:
            for old in await self.get_many(held):
                await self.session.delete(old)
            for row in rows:
                await self.add(row)

        def built(self, external: str) -> W:
            ...

        async def add_fresh(self, external: str) -> None:
            await self.add(self.built(external))

        async def store_all(self, rows: Sequence[W]) -> None:
            for row in rows:
                await self.add(row)


    class Swapped:
        @staticmethod
        async def whole(repository: Repository[W], held: ColumnElement[bool], rows: Sequence[W]) -> None:
            for old in await repository.get_many(held):
                await repository.session.delete(old)
            for row in rows:
                await repository.add(row)
    ''')
NOTES = "class Notes(Repository[NoteRow], Swapping[NoteRow]):\n    model_type = NoteRow\n"
RULES = "class Rules(Repository[RuleRow], Swapping[RuleRow]):\n    model_type = RuleRow\n"

#: Each way a repository writes through a shared method, with the prediction: does its table's personal row reach
#: the write, read at the repository's own call?
SHARED_WRITES = {
    "replace_notes": (NOTES + "\n    async def replace(self, event: str, notes: list[NoteRow]) -> None:\n"
                      "        await self.swap_all(NoteRow.id == event, notes)\n", "Notes.replace", True),
    "keep_notes": (NOTES + "\n    async def keep(self, external: str) -> None:\n        await self.add_fresh(external)\n",
                   "Notes.keep", True),
    "fold_notes": (NOTES + "\n    async def fold(self, event: str, notes: list[NoteRow]) -> None:\n"
                   "        await Swapped.whole(self, NoteRow.id == event, notes)\n", "Notes.fold", True),
    "replace_rules": (RULES + "\n    async def replace(self, rows: list[RuleRow]) -> None:\n"
                      "        await self.swap_all(RuleRow.domain.is_not(None), rows)\n", "Rules.replace", False),
    "keep_rules": (RULES + "\n    async def keep(self, external: str) -> None:\n        await self.add_fresh(external)\n",
                   "Rules.keep", False),
    "fold_rules": (RULES + "\n    async def fold(self, rows: list[RuleRow]) -> None:\n"
                   "        await Swapped.whole(self, RuleRow.domain.is_not(None), rows)\n", "Rules.fold", False),
}

#: Each way a write through a shared method cannot be judged, with how the data names it.
UNRESOLVED = {
    "loose_mixin": ("class Loose(Repository[NoteRow], Swapping):\n    model_type = NoteRow\n\n"
                    "    async def replace(self, notes: list[NoteRow]) -> None:\n"
                    "        await self.swap_all(NoteRow.id.is_not(None), notes)\n",
                    "Loose.replace::ledger.repositories.loose_mixin.Swapping.swap_all::unbound"),
    "untyped_helper": ("async def whole(repository, rows: Sequence[W]) -> None:\n    for row in rows:\n"
                       "        await repository.add(row)\n\n\n" + NOTES +
                       "\n    async def replace(self, notes: list[NoteRow]) -> None:\n        await whole(self, notes)\n",
                       "Notes.replace::ledger.repositories.untyped_helper.whole::unbound"),
    "kept_method": (NOTES + "\n    async def replace(self, notes: list[NoteRow]) -> None:\n"
                    "        put = self.store_all\n        await put(notes)\n",
                    "Notes.replace::ledger.repositories.kept_method.Swapping.store_all::named"),
    "foreign_receiver": (NOTES + "\n    async def replace(self, notes: list[NoteRow], other: object) -> None:\n"
                         "        await other.store_all(notes)\n", "Notes.replace::store_all::receiver"),
    "no_table": ("async def replace(repository: Repository[NoteRow], notes: list[NoteRow]) -> None:\n"
                 "    await Swapped.whole(repository, NoteRow.id.is_not(None), notes)\n",
                 "replace::ledger.repositories.no_table.Swapped.whole::no_table"),
}

#: A statement handed no row: the rows of the table it names, over a personal table and over one that is not.
STATEMENTS = {
    "insert_notes": ("from sqlalchemy import insert\n\n\n" + NOTES +
                     "\n    async def put(self, rows: list[dict[str, str]]) -> None:\n"
                     "        await self.session.execute(insert(NoteRow.__table__), rows)\n", "Notes.put", True),
    "insert_rules": ("from sqlalchemy import insert\n\n\n" + RULES +
                     "\n    async def put(self, rows: list[dict[str, str]]) -> None:\n"
                     "        await self.session.execute(insert(RuleRow.__table__), rows)\n", "Rules.put", False),
    "update_notes": ("from sqlalchemy import update\n\n\n" + NOTES + "\n    async def mark(self, event: str) -> None:\n"
                     "        await self.session.execute(update(NoteRow).where(NoteRow.id == event)"
                     ".values(text=''))\n", "Notes.mark", True),
    "update_rules": ("from sqlalchemy import update\n\n\n" + RULES + "\n    async def mark(self, domain: str) -> None:\n"
                     "        await self.session.execute(update(RuleRow).where(RuleRow.domain == domain)"
                     ".values(domain=None))\n", "Rules.mark", False),
    "upsert_notes": ("from sqlalchemy.dialects.sqlite import insert\n\n\n" + NOTES +
                     "\n    async def keep(self, text: str) -> None:\n"
                     "        made = insert(NoteRow).values(text=text)\n"
                     "        await self.session.execute(made.on_conflict_do_update(index_elements=[NoteRow.id], "
                     "set_={'text': text}))\n", "Notes.keep", True),
    "upsert_rules": ("from sqlalchemy.dialects.sqlite import insert\n\n\n" + RULES +
                     "\n    async def keep(self, domain: str) -> None:\n"
                     "        made = insert(RuleRow).values(domain=domain)\n"
                     "        await self.session.execute(made.on_conflict_do_nothing())\n", "Rules.keep", False),
}

#: A repository's own writes: the library's `add` and `upsert`, the session's `delete`, and the base's shared
#: `drop_where`, each a write to the file, the last handed a condition and no row; and a write to tables of two
#: bases goes to the first the settings name.
OWN_WRITES = SHARED_PREAMBLE + "\n\n" + NOTES + (
    "\n    async def mine(self, note: NoteRow, old: NoteRow) -> None:\n        await self.add(note)\n"
    "        await self.session.delete(old)\n        await self.upsert(note)\n"
    "        await self.drop_where(NoteRow.id == note.id)\n")
TWO_BASES = textwrap.dedent('''\
    from ledger.models import AccountRow, NoteRow


    class Both:
        async def put(self, account: AccountRow, note: NoteRow) -> None:
            await self.session.add(account)
    ''')

# ── the group whose annotations are not trusted ────────────────────────────────────────────────────────────────────
PLUGINS = {
    "plugins/common/__init__.py": "",
    "plugins/common/events.py": textwrap.dedent('''\
        from dataclasses import dataclass
        from enum import StrEnum


        class Channel(StrEnum):
            MAIL = "mail"


        class Status(StrEnum):
            CODE = "code"


        class LoginCode(str):
            pass


        class Batch(dict):
            pass


        class Report:
            def render(self, at: float | None) -> str:
                ...


        @dataclass(frozen=True)
        class Entry(Report):
            pass


        @dataclass(frozen=True)
        class Dropped(Report):
            channel: Channel
            dropped: int


        @dataclass(frozen=True)
        class Ack(Report):
            status: Status
            url: LoginCode
            at: float
        '''),
    "plugins/common/plugin.py": textwrap.dedent('''\
        from common.events import Batch, Entry


        class ClientHolder:
            client: str


        class Plugin:
            def say(self, line: Entry) -> None:
                print(line.render(None))

            def step(self) -> None:
                self.say(Entry())


        class Saved:
            def write(self, text: str) -> None:
                open("state.json", "w").write(text)
        '''),
    "plugins/chat/chat_plugin.py": textwrap.dedent('''\
        from common.plugin import ClientHolder


        class ChatGuard(ClientHolder):
            client = "chatlib.ChatClient"


        class WebGuard(ClientHolder):
            client = "requests.Session"
        '''),
}
PLUGIN_PREAMBLE = textwrap.dedent('''\
    import json

    from chatlib import ChatClient
    from common.events import Batch, Channel, Dropped
    from common.plugin import Plugin
    ''')
#: Each rule a group whose annotations are not trusted reads otherwise, with the prediction.
PLUGIN_FLOWS = {
    "A.a_record": ("class A(Plugin):\n    def a_record(self, channel: Channel, text: str) -> None:\n"
                   "        print(Dropped(channel=channel, dropped=len(text)).render(None))\n", False),
    "a_constant": ("def a_constant() -> None:\n    print('dry run: nothing sent')\n", False),
    "a_count": ("def a_count(batches: list[Batch]) -> None:\n    print(len(batches))\n", False),
    "a_batch": ("def a_batch(batch: Batch) -> None:\n    print(batch['note']['text'])\n", True),
    "foreign_text": ("def foreign_text(text: str) -> None:\n    print(f'read {text}')\n", True),
    "unannotated": ("def unannotated(batch) -> None:\n    print(json.dumps(batch))\n", True),
    "a_bare_list": ("def a_bare_list(batch: list) -> None:\n    print(batch[0])\n", True),
    "B.from_the_client": ("class B:\n    def __init__(self, session: str) -> None:\n"
                          "        self.client = ChatClient(session, 1, 'h')\n\n"
                          "    def title(self) -> str:\n        return self.client.me().first_name\n\n"
                          "    def from_the_client(self) -> None:\n        print(self.title())\n", True),
    "a_caught_error": ("def a_caught_error(n: int) -> None:\n    try:\n        n += 1\n"
                       "    except ValueError as e:\n        print(e)\n", True),
    "a_forward_ref": ("class C:\n    def __init__(self, session: str) -> None:\n"
                      "        self.client = ChatClient(session, 1, 'h')\n\n\n"
                      "def a_forward_ref(conn: 'C', n: int) -> None:\n    print(conn.client.me(), n)\n", True),
    "a_session": ("def a_session() -> None:\n    import requests\n    s = requests.Session()\n", True),
    "a_payload": ("def a_payload(message: 'chatlib.message.Message', n: int) -> None:\n    print(message.id, n)\n", True),
    "a_reply": ("def a_reply(code: str) -> None:\n    from common.events import Ack, Status\n"
                "    print(Ack(status=Status.CODE, url=code, at=0.0).render(None))\n", False),
}

SETTINGS = textwrap.dedent('''\
    [tool.regression-linter]
    parts.privacy.read = ["tests"]

    [tool.regression-linter.privacy]
    personal = "core/ledger/personal.json"
    sanitizers = ["encrypt"]
    wrappers = []
    injected = [{module = "ledger.web", clients = ["WebClient"], method = "send"}]
    buckets = [{store = "BlobStore", writes = ["put"]}]
    transports = ["chatlib"]

    [tool.regression-linter.privacy.tables]
    models = ["core/ledger/models.py"]
    repositories = ["core/ledger/repositories"]
    bases = [{base = "ServerTable", sink = "database"}, {base = "FileTable", sink = "file"}]
    library_writes = ["add", "add_many", "update", "upsert", "delete", "delete_where"]

    [[tool.regression-linter.privacy.python]]
    name = "core"
    root = "core"
    folders = ["core"]
    reads = []
    annotations = "trusted"
    kept = ["ledger.ids.Ident", "ledger.types.RANDOM"]
    untyped = []
    logs = ["say"]
    personal_types = []
    named_by = []
    records = []

    [[tool.regression-linter.privacy.python]]
    name = "plugins"
    root = "plugins"
    folders = ["plugins/common", "plugins/chat"]
    reads = []
    annotations = "untrusted"
    kept = ["common.events.LoginCode"]
    untyped = []
    logs = []
    personal_types = ["common.events.Batch", "chatlib.message.Message"]
    named_by = [{base = "ClientHolder", attribute = "client"}]
    records = [{base = "common.events.Report", scalars = ["float"]}]
    ''')
TABLE_EMPTY = "typescript = []\nswift = []\n"


def python_files() -> dict[str, str]:
    """The made-up repository's Python files: the core, its fixtures, and the plugins."""
    files = {**CORE, **PLUGINS, "pyproject.toml": SETTINGS.replace("transports = [\"chatlib\"]\n",
                                                                     "transports = [\"chatlib\"]\n" + TABLE_EMPTY)}
    files.update({f"core/ledger/sinks_{kind}.py": body for kind, body in SINK_KINDS.items()})
    files["core/ledger/quiet.py"] = NO_SINKS
    files.update({f"core/ledger/flows/{site.replace('.', '_').lower()}.py": FLOW_PREAMBLE + "\n\n" + body
                  for site, (body, _) in FLOWS.items()})
    files.update({f"core/ledger/repositories/{name}.py": SHARED_PREAMBLE + "\n\n" + body
                  for name, (body, _, _) in {**SHARED_WRITES, **STATEMENTS}.items()})
    files.update({f"core/ledger/repositories/{name}.py": SHARED_PREAMBLE + "\n\n" + body
                  for name, (body, _) in UNRESOLVED.items()})
    files["core/ledger/repositories/own.py"] = OWN_WRITES
    files["core/ledger/repositories/both.py"] = TWO_BASES
    files["core/ledger/repositories/idle.py"] = SHARED_PREAMBLE + "\n\n" + NOTES
    files.update({f"plugins/chat/flow_{site.replace('.', '_').lower()}.py": PLUGIN_PREAMBLE + "\n\n" + body
                  for site, (body, _) in PLUGIN_FLOWS.items()})
    return files


@pytest.fixture(scope="module")
def python(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Measured]:
    """The privacy part's metrics over the made-up Python repository."""
    return facts(repository(tmp_path_factory.mktemp("python"), python_files()))


def sink_keys(found: dict[str, Measured], path: str) -> set[str]:
    return {key.split("#")[0].removeprefix(path + "::") for key in found["privacy.sink_calls"].sites.get(path, ())}


def carried_keys(found: dict[str, Measured], path: str) -> set[str]:
    return {key.split("#")[0].removeprefix(path + "::") for key in found["privacy.carried"].sites.get(path, ())}


# ── Python: each sink kind, and none where there is none ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("kind", sorted(SINK_KINDS))
def test_each_python_sink_kind_is_found_in_its_function(kind: str, python: dict[str, Measured]) -> None:
    assert sink_keys(python, f"core/ledger/sinks_{kind}.py") == {f"send::{kind}"}


def test_a_read_a_database_in_memory_and_a_logger_s_other_call_are_no_sink(python: dict[str, Measured]) -> None:
    assert "core/ledger/quiet.py" in python["privacy.files"].files
    assert sink_keys(python, "core/ledger/quiet.py") == set()


def test_a_file_that_defines_or_imports_a_personal_type_holds_one(python: dict[str, Measured]) -> None:
    held = set(python["privacy.holders"].files)
    assert {"core/ledger/models.py", "core/ledger/tools.py", "core/ledger/flows/an_alias.py"} <= held
    assert not {"core/ledger/sinks_network.py", "core/ledger/quiet.py", "core/ledger/web.py"} & held
    assert keys(python["privacy.personal_types"]) >= {"core/ledger/models.py::NoteRow", "core/ledger/tools.py::NoteOut"}
    assert "core/ledger/models.py::RuleRow" not in keys(python["privacy.personal_types"]), "no personal field"
    assert "core/ledger/models.py::FileTable" in keys(python["privacy.declared_types"])


# ── Python: what flows, rule by rule ────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("site", sorted(FLOWS))
def test_the_flow_follows_each_rule_and_misses_what_it_says_it_misses(site: str, python: dict[str, Measured]) -> None:
    path = f"core/ledger/flows/{site.replace('.', '_').lower()}.py"
    found = {key for key in sink_keys(python, path) if key.split("::")[0] == site}
    assert found, f"no sink found in {site}: the fixture does not say what it means to"
    carried = {key for key in carried_keys(python, path) if key.split("::")[0] == site}
    assert bool(carried) is FLOWS[site][1]


# ── Python: a write through a method repositories share, and a statement ────────────────────────────────────────────
@pytest.mark.parametrize("name", sorted(SHARED_WRITES))
def test_a_write_through_a_shared_method_is_the_calling_repository_s(name: str, python: dict[str, Measured]) -> None:
    _, site, predicted = SHARED_WRITES[name]
    path = f"core/ledger/repositories/{name}.py"
    assert {k for k in sink_keys(python, path) if k.startswith(site + "::")} == {f"{site}::file"}
    assert (f"{site}::file" in carried_keys(python, path)) is predicted
    assert path not in python["privacy.unresolved"].files


def test_a_shared_method_no_repository_calls_is_no_write_by_anyone(python: dict[str, Measured]) -> None:
    path = "core/ledger/repositories/idle.py"
    assert {k.split("::")[0] for k in sink_keys(python, path)} >= {
        "Swapping.swap_all", "Swapping.add_fresh", "Swapping.store_all", "Swapped.whole"}
    assert carried_keys(python, path) == set() and path not in python["privacy.unresolved"].files


@pytest.mark.parametrize("name", sorted(UNRESOLVED))
def test_a_shared_write_that_cannot_be_judged_is_named_unresolved(name: str, python: dict[str, Measured]) -> None:
    path = f"core/ledger/repositories/{name}.py"
    assert f"{path}::{UNRESOLVED[name][1]}" in keys(python["privacy.unresolved"])


@pytest.mark.parametrize("name", sorted(STATEMENTS))
def test_a_statement_writes_the_rows_of_the_table_it_names(name: str, python: dict[str, Measured]) -> None:
    _, site, predicted = STATEMENTS[name]
    path = f"core/ledger/repositories/{name}.py"
    assert {k for k in sink_keys(python, path) if k.startswith(site + "::")} == {f"{site}::file"}
    assert (f"{site}::file" in carried_keys(python, path)) is predicted


def test_a_repository_s_own_writes_and_the_library_s_are_each_a_write(python: dict[str, Measured]) -> None:
    path = "core/ledger/repositories/own.py"
    instances = [k for k in python["privacy.sink_calls"].sites[path] if k.startswith(f"{path}::Notes.mine::")]
    assert instances == [f"{path}::Notes.mine::file", *(f"{path}::Notes.mine::file#{n}" for n in (2, 3, 4))]
    carried = [k for k in python["privacy.carried"].sites[path] if k.startswith(f"{path}::Notes.mine::")]
    assert len(carried) == 3, "a personal row added, one deleted and one upserted; the shared delete is handed no row"


def test_a_write_to_tables_of_two_bases_goes_to_the_first_the_settings_name(python: dict[str, Measured]) -> None:
    assert sink_keys(python, "core/ledger/repositories/both.py") == {"Both.put::database"}


# ── Python: a group whose annotations are not trusted ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("site", sorted(PLUGIN_FLOWS))
def test_the_flow_over_an_untrusted_group_follows_each_rule(site: str, python: dict[str, Measured]) -> None:
    path = f"plugins/chat/flow_{site.replace('.', '_').lower()}.py"
    assert {k for k in sink_keys(python, path) if k.split("::")[0] == site}, f"no sink found in {site}"
    assert bool({k for k in carried_keys(python, path) if k.split("::")[0] == site}) is PLUGIN_FLOWS[site][1]


def test_a_typed_log_method_is_its_group_s_own_and_a_kept_line_carries_nothing(python: dict[str, Measured]) -> None:
    path = "plugins/common/plugin.py"
    assert sink_keys(python, path) == {"Plugin.say::log", "Saved.write::disk"}, "a call of `say` is no sink"
    assert carried_keys(python, path) == {"Saved.write::disk"}


def test_a_record_with_a_field_of_text_is_named_and_a_record_of_kept_fields_is_not(tmp_path: pathlib.Path) -> None:
    files = python_files()
    files["plugins/common/leaky.py"] = ("from dataclasses import dataclass\nfrom common.events import Channel, Report\n\n\n"
                                        "@dataclass(frozen=True)\nclass Leaky(Report):\n    channel: Channel\n    text: str\n")
    found = facts(repository(tmp_path, files))
    assert keys(found["privacy.unkept_fields"]) == {"plugins/common/leaky.py::Leaky.text"}


def test_two_scripts_of_one_name_in_folders_of_no_package_are_each_read(tmp_path: pathlib.Path) -> None:
    files = python_files()
    files["plugins/chat/run.py"] = "def one(x):\n    print(x)\n"
    files["plugins/common/tools/run.py"] = "def two(x):\n    print(x)\n"
    found = facts(repository(tmp_path, files))
    assert sink_keys(found, "plugins/chat/run.py") == {"one::log"}
    assert sink_keys(found, "plugins/common/tools/run.py") == {"two::log"}


# ── the data: its shape and its order ───────────────────────────────────────────────────────────────────────────────
def test_every_fact_is_printed_and_only_the_named_instances_carry_keys(python: dict[str, Measured]) -> None:
    assert set(python) == {f"privacy.{fact}" for fact in Fact}
    assert not python["privacy.files"].sites and not python["privacy.holders"].sites
    assert python["privacy.carried"].metric is not None and python["privacy.carried"].metric.better == "lower"
    assert python["privacy.sink_calls"].metric is not None and python["privacy.sink_calls"].metric.better == "neither"
    for name, measured in python.items():
        assert list(measured.files) == sorted(measured.files), name
        assert measured.total == sum(measured.files.values()), name


def test_a_key_holds_while_the_lines_above_it_move(tmp_path: pathlib.Path) -> None:
    files = python_files()
    before = facts(repository(tmp_path / "before", files))
    moved = {path: (f"# moved\n\n{body}" if path.endswith(".py") else body) for path, body in files.items()}
    after = facts(repository(tmp_path / "after", moved))
    for fact in (Fact.SINK_CALLS, Fact.CARRIED, Fact.UNRESOLVED):
        assert after[f"privacy.{fact}"].sites == before[f"privacy.{fact}"].sites


def test_a_second_call_of_one_key_is_told_apart(tmp_path: pathlib.Path) -> None:
    files = python_files()
    files["core/ledger/twice.py"] = "def say(x):\n    print(x)\n    print(x)\n"
    found = facts(repository(tmp_path, files))
    assert found["privacy.sink_calls"].sites["core/ledger/twice.py"] == (
        "core/ledger/twice.py::say::log", "core/ledger/twice.py::say::log#2")


# ── the settings ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_with_no_privacy_table_no_file_is_read() -> None:
    assert Settings().privacy is None


@pytest.mark.parametrize("key", ["personal", "sanitizers", "transports", "typescript", "tables"])
def test_a_missing_setting_is_refused_by_its_name(key: str, tmp_path: pathlib.Path) -> None:
    files = python_files()
    lines = files["pyproject.toml"].splitlines()
    if key == "tables":
        start = lines.index("[tool.regression-linter.privacy.tables]")
        lines = lines[:start] + lines[start + 5:]
    else:
        lines = [line for line in lines if not line.startswith(f"{key} = ")]
    files["pyproject.toml"] = "\n".join(lines) + "\n"
    root = repository(tmp_path, files)
    with pytest.raises(BadSettings, match=f"privacy.{key}\n  Field required"):
        Settings.of(root)


def test_a_personal_file_that_is_not_there_is_refused_by_the_setting_s_name(tmp_path: pathlib.Path) -> None:
    files = python_files()
    files["pyproject.toml"] = files["pyproject.toml"].replace("core/ledger/personal.json", "core/ledger/gone.json")
    with pytest.raises(BadSettings, match="privacy.personal: no file core/ledger/gone.json"):
        facts(repository(tmp_path, files))


@pytest.mark.parametrize(("change", "said"), [
    (('reads = []\nannotations = "untrusted"', 'reads = ["nowhere"]\nannotations = "untrusted"'),
     "a group reads no Python group: nowhere"),
    (('name = "plugins"', 'name = "core"'), "a group is named twice: core"),
    (('sink = "file"', 'sink = "paper"'), "sink"),
    (('annotations = "untrusted"', 'annotations = "loose"'), "annotations"),
])
def test_a_setting_the_part_cannot_read_is_refused_naming_it(change: tuple[str, str], said: str,
                                                             tmp_path: pathlib.Path) -> None:
    files = python_files()
    files["pyproject.toml"] = files["pyproject.toml"].replace(*change)
    with pytest.raises(BadSettings, match=said):
        Settings.of(repository(tmp_path, files))


def test_every_language_has_its_reading_and_none_overrides_another_s() -> None:
    assert set(READINGS) == set(Language)
    for language, reading in READINGS.items():
        assert isinstance(reading, LanguageReading) and type(reading).language is language
        assert "read" not in vars(type(reading)) and "under" not in vars(type(reading)), "the shared step is one"


# ── Swift ───────────────────────────────────────────────────────────────────────────────────────────────────────────
PACKAGE = textwrap.dedent('''\
    // swift-tools-version: 5.9
    import PackageDescription

    let package = Package(
        name: "App",
        dependencies: [.package(url: "https://example.org/runtime.git", from: "1.0.0")],
        targets: [
            .executableTarget(name: "App", dependencies: ["Kit"], path: "Sources/App"),
            .target(name: "Kit", dependencies: [.product(name: "Runtime", package: "runtime")], path: "Sources/Kit"),
            .target(name: "TestGuard", path: "Sources/TestGuard"),
            .testTarget(name: "AppTests", dependencies: ["App", "TestGuard"], path: "Tests/AppTests"),
        ]
    )
    ''')
SITES = textwrap.dedent('''\
    enum Writer {
        struct Plan: Equatable {
            let to: String
            var shown: String { return to }
        }
        static func send(_ plan: Plan, via session: URLSession) {
            let note = """
            a { brace in a multi-line string
            """
            session.dataTask(with: URL(string: note)!) { _, _, _ in }.resume()
        }
    }
    extension Writer.Plan {
        func kept(_ r: URLRequest) {}
    }
    ''')
SWIFT_SINKS = {
    "network": "func f() { URLSession.shared.dataTask(with: u).resume() }\n",
    "subprocess": "func f() { let p = Process(); p.run() }\n",
    "log": "func f() { NSLog(\"x\") }\n",
    "disk": "func f() { try? data.write(to: url) }\n",
    "device_store": "func f() { UserDefaults.standard.set(x, forKey: \"k\") }\n",
}
SWIFT_NOT_SINKS = ("func note(_ s: String) {}\n", "func f() { _ = s.data(using: .utf8) }\n",
                   "func f() { sqlite3_open_v2(path, &db, SQLITE_OPEN_READONLY, nil) }\n",
                   "func f() { let h = FileHandle(forReadingAtPath: p) }\n")
SWIFT_SETTINGS = textwrap.dedent('''\
    [tool.regression-linter]
    parts.privacy.read = ["generated"]

    [tool.regression-linter.privacy]
    personal = "personal.json"
    sanitizers = []
    wrappers = []
    injected = []
    buckets = []
    transports = []
    python = []
    typescript = []

    [tool.regression-linter.privacy.tables]
    models = []
    repositories = []
    bases = []
    library_writes = []

    [[tool.regression-linter.privacy.swift]]
    name = "app"
    root = "app"
    logs = ["note"]
    personal = [{file = "app/Sources/Kit/Payloads.swift", types = ["Letter", "Letter.Part"]}]
    ''')


def swift_files() -> dict[str, str]:
    files = {"pyproject.toml": SWIFT_SETTINGS, "personal.json": json.dumps(PERSONAL), "app/Package.swift": PACKAGE,
             "app/Sources/App/Writer.swift": SITES,
             "app/Sources/Kit/Payloads.swift": "struct Letter: Codable {\n    struct Part {}\n    let body: String\n}\n"
                                               "struct Receipt {\n    let count: Int\n}\n",
             "app/Sources/Kit/Sender.swift": "func post(_ l: Letter) { print(l.body) }\nfunc count() { print(1) }\n",
             "app/Sources/Kit/Generated.swift": "enum Components {\n    enum Schemas {\n"
                                                "        struct NoteOut: Codable {\n            let text: String\n"
                                                "        }\n        struct Flag: Codable {}\n    }\n}\n",
             "app/Sources/Kit/Shown.swift": "func show(_ n: Components.Schemas.NoteOut) { note(n.text) }\n",
             "app/Sources/TestGuard/Guard.swift": "func guarded() { print(1) }\n",
             "app/Tests/AppTests/AppTests.swift": "func testIt() { print(1) }\n",
             ".gitattributes": "app/Sources/Kit/Generated.swift linguist-generated=true\n"}
    files.update({f"app/Sources/Kit/Sink{kind.title().replace('_', '')}.swift": body
                  for kind, body in SWIFT_SINKS.items()})
    files.update({f"app/Sources/Kit/Quiet{n}.swift": body for n, body in enumerate(SWIFT_NOT_SINKS)})
    return files


@pytest.fixture(scope="module")
def swift(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Measured]:
    return facts(repository(tmp_path_factory.mktemp("swift"), swift_files()))


def test_the_swift_reader_places_each_call_in_its_function(swift: dict[str, Measured]) -> None:
    """Nested types, a computed property, an extension, a function's own signature, a closure and a multi-line string
    holding a brace: each call lands in the function around it, and each of two calls of one key is counted."""
    path = "app/Sources/App/Writer.swift"
    assert swift["privacy.sink_calls"].sites[path] == (
        f"{path}::Writer.send::network", f"{path}::Writer.send::network#2", f"{path}::Writer.Plan.kept::network")
    assert SwiftSource(SITES).declared == ["Writer", "Writer.Plan"]


@pytest.mark.parametrize("kind", sorted(SWIFT_SINKS))
def test_each_swift_sink_kind_is_found(kind: str, swift: dict[str, Measured]) -> None:
    path = f"app/Sources/Kit/Sink{kind.title().replace('_', '')}.swift"
    assert f"f::{kind}" in sink_keys(swift, path)


@pytest.mark.parametrize("n", range(len(SWIFT_NOT_SINKS)))
def test_a_declaration_a_string_encoding_and_a_read_are_no_swift_sink(n: int, swift: dict[str, Measured]) -> None:
    path = f"app/Sources/Kit/Quiet{n}.swift"
    assert path in swift["privacy.files"].files and sink_keys(swift, path) == set()


def test_a_package_s_files_are_its_shipped_targets(swift: dict[str, Measured]) -> None:
    read = set(swift["privacy.files"].files)
    assert "app/Sources/App/Writer.swift" in read and "app/Sources/Kit/Sender.swift" in read
    assert not {"app/Sources/TestGuard/Guard.swift", "app/Package.swift"} & read, "a library only tests depend on"


def test_a_swift_file_that_names_a_personal_type_holds_one(swift: dict[str, Measured]) -> None:
    held = set(swift["privacy.holders"].files)
    assert {"app/Sources/Kit/Sender.swift", "app/Sources/Kit/Payloads.swift", "app/Sources/Kit/Shown.swift"} <= held
    assert "app/Sources/App/Writer.swift" not in held
    assert keys(swift["privacy.personal_types"]) == {
        "app/Sources/Kit/Payloads.swift::Letter", "app/Sources/Kit/Payloads.swift::Letter.Part",
        "app/Sources/Kit/Generated.swift::Components.Schemas.NoteOut"}
    assert {"app/Sources/Kit/Payloads.swift::Receipt", "app/Sources/Kit/Generated.swift::Components.Schemas.Flag"} \
        <= keys(swift["privacy.declared_types"])
    assert "Shown.swift::show::log" in {k.split("/")[-1] for k in keys(swift["privacy.sink_calls"])}
    assert not swift["privacy.carried"].files, "Swift's types are not followed"


@pytest.mark.parametrize(("text", "why"), [("struct A {\n    func b() {\n}\n", "braces"),
                                           ('let a = """\nopen\n', "strings")])
def test_a_swift_file_that_does_not_pair_is_unreadable_not_misread(text: str, why: str, tmp_path: pathlib.Path) -> None:
    with pytest.raises(SwiftUnreadable):
        SwiftSource(text)
    files = swift_files()
    files["app/Sources/Kit/Broken.swift"] = text
    found = facts(repository(tmp_path, files))
    assert keys(found["privacy.unreadable"]) == {f"app/Sources/Kit/Broken.swift::{why}"}


def test_a_manifest_whose_target_depends_on_what_is_not_a_target_s_name_is_unreadable(tmp_path: pathlib.Path) -> None:
    files = swift_files()
    files["app/Package.swift"] = PACKAGE.replace('dependencies: ["Kit"]', "dependencies: [kit]")
    found = facts(repository(tmp_path, files))
    assert keys(found["privacy.unreadable"]) == {"app/Package.swift::manifest"}
    assert not found["privacy.files"].files


# ── TypeScript, by the project's own compiler ───────────────────────────────────────────────────────────────────────
GENERATED = textwrap.dedent('''\
    export type NoteOut = Readonly<{ id: string; text: string }>;
    export type NotesFound = Readonly<{ notes: readonly NoteOut[] }>;
    ''')
#: Each rule of the TypeScript facts, as a page's module would write it, with the prediction.
TS_FLOWS = {
    "loggedAnswer": ("function loggedAnswer(answer: NoteOut): void {\n  console.log(answer);\n}\n", True),
    "loggedId": ("function loggedId(answer: NoteOut): void {\n  console.log(answer.id);\n}\n", False),
    "loggedLength": ("function loggedLength(answer: NoteOut): void {\n  console.log(answer.text.length);\n}\n", False),
    "keptRows": ("function keptRows(rows: readonly NoteOut[]): void {\n"
                 "  localStorage.setItem(\"rows\", JSON.stringify(rows));\n}\n", True),
    "keptAlias": ("function keptAlias(found: NotesFound): void {\n  const words = found.notes[0].text;\n"
                  "  sessionStorage.setItem(\"last\", words);\n}\n", True),
    "postedCount": ("function postedCount(found: NotesFound): void {\n  postMessage(found.notes.length);\n}\n", False),
}
TS_SETTINGS = textwrap.dedent('''\
    [tool.regression-linter]
    extend-exclude = ["web/lib/hidden.ts"]
    parts.privacy.read = ["generated"]

    [tool.regression-linter.privacy]
    personal = "personal.json"
    sanitizers = []
    wrappers = []
    injected = []
    buckets = []
    transports = []
    python = []
    swift = []

    [tool.regression-linter.privacy.tables]
    models = []
    repositories = []
    bases = []
    library_writes = []

    [[tool.regression-linter.privacy.typescript]]
    name = "web"
    root = "web"
    generated = "web/lib/types.generated.ts"
    untyped = []
    ''')


@pytest.fixture(scope="module")
def compiler() -> pathlib.Path:
    """The TypeScript compiler `node` resolves from this repository, which a made-up project is handed."""
    try:
        done = subprocess.run(["node", "-p", f"require.resolve('typescript/package.json', {{paths: ['{ROOT}']}})"],
                              capture_output=True, text=True, check=False)
    except FileNotFoundError:
        pytest.skip("node is not installed: the TypeScript facts are read by the project's own compiler, run by it")
    if done.returncode != 0:
        pytest.skip("no typescript where node resolves it from this repository: `npm install --no-save typescript`")
    return pathlib.Path(done.stdout.strip()).parent


def web(root: pathlib.Path, compiler: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    every = {"pyproject.toml": TS_SETTINGS, "personal.json": json.dumps(PERSONAL), ".gitignore": "node_modules/\n",
             "web/lib/types.generated.ts": GENERATED, ".gitattributes": "web/lib/*.generated.ts linguist-generated\n",
             **files}
    made = repository(root, every)
    (made / "web" / "node_modules").mkdir()
    (made / "web" / "node_modules" / "typescript").symlink_to(compiler, target_is_directory=True)
    return made


@pytest.fixture(scope="module")
def typescript(tmp_path_factory: pytest.TempPathFactory, compiler: pathlib.Path) -> dict[str, Measured]:
    body = 'import type { NoteOut, NotesFound } from "./types.generated";\n\n' + "\n".join(
        source for source, _ in TS_FLOWS.values())
    return facts(web(tmp_path_factory.mktemp("web"), compiler, {"web/lib/fixture.ts": body}))


@pytest.mark.parametrize("site", sorted(TS_FLOWS))
def test_the_typescript_facts_follow_each_rule(site: str, typescript: dict[str, Measured]) -> None:
    path = "web/lib/fixture.ts"
    assert {k for k in sink_keys(typescript, path) if k.startswith(site + "::")}, f"no sink found in {site}"
    assert bool({k for k in carried_keys(typescript, path) if k.startswith(site + "::")}) is TS_FLOWS[site][1]


def test_the_typescript_facts_name_the_holders_and_the_generated_types(typescript: dict[str, Measured]) -> None:
    assert set(typescript["privacy.holders"].files) == {"web/lib/fixture.ts", "web/lib/types.generated.ts"}
    assert keys(typescript["privacy.personal_types"]) == {"web/lib/types.generated.ts::NoteOut",
                                                          "web/lib/types.generated.ts::NotesFound"}


def test_a_file_the_repository_leaves_out_is_never_opened(tmp_path: pathlib.Path, compiler: pathlib.Path) -> None:
    """A file read imports one the repository leaves out, whose value is personal: were it opened, the call would
    carry it. Left out, the import is unresolved, and the call carries nothing; named nowhere, it does."""
    files = {"web/lib/hidden.ts": 'import type { NoteOut } from "./types.generated";\n'
                                  'export const leaked: NoteOut = { id: "1", text: "words" };\n',
             "web/lib/reader.ts": 'import { leaked } from "./hidden";\n\nexport function told(): void {\n'
                                  '  console.log(leaked);\n}\n'}
    hidden = facts(web(tmp_path / "hidden", compiler, files))
    assert "web/lib/hidden.ts" not in hidden["privacy.files"].files
    assert sink_keys(hidden, "web/lib/reader.ts") == {"told::log"} and not carried_keys(hidden, "web/lib/reader.ts")
    shown = {**files, "pyproject.toml": TS_SETTINGS.replace('extend-exclude = ["web/lib/hidden.ts"]\n', "")}
    seen = facts(web(tmp_path / "shown", compiler, shown))
    assert carried_keys(seen, "web/lib/reader.ts") == {"told::log"}
