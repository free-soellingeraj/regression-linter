"""The security part: a made-up shop's parcel tool in Python, TypeScript and Swift. Each act's sites, the functions
that hold them and the outside values that reach them are counted; what is written out, cleaned or chosen from a
table is not a flow; a tool that takes the line it runs from a server's answer counts one flow more than the same
tool taking it from its own table; and two objects of one class made from different values stay apart."""
from __future__ import annotations

import pathlib
import subprocess

from regression_linter.data import build
from regression_linter.metrics import (ATTACK_SURFACE_METRIC, NAMED_BY, NOT_JUDGED, TAINTED_OBJECT_PROPAGATION,
                                       WEAKNESS_ENUMERATION, Antipattern, Better)
from regression_linter.quality.area import RegressionData
from regression_linter.quality.security import FLOW, SURFACE, Act, Number, Origin

#: The shop's label tool. `{printed}` is how it prints a label: from its own table, or from the depot's answer.
TOOL = '''import argparse
import json
import pathlib
import subprocess
import urllib.request


class Depot:
    def __init__(self, address: str) -> None:
        self.address = address

    def asked(self, path: str) -> dict:
        with urllib.request.urlopen(self.address + path) as answer:
            return json.loads(answer.read().decode())


class Desk:
    def __init__(self, args: argparse.Namespace) -> None:
        self.depot = Depot(args.depot)


class Labels:
    LINES = {"label": "label-printer --to {address}"}

    @staticmethod
    def ran(line: str) -> None:
        subprocess.run(line.split())

    def printed(self, desk: Desk) -> None:
{printed}
'''
#: The address named on the command line is filled into a line of the tool's own table, which is split and run.
FROM_OWN_TABLE = '        self.ran(self.LINES["label"].format(address=desk.depot.address))'
#: The depot's answer says what to run and which file to write.
FROM_THE_ANSWER = ('        way = desk.depot.asked("/ways")\n'
                   '        self.ran(str(way["run"]))\n'
                   '        pathlib.Path(str(way["file"])).write_text(str(way["entry"]))')
ACTS = '''import os
import pickle
import sqlite3
import ssl
import subprocess
import sys
import urllib.request

import yaml

CARRIERS = {"post": "post-cli send", "bike": "bike-cli go"}


def gate(line: list[str]) -> None:
    subprocess.run(line)
    subprocess.Popen(line)


def weighed() -> None:
    gate(["scale", str(int(sys.argv[1]))])
    gate(CARRIERS[sys.argv[2]].split())


def aside() -> None:
    os.system("date")


def summed() -> None:
    eval(input("sum: "))
    pickle.loads(open("orders.bin", "rb").read())
    yaml.load(open("shop.yaml"), Loader=yaml.SafeLoader)
    yaml.load(os.environ["SHOP"])
    getattr(sys, "argv")
    getattr(sys, sys.argv[3])


def kept() -> None:
    with open(os.environ["OUT"], "w") as out:
        out.write("done")
    with open("shop.yaml") as held:
        held.read()


def found(db: sqlite3.Connection) -> None:
    db.execute("select 1")
    db.execute("select * from orders where id = ?", (sys.argv[4],))
    db.execute(f"select * from orders where id = {sys.argv[4]}")


def unchecked() -> None:
    urllib.request.urlopen("https://shop.example.com", context=ssl._create_unverified_context())
    ssl.create_default_context().check_hostname = False
'''
WEB = '''import { exec, spawn } from "node:child_process";
import * as fs from "fs";
import https from "https";

const CARRIERS: Record<string, string> = { post: "post-cli send", bike: "bike-cli go" };

function ran(line: string): void {
  spawn(line.split(" ")[0], line.split(" ").slice(1));
}

export function fromOwnTable(): void {
  const address = process.argv[2];
  ran(`label-printer --to ${address}`);
}

export async function fromTheAnswer(depot: string): Promise<void> {
  const answer = await fetch(depot + "/ways");
  const way = await answer.json();
  ran(String(way.run));
}

export function chosen(): void {
  exec(CARRIERS[process.argv[3]]);
}

class Orders {
  constructor(private db: { query(sql: string, values?: unknown[]): unknown }) {}

  one(id: string): unknown {
    this.db.query("select 1");
    this.db.query("select * from orders where id = $1", [id]);
    return this.db.query("select * from orders where id = " + process.env.ORDER);
  }

  kept(name: string): void {
    fs.writeFileSync(name, "done");
  }

  keptFromRequest(req: { body: { name: string } }): void {
    this.kept(req.body.name);
  }
}

export const sum = (text: string) => eval(text);

fetch("https://shop.example.com/sum").then((answer) => answer.text()).then((body) => {
  eval(body);
});

export function insecure(): void {
  https.request({ host: "shop.example.com", rejectUnauthorized: false });
  process.env.NODE_TLS_REJECT_UNAUTHORIZED = "0";
}

export function page(target: HTMLElement): void {
  target.innerHTML = "<b>shop</b>";
  target.innerHTML = location.hash;
  const plugin = require(process.argv[4]);
  const fixed = require("./fixed");
  plugin(fixed);
}
'''
PAGE = '''import { useSearchParams } from "next/navigation";

export function Page({ note }: { note: string }) {
  const params = useSearchParams();
  const next = params.get("next");
  return (
    <div>
      <a href="/orders">orders</a>
      <a href={next}>next</a>
      <p dangerouslySetInnerHTML={{ __html: note }} />
    </div>
  );
}
'''
APP = r'''import Foundation

let carriers = ["post": "/usr/bin/post-cli", "bike": "/usr/bin/bike-cli"]

struct Parcels {
    func ran(_ line: String) throws {
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        task.arguments = line.split(separator: " ").map(String.init)
        try task.run()
    }

    func fromOwnTable() throws {
        let address = CommandLine.arguments[1]
        try ran("label-printer --to \(address)")
    }

    func fromTheAnswer(depot: URL) {
        URLSession.shared.dataTask(with: depot) { data, _, _ in
            let way = String(data: data!, encoding: .utf8)!
            try? self.ran(way)
        }.resume()
    }

    func chosen() throws {
        let task = Process()
        task.launchPath = carriers[CommandLine.arguments[2]]
        task.launch()
    }
}

final class Orders {
    var db: OpaquePointer?

    func one() {
        sqlite3_exec(db, "select 1", nil, nil, nil)
        let wanted = ProcessInfo.processInfo.environment["ORDER"] ?? ""
        sqlite3_exec(db, "select * from orders where id = \(wanted)", nil, nil, nil)
    }

    func kept(name: String) throws {
        try "done".write(toFile: name, atomically: true, encoding: .utf8)
    }

    func keptFromInput() throws {
        try kept(name: readLine() ?? "")
    }

    func unchecked(trust: SecTrust) -> URLCredential {
        return URLCredential(trust: trust)
    }

    func loaded(path: String) -> Any? {
        let name = try? String(contentsOfFile: path)
        return NSClassFromString(name ?? "")
    }
}
'''
FILES = {
    "shop/tool.py": TOOL.replace("{printed}", FROM_OWN_TABLE),
    "shop/acts.py": ACTS,
    # A test's own sites are not the program's: tests are left out of every part.
    "shop/tests/test_acts.py": "import os\n\n\ndef test_date() -> None:\n    os.system(os.environ['LINE'])\n",
    "web/tool.ts": WEB,
    "web/Page.tsx": PAGE,
    "app/Sources/Shop/Tool.swift": APP,
}
#: What the shop holds, act by act: Python's, TypeScript's and Swift's, as each line says.
EXPECTED = {
    # `run`, `Popen` and `os.system`, and `Labels.ran`: `gate` holds two forms of the act and is one place. `spawn`
    # in `ran` and `exec` in `chosen`. `executableURL` and `arguments` in `ran`, `launchPath` in `chosen`.
    "security.run_sites": 4 + 2 + 3, "security.run_places": 3 + 2 + 2,
    # The address from the command line, filled into a line that is split and run; in TypeScript and Swift the
    # depot's answer reaches `ran` too. A number, and a line chosen from a table by an outside key, are no flow.
    "security.run_flows": 1 + 2 + 2,
    # `eval`, `pickle.loads`, `yaml.load` with no safe loader and `getattr` by a name not written out, in one
    # function. `eval` twice and `require` by a name not written out, in three. `NSClassFromString`.
    "security.evaluate_sites": 4 + 3 + 1, "security.evaluate_places": 1 + 3 + 1,
    # Standard input, a file, the environment and the command line; the network's answer and the command line;
    # a file.
    "security.evaluate_flows": 4 + 2 + 1,
    # `open` to write, `writeFileSync`, `write(toFile:)`: each path from outside. A file opened to read is no site.
    "security.write_sites": 3, "security.write_places": 3, "security.write_flows": 3,
    # A statement built from an outside value, once in each language; one written out is no site, with its
    # values beside it or without.
    "security.query_sites": 3, "security.query_places": 3, "security.query_flows": 3,
    # `innerHTML` twice (markup is a site even written out); a link not written out and `dangerouslySetInnerHTML`.
    # The link written out is no site. The request reaches `innerHTML` once and the link once.
    "security.draw_sites": 4, "security.draw_places": 2, "security.draw_flows": 2,
    # An unverified context and `check_hostname = False`; `rejectUnauthorized: false` and the environment's
    # switch; a credential made from the trust handed over.
    "security.unverified_sites": 2 + 2 + 1, "security.unverified_places": 3,
    "security.flows_from_command_line": 3 + 2 + 1, "security.flows_from_network": 0 + 2 + 1,
    "security.flows_from_file": 1 + 0 + 1, "security.flows_from_environment": 2 + 1 + 1,
    "security.flows_from_standard_input": 1 + 0 + 1, "security.flows_from_request": 0 + 3 + 0,
    "security.python.sites": 12, "security.python.places": 7, "security.python.flows": 7,
    "security.typescript.sites": 13, "security.typescript.places": 10, "security.typescript.flows": 8,
    "security.swift.sites": 7, "security.swift.places": 6, "security.swift.flows": 5,
}


def repository(root: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    for path, body in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def totals(data: RegressionData) -> dict[str, int | float]:
    return {each.name: each.total for each in data.metrics}


def counted(root: pathlib.Path, files: dict[str, str]) -> dict[str, int | float]:
    return totals(build(repository(root, files), "security"))


def test_each_acts_sites_places_and_flows_are_counted_in_each_language(tmp_path: pathlib.Path) -> None:
    assert counted(tmp_path, FILES) == EXPECTED


def test_a_metric_names_its_files_and_the_tests_are_left_out(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path, FILES), "security")
    files = {each.name: each.files for each in data.metrics}
    assert files["security.run_places"] == {"shop/acts.py": 2, "shop/tool.py": 1, "web/tool.ts": 2,
                                            "app/Sources/Shop/Tool.swift": 2}
    assert files["security.flows_from_request"] == {"web/Page.tsx": 1, "web/tool.ts": 2}
    assert files["security.swift.flows"] == {"app/Sources/Shop/Tool.swift": 5}


def test_a_line_taken_from_a_servers_answer_is_one_flow_more_than_one_from_the_tools_own_table(
        tmp_path: pathlib.Path) -> None:
    own = counted(tmp_path / "own", {"tool.py": TOOL.replace("{printed}", FROM_OWN_TABLE)})
    answered = counted(tmp_path / "answered", {"tool.py": TOOL.replace("{printed}", FROM_THE_ANSWER)})
    back = counted(tmp_path / "back", {"tool.py": TOOL.replace("{printed}", FROM_OWN_TABLE)})
    # The address named on the command line is filled into a line that is split and run: a flow, with no shell.
    assert (own["security.run_flows"], own["security.flows_from_command_line"]) == (1, 1)
    assert (own["security.write_flows"], own["security.flows_from_network"]) == (0, 0)
    # The answer decides what is run, where the command line did, and which file is written, where nothing did.
    assert (answered["security.run_flows"], answered["security.write_flows"]) == (1, 1)
    assert (answered["security.flows_from_command_line"], answered["security.flows_from_network"]) == (0, 2)
    assert answered["security.python.flows"] == own["security.python.flows"] + 1
    assert back == own
    # The places that run a program are the same in both: the surface did not grow, what reaches it did.
    assert own["security.run_places"] == answered["security.run_places"] == 1


def test_a_gate_with_two_forms_of_an_act_is_one_place_and_a_second_function_is_another(
        tmp_path: pathlib.Path) -> None:
    gate = ("import subprocess\n\n\ndef gate(line: list[str]) -> None:\n    subprocess.run(line)\n"
            "    subprocess.Popen(line)\n")
    one = counted(tmp_path / "one", {"gate.py": gate})
    assert (one["security.run_sites"], one["security.run_places"]) == (2, 1)
    beside = gate + "\n\ndef beside(line: list[str]) -> None:\n    subprocess.check_output(line)\n"
    two = counted(tmp_path / "two", {"gate.py": beside})
    assert (two["security.run_sites"], two["security.run_places"]) == (3, 2)
    # A function inside the gate is part of it; the code of a file outside any function is one place.
    inside = gate + ("    def again() -> None:\n        subprocess.call(line)\n    again()\n\n\n"
                     "subprocess.run(['date'])\n")
    three = counted(tmp_path / "three", {"gate.py": inside})
    assert (three["security.run_sites"], three["security.run_places"]) == (4, 2)


def test_two_objects_of_one_class_made_from_different_values_stay_apart(tmp_path: pathlib.Path) -> None:
    body = ("import os\nimport subprocess\n\n\nclass Printer:\n    def __init__(self, line: str) -> None:\n"
            "        self.line = line\n\n\ndef fixed() -> None:\n    printer = Printer('label-printer')\n"
            "    subprocess.run([printer.line])\n\n\ndef named() -> None:\n"
            "    printer = Printer(os.environ['PRINTER'])\n    subprocess.run([printer.line])\n")
    found = counted(tmp_path, {"printers.py": body})
    assert (found["security.run_places"], found["security.run_flows"]) == (2, 1)
    assert found["security.flows_from_environment"] == 1


def test_a_value_is_followed_through_the_files_own_functions_fields_and_what_they_hand_back(
        tmp_path: pathlib.Path) -> None:
    body = ("import subprocess\nimport sys\n\n\nclass Order:\n    def __init__(self) -> None:\n"
            "        self.parts: list[str] = []\n\n    def noted(self, part: str) -> None:\n"
            "        self.parts.append(part)\n\n    def line(self) -> list[str]:\n"
            "        return ['pack', *self.parts]\n\n\n"
            "def packed(order: Order) -> None:\n    subprocess.run(order.line())\n\n\n"
            "def main() -> None:\n    order = Order()\n    order.noted(sys.argv[1])\n    packed(order)\n")
    found = counted(tmp_path, {"orders.py": body})
    assert (found["security.run_flows"], found["security.flows_from_command_line"]) == (1, 1)


def test_a_route_handlers_parameters_and_a_commands_are_values_from_outside(tmp_path: pathlib.Path) -> None:
    body = ("import subprocess\n\nimport click\nfrom fastapi import FastAPI\n\napp = FastAPI()\n\n\n"
            "@app.post('/labels')\ndef printed(name: str) -> None:\n    subprocess.run(['label-printer', name])\n\n\n"
            "@click.command()\ndef weighed(scale: str) -> None:\n    subprocess.run([scale])\n\n\n"
            "def plain(scale: str) -> None:\n    subprocess.run([scale])\n")
    found = counted(tmp_path, {"routes.py": body})
    assert (found["security.run_places"], found["security.run_flows"]) == (3, 2)
    assert (found["security.flows_from_request"], found["security.flows_from_command_line"]) == (1, 1)


def test_a_python_file_that_does_not_parse_is_named_and_not_counted(tmp_path: pathlib.Path) -> None:
    files = {"broken.py": "import os\nos.system(\n", "fine.py": "import os\nos.system('date')\n"}
    data = build(repository(tmp_path, files), "security")
    assert data.unparsed == ("broken.py",)
    assert totals(data)["security.run_sites"] == 1


def test_every_number_says_what_it_is_and_the_judged_ones_name_their_works(tmp_path: pathlib.Path) -> None:
    data = build(repository(tmp_path, FILES), "security")
    said = {each.name: each.metric for each in data.metrics}
    assert set(said) == set(EXPECTED)
    for act in Act:
        assert said[f"security.{act}_sites"] == NOT_JUDGED
        assert said[f"security.{act}_places"] == SURFACE
    assert "security.unverified_flows" not in said
    assert {said[f"security.{act}_flows"] for act in Act if act is not Act.UNVERIFIED} == {FLOW}
    assert {said[f"security.flows_from_{origin}"] for origin in Origin} == {NOT_JUDGED}
    assert (Number.SITES.metric, Number.PLACES.metric, Number.FLOWS.metric) == (NOT_JUDGED, SURFACE, FLOW)
    assert (SURFACE.better, SURFACE.antipattern, SURFACE.source) == (
        Better.LOWER, Antipattern.SOLUTION_SPRAWL, ATTACK_SURFACE_METRIC)
    assert (FLOW.better, FLOW.antipattern, FLOW.source) == (
        Better.LOWER, Antipattern.INJECTION, TAINTED_OBJECT_PROPAGATION)
    assert NAMED_BY[Antipattern.INJECTION] == WEAKNESS_ENUMERATION
