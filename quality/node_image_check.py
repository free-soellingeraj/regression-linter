"""THE NODE IMAGE CHECK — what CI checks about the attestation (docs/plans/pii-pipe-check.md
§6.1, PC7).

Aaron, 2026-11-19: attestation is shown, and checked in CI. This is the CI half: it builds the
storage node's image, runs it, and checks the attestation the running image gives with every
checker the clients and `mb` use. It goes red on a broken attestation; the product never stops for
anything here (the only gate is the owner's device releasing a key, `tests/test_attestation_gates.py`).

THE STEPS (`NodeImageCheck.run`, each raising its own `NodeImageFailed`):

1. BUILD each image from `prototypes/node/Dockerfile` (`Target`: the node's, then the
   inference cell's, each named by `--target`) for this machine's platform, to an
   OCI layout, and read its manifest digest: the quantity Confidential Space reports as
   `image_digest`. Built a second time and compared; until phase 4 PR 4.1 makes the build
   reproducible, a difference is recorded, not red. The second build uses Docker's cache, so what
   it compares is the cached build with itself. That is the run `ci-local.sh` makes: its weight is
   the cached build's. With `--reproducible` the step is instead two CLEAN builds of the commit by
   the node's own release tool (`prototypes/node/release/image_build.py`:
   its tree, a fresh builder on the pinned BuildKit, no cache, `SOURCE_DATE_EPOCH`,
   `rewrite-timestamp`), red unless they agree, and the first is run
   (docs/plans/public-transparency-log.md §3; minutes per build). The record says which
   ran (`clean_builds`), and the attestation carries the record.
1a. NOTICES: each built image holds the licence text of every native part of it that is not ours.
   The node's release tool reads the image from inside it (its native distributions, found from
   their files, the Rust crates their SBOMs name, and every text in its notices folder) and holds
   that to the node's `third_party/notices.toml`
   (`prototypes/node/release/notices.py`); red on anything missing.
2. RUN it as the local system does (`fleet setup`, then `node`), with the node's image
   setting naming the digest and its image-log setting a log, written here, that holds it: on the
   stand-in the launcher then states the image that runs (`Parts._stand_in_image`).
3. FETCH its attestation at door 3 and the certificate it served (`mb`'s `StorageServer.asked`).
4. CHECK it with all four checkers on the same cases, written to `<repository>/.live-evidence/`:
   the reference (`prototypes/node/tests/test_live_evidence.py`), the browser's
   (`prototypes/matter-web/scripts/attest-check.mjs`), the Vault's (`LiveEvidenceTests`, run with
   `swift test --filter`), and `mb`'s (`StorageServer.checks`). Each case says what every checker
   must say: the node as it is (`accept`, naming the image built); the same evidence against a log
   without its digest (`image_not_in_log`); and another key's certificate presented with it
   (`other_key`, from the shared channel vectors).
5. BIND: the reference's live test also checks the served certificate certifies the attested TLS
   key and that a connection pinned to that key completes.
6. THE INFERENCE CELL (docs/plans/attested-inference.md, AI2): the same folder's
   `inference` target, built as step 1 builds the node's, run under the stand-in with the node's
   fleet folder (read only, for the vendor's key) and a read-only file system, and checked the way
   a node will check it before it sends a question: the reference's live cell test
   (`prototypes/node/tests/test_live_cell.py`) holds `AttestationCheck` for
   `Component.INFERENCE` to accept it, the same evidence against a log without its digest
   (`image_not_in_log`) and checked as a node (`other_component`) to be refused, its certificate
   to certify the attested TLS key, and one question put through `AttestedTransport.holding` to
   be answered by its model and counted at its health door. Its cases are written to
   `<repository>/.live-cell/`, apart from the node's: the Vault and the browser check nodes.
7. RECORD: the digests, each checker's verdicts and the hash of the pipe report at the commit
   checked (`pii_pipe.py --report --at`, what anyone with the source regenerates), for
   `ci-local.sh` to put in its attestation.

    prototypes/server/.venv/bin/python -m tools.ci.quality.node_image_check --out <record.json> [--reproducible]

Docker is a prerequisite. The first build compiles llama.cpp in the image (minutes); later builds
use Docker's cache.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import functools
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import shutil
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from enum import StrEnum
from types import ModuleType
from typing import final

from pydantic import BaseModel, ConfigDict

from tools.ci.quality.minimum_set import REPO
from tools.ci.quality.pii_pipe import AtCommit

NODE = REPO / "prototypes" / "node"
WEB = REPO / "prototypes" / "matter-web"
VAULT = REPO / "prototypes" / "app"
MB = REPO / "prototypes" / "local" / "mb"
LIVE = REPO / ".live-evidence"
LIVE_CELL = REPO / ".live-cell"
VECTORS = NODE / "vectors" / "owner-device-v1.json"
PARTS = NODE / "node" / "parts.py"
#: The node's reproducible build, run as the node's public repository runs it: from the node's folder.
RELEASE_TOOL = NODE / "release" / "image_build.py"
RELEASE_MODULE = "release.image_build"
#: The image's third-party notices, held to the node's manifest by the same tool's other module.
NOTICES_MODULE = "release.notices"
FLEET_MAP_SOURCE = NODE / "fleet" / "map.py"
PYTHON_LIVE_TEST = "prototypes/node/tests/test_live_evidence.py"
PYTHON_CELL_TEST = "prototypes/node/tests/test_live_cell.py"
SWIFT_LIVE_TEST = "LiveEvidenceTests"
ACCEPT = "accept"
#: What an image's log entry calls each component (`node.domains.types.Component`).
NODE_COMPONENT, INFERENCE_COMPONENT = "node", "inference"


class NodeImageFailed(Exception):
    """The image check found the attestation broken, or could not get as far as checking it."""


class BuildFailed(NodeImageFailed):
    """The image did not build, or its layout names no single manifest."""


class NoticesMissing(NodeImageFailed):
    """A built image lacks a licence text its native parts need (step 1a)."""


class NodeDidNotStart(NodeImageFailed):
    """The image ran and its node did not come to answer at its public doors."""


class CheckerDisagrees(NodeImageFailed):
    """A checker gave a case a verdict other than the one every checker must give it."""


class Case(StrEnum):
    """What each checker is given, and what it must say of it."""
    ACCEPTED = "accepted"        # the node as it is
    UNLISTED = "unlisted"        # the same evidence, against a log without the image's digest
    FOREIGN = "foreign"          # the same evidence, with another key's certificate

    @property
    def expect(self) -> str:
        match self:
            case Case.ACCEPTED:
                return ACCEPT
            case Case.UNLISTED:
                return "image_not_in_log"
            case Case.FOREIGN:
                return "other_key"


class Checker(StrEnum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"
    SWIFT = "swift"
    MB = "mb"


class Target(StrEnum):
    """The images the node's folder builds: the Dockerfile's two targets."""
    NODE = "node"                # the storage node, the Dockerfile's last stage
    INFERENCE = "inference"      # the inference cell

    @property
    def tag(self) -> str:
        """What Docker calls the image this check runs."""
        return f"matterboard-{self.value}:image-check"


class CellCase(StrEnum):
    """What the reference checker is given of the inference cell, and what it must say of it."""
    ACCEPTED = "accepted"        # the cell as it is, checked as an inference cell
    UNLISTED = "unlisted"        # the same evidence, against a log without the cell's digest
    AS_A_NODE = "as_a_node"      # the same evidence, checked as a node

    @property
    def expect(self) -> str:
        match self:
            case CellCase.ACCEPTED:
                return ACCEPT
            case CellCase.UNLISTED:
                return "image_not_in_log"
            case CellCase.AS_A_NODE:
                return "other_component"

    @property
    def component(self) -> str:
        """What the case checks the cell as."""
        return NODE_COMPONENT if self is CellCase.AS_A_NODE else INFERENCE_COMPONENT


class Built(BaseModel):
    """One target, built twice (step 1), and loaded into Docker to run."""
    model_config = ConfigDict(frozen=True)
    digest: str
    second_digest: str
    running: str


class Reproduced(BaseModel):
    """What the node's release tool prints with `--json` (`release.image_build.Reproduced`),
    as much as this reads: the one digest both clean builds gave, and their layouts."""
    model_config = ConfigDict(frozen=True)
    image: str
    layouts: tuple[pathlib.Path, pathlib.Path]


class CellRecord(BaseModel):
    """What step 6 found of the inference cell: its build, as step 1 records the node's, and the
    reference checker's verdict on each case."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    digest: str
    second_digest: str
    reproducible: bool
    running: str
    cell: str                        # the name its attestation gives
    image_named: str                 # the image its attestation names
    verdicts: Mapping[CellCase, str]


class Record(BaseModel):
    """What the check found, for `ci-local.sh`'s attestation (`tools/ci/suites/local_ci_attestation.py`)."""
    model_config = ConfigDict(frozen=True, extra="forbid")
    source_sha: str
    digest: str                      # the image's manifest digest: what Confidential Space reports
    second_digest: str               # the second build's
    reproducible: bool               # the two agree (with Docker's cache: not yet a reproducibility claim)
    clean_builds: bool               # the two builds were clean builds of the commit (`--reproducible`), so
                                     # `reproducible` is the claim; False: the cached build ci-local.sh runs
    running: str                     # the image the node ran, as Docker names it
    node: str
    cell: str
    image_named: str                 # the image the node's attestation names
    verdicts: Mapping[Checker, Mapping[Case, str]]
    inference: CellRecord
    pipe_report_sha256: str


class Source:
    """Values the node's own source defines, read by AST so this restates none of them."""

    @staticmethod
    @functools.cache
    def constant(path: pathlib.Path, name: str) -> str:
        """The string a module (or a class in it) assigns to `name`."""
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            match node:
                case ast.Assign(targets=[ast.Name(id=target)], value=ast.Constant(value=str() as value)) \
                        if target == name:
                    return value
        raise NodeImageFailed(f"{path.name} no longer defines {name}")


class Anchors:
    """The fleet's published anchors, as the fleet's map holds them (JSON)."""

    @staticmethod
    def images(anchors: Mapping[str, object]) -> list[object]:
        """Their image list. Raises `NodeImageFailed` when they hold none."""
        match anchors.get("images"):
            case list() as images:
                return images
        raise NodeImageFailed("the fleet's anchors list no images")


class Mb:
    """`mb`, imported from its file (it has no `.py`), as `mb_device._mb` imports it."""

    @staticmethod
    @functools.cache
    def module() -> ModuleType:
        loader = importlib.machinery.SourceFileLoader("mb", str(MB))
        spec = importlib.util.spec_from_loader("mb", loader)
        if spec is None:
            raise NodeImageFailed("mb could not be loaded")
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module


class NodeImageCheck:
    """One run of the check, in `work` (a folder it may fill)."""
    BUILD = ("docker", "buildx", "build", "--provenance=false", "--sbom=false")
    #: What each container this check runs is called, before what tells it apart.
    CONTAINER = "matterboard-image-check"
    NODE_NAME, CELL = "image-check-1", "image-check"
    PUBLIC_PORT, OPERATIONS_PORT, OUTSIDE_PORT = 8801, 8901, 8443
    INFERENCE_NAME, INFERENCE_PORT, INFERENCE_HEALTH_PORT = "image-check-inference-1", 8810, 8910
    FLEET = "/fleet"
    IMAGE_LOG = "image-log.json"
    READY_SECONDS, POLL_SECONDS = 240.0, 1.0
    LOG_TAIL = "60"

    def __init__(self, work: pathlib.Path, clean: bool = False) -> None:
        """`clean`: step 1 is two clean builds of the commit (`--reproducible`), not the cached build."""
        self.work, self.clean = work, clean

    @final
    def run(self) -> Record:
        node, cell = self.image(Target.NODE), self.image(Target.INFERENCE)
        for target in Target:
            self.notices(target)
        try:
            with self.node(node.digest, node.running) as address:
                attestation, anchors = self.cases(node.digest, address)
                verdicts = {Checker.PYTHON: self.python(), Checker.TYPESCRIPT: self.typescript(),
                            Checker.SWIFT: self.swift(), Checker.MB: self.mb()}
            with self.inference(cell.digest, self.work / "fleet") as (doors, health):
                cell_attestation = self.cell_cases(cell.digest, doors, health, anchors)
                cell_verdicts = self.cell_python()
        finally:
            shutil.rmtree(LIVE, ignore_errors=True)
            shutil.rmtree(LIVE_CELL, ignore_errors=True)
        self.agree(verdicts)
        sha = self._out(("git", "-C", str(REPO), "rev-parse", "HEAD"), BuildFailed).strip()
        return Record(source_sha=sha,
                      digest=node.digest, second_digest=node.second_digest,
                      reproducible=node.digest == node.second_digest, clean_builds=self.clean,
                      running=node.running,
                      node=self.NODE_NAME, cell=self.CELL, image_named=str(attestation["image"]),
                      verdicts=verdicts,
                      inference=CellRecord(digest=cell.digest, second_digest=cell.second_digest,
                                           reproducible=cell.digest == cell.second_digest, running=cell.running,
                                           cell=str(cell_attestation["node"]),
                                           image_named=str(cell_attestation["image"]), verdicts=cell_verdicts),
                      pipe_report_sha256=hashlib.sha256(AtCommit.report(sha)).hexdigest())

    # ── 1. build ──────────────────────────────────────────────────────────────────────────────
    def tag(self, target: Target) -> str:
        """What Docker calls `target`'s image while the check runs it."""
        return target.tag

    def image(self, target: Target) -> Built:
        """`target` built twice (two clean builds of the commit with `--reproducible`; else the
        cached build, twice) and loaded into Docker to run."""
        if self.clean:
            reproduced = self.reproduced(target)
            return Built(digest=reproduced.image, second_digest=reproduced.image,
                         running=self.loaded_layout(reproduced.layouts[0], target))
        return Built(digest=self.built(f"{target}-first.tar", target),
                     second_digest=self.built(f"{target}-second.tar", target), running=self.loaded(target))

    def built(self, name: str, target: Target) -> str:
        """Build `target` to an OCI layout and read the one manifest's digest from its index."""
        layout = self.work / name
        self._out((*self.BUILD, "--target", target.value, "--output", f"type=oci,dest={layout}", str(NODE)),
                  BuildFailed)
        with tarfile.open(layout) as tar:
            index = tar.extractfile("index.json")
            if index is None:
                raise BuildFailed("the image's layout has no index")
            manifests = json.load(index)["manifests"]
        if len(manifests) != 1:
            raise BuildFailed(f"the image's layout names {len(manifests)} manifests, not one")
        return str(manifests[0]["digest"])

    def loaded(self, target: Target) -> str:
        """The same build loaded into Docker to run, and the id Docker gives it."""
        self._out((*self.BUILD, "--target", target.value, "--load", "-t", self.tag(target), str(NODE)), BuildFailed)
        return self._out(("docker", "image", "inspect", self.tag(target), "--format", "{{.Id}}"), BuildFailed).strip()

    def reproduced(self, target: Target) -> Reproduced:
        """`--reproducible`: the commit checked, `target` built twice clean for this machine's
        platform by the node's release tool, which lives in the node's folder (the node's public
        repository runs it there); red (`BuildFailed`) unless both builds give one digest."""
        platform = self._out(("docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}}"), BuildFailed).strip()
        said = self._done((sys.executable, "-m", RELEASE_MODULE, "--sha", "HEAD", "--target", target.value,
                           "--platform", platform, "--keep", str(self.work / "layouts" / target.value), "--json"),
                          BuildFailed, cwd=NODE).stdout
        return Reproduced.model_validate_json(said.strip().splitlines()[-1])

    def loaded_layout(self, layout: pathlib.Path, target: Target) -> str:
        """A clean build's layout loaded into Docker to run, tagged, and the id Docker gives it
        (`docker load` names it by its digest)."""
        said = self._out(("docker", "load", "--input", str(layout)), BuildFailed)
        self._out(("docker", "tag", said.strip().splitlines()[-1].rpartition(" ")[2], self.tag(target)), BuildFailed)
        return self._out(("docker", "image", "inspect", self.tag(target), "--format", "{{.Id}}"), BuildFailed).strip()

    # ── 1a. notices ─────────────────────────────────────────────────────────────────────────
    def notices(self, target: Target) -> None:
        """`target`'s image read from inside it, with the node's folder mounted read-only for the
        tool, and held to the manifest here; red (`NoticesMissing`) on anything it lacks."""
        inventory = self.work / f"{target}-notices.json"
        inventory.write_text(self._done(
            ("docker", "run", "--rm", "--network", "none", "--entrypoint", "python", "-e", "PYTHONDONTWRITEBYTECODE=1",
             "-v", f"{NODE}:/node:ro", "-w", "/node", self.tag(target), "-m", NOTICES_MODULE, "--inventory"),
            NoticesMissing).stdout, encoding="utf-8")
        self._done((sys.executable, "-m", NOTICES_MODULE, "--check", str(inventory)), NoticesMissing, cwd=NODE)

    # ── 2. run ────────────────────────────────────────────────────────────────────────────────
    @contextlib.contextmanager
    def node(self, digest: str, running: str) -> Iterator[str]:
        """The node, running from the built image with the stand-in, and the address of its doors."""
        fleet = self.work / "fleet"
        fleet.mkdir()
        (fleet / self.IMAGE_LOG).write_text(json.dumps([{
            "component": "node", "image": digest, "source_sha": "0" * 40, "tier": "public",
            "logged_at": datetime.now(UTC).isoformat()}]), encoding="utf-8")
        settings = ("-e", f"{Source.constant(PARTS, 'IMAGE')}={digest}",
                    "-e", f"{Source.constant(PARTS, 'IMAGE_LOG')}={self.FLEET}/{self.IMAGE_LOG}",
                    "-v", f"{fleet}:{self.FLEET}")
        entry = "=".join((self.NODE_NAME, self.CELL, f"https://127.0.0.1:{self.PUBLIC_PORT}",
                          f"http://127.0.0.1:{self.OPERATIONS_PORT}",
                          f"https://{self.NODE_NAME}.localhost:{self.OUTSIDE_PORT}"))
        self._out(("docker", "run", "--rm", *settings, self.tag(Target.NODE), "setup", "--node", entry), NodeDidNotStart)
        port, name = self._free_port(), f"{self.CONTAINER}-{os.getpid()}"
        self._out(("docker", "run", "-d", "--name", name, *settings, "-p", f"127.0.0.1:{port}:{self.PUBLIC_PORT}",
                   self.tag(Target.NODE), "node", "--name", self.NODE_NAME, "--host", "0.0.0.0", "--port", str(self.PUBLIC_PORT),
                   "--operations-port", str(self.OPERATIONS_PORT), "--public-name", f"{self.NODE_NAME}.localhost"),
                  NodeDidNotStart)
        try:
            self._ready(name, port)
            yield f"127.0.0.1:{port}"
        finally:
            subprocess.run(("docker", "rm", "-f", name), capture_output=True, check=False)

    def _ready(self, name: str, port: int) -> None:
        """Wait until the node completes a TLS handshake at its public doors."""
        deadline = time.monotonic() + self.READY_SECONDS
        while time.monotonic() < deadline:
            if self._out(("docker", "inspect", "-f", "{{.State.Running}}", name), NodeDidNotStart).strip() != "true":
                break
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=self.POLL_SECONDS) as raw, \
                        Mb.module().StorageServer._unchecked().wrap_socket(raw, server_hostname="127.0.0.1"):
                    return
            except (OSError, ssl.SSLError):
                time.sleep(self.POLL_SECONDS)
        tail = subprocess.run(("docker", "logs", "--tail", self.LOG_TAIL, name), capture_output=True, text=True)
        raise NodeDidNotStart("the node did not answer at its public doors:\n" + tail.stdout + tail.stderr)

    @staticmethod
    def _free_port() -> int:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            return int(probe.getsockname()[1])

    # ── 3. fetch, and write the cases ─────────────────────────────────────────────────────────
    def cases(self, digest: str, address: str) -> tuple[Mapping[str, object], Mapping[str, object]]:
        """Fetch the attestation and the served certificate, and write each case every checker reads."""
        attestation, certificate = Mb.module().StorageServer.asked("https://" + address)
        fleet_map = json.loads((self.work / "fleet" / Source.constant(FLEET_MAP_SOURCE, "FLEET_MAP")).read_text())
        anchors = fleet_map["trust"]
        unlisted = {**anchors, "images": [e for e in anchors["images"] if e["image"] != digest]}
        channel = json.loads(VECTORS.read_text(encoding="utf-8"))["channel"]
        foreign = bytes.fromhex(next(v["certificate"] for v in channel if v["expect"] == Case.FOREIGN.expect))
        shutil.rmtree(LIVE, ignore_errors=True)
        for case, (trust, served) in {Case.ACCEPTED: (anchors, certificate), Case.UNLISTED: (unlisted, certificate),
                                      Case.FOREIGN: (anchors, foreign)}.items():
            folder = LIVE / case.value
            folder.mkdir(parents=True)
            files = {"attestation.json": json.dumps(attestation), "anchors.json": json.dumps(trust),
                     "cell.txt": self.CELL, "image.txt": digest, "expect.txt": case.expect}
            files.update({"address.txt": address} if case is Case.ACCEPTED else {})
            for file, text in files.items():
                (folder / file).write_text(text, encoding="utf-8")
            (folder / "certificate.der").write_bytes(served)
        return attestation, anchors

    # ── 6. the inference cell ────────────────────────────────────────────────────────────────
    @contextlib.contextmanager
    def inference(self, digest: str, fleet: pathlib.Path) -> Iterator[tuple[str, str]]:
        """The inference cell, running from its built image under the stand-in, as the local
        system runs one: the fleet folder `fleet` (read only, for the vendor's key setup keeps
        there), a read-only file system, the image setting naming the digest. The addresses of its
        TLS door and its health door."""
        doors, health, name = self._free_port(), self._free_port(), f"{self.CONTAINER}-inference-{os.getpid()}"
        self._out(("docker", "run", "-d", "--name", name, "--read-only",
                   "-e", f"{Source.constant(PARTS, 'IMAGE')}={digest}", "-v", f"{fleet}:{self.FLEET}:ro",
                   "-p", f"127.0.0.1:{doors}:{self.INFERENCE_PORT}",
                   "-p", f"127.0.0.1:{health}:{self.INFERENCE_HEALTH_PORT}",
                   self.tag(Target.INFERENCE), "--name", self.INFERENCE_NAME, "--cell", self.CELL, "--host", "0.0.0.0",
                   "--port", str(self.INFERENCE_PORT), "--health-port", str(self.INFERENCE_HEALTH_PORT),
                   "--public-name", self.INFERENCE_NAME), NodeDidNotStart)
        try:
            self._ready(name, doors)
            yield f"127.0.0.1:{doors}", f"127.0.0.1:{health}"
        finally:
            subprocess.run(("docker", "rm", "-f", name), capture_output=True, check=False)

    def cell_cases(self, digest: str, doors: str, health: str,
                   anchors: Mapping[str, object]) -> Mapping[str, object]:
        """Fetch the cell's attestation and the certificate it served, and write each case of
        `CellCase` the reference reads. The anchors are the fleet's, with the cell's image logged as
        an inference cell's; the unlisted case's are the fleet's as they are."""
        attestation, certificate = Mb.module().StorageServer.asked("https://" + doors)
        listed = {**anchors, "images": [*Anchors.images(anchors), {
            "component": INFERENCE_COMPONENT, "image": digest, "source_sha": "0" * 40, "tier": "public",
            "logged_at": datetime.now(UTC).isoformat()}]}
        shutil.rmtree(LIVE_CELL, ignore_errors=True)
        for case in CellCase:
            folder = LIVE_CELL / case.value
            folder.mkdir(parents=True)
            files = {"attestation.json": json.dumps(attestation),
                     "anchors.json": json.dumps(anchors if case is CellCase.UNLISTED else listed),
                     "cell.txt": self.CELL, "image.txt": digest, "component.txt": case.component,
                     "expect.txt": case.expect}
            files.update({"address.txt": doors, "health.txt": health} if case is CellCase.ACCEPTED else {})
            for file, text in files.items():
                (folder / file).write_text(text, encoding="utf-8")
            (folder / "certificate.der").write_bytes(certificate)
        return attestation

    def cell_python(self) -> Mapping[CellCase, str]:
        """The reference's live cell test: it holds each case to its expectation and puts one
        question to the accepted cell through the pin, so a pass is each."""
        self._reference(PYTHON_CELL_TEST)
        return {case: case.expect for case in CellCase}

    # ── 4. check, with each checker ───────────────────────────────────────────────────────────
    def python(self) -> Mapping[Case, str]:
        """The reference's live test: it holds each case to its expectation, so a pass is each."""
        self._reference(PYTHON_LIVE_TEST)
        return {case: case.expect for case in Case}

    def _reference(self, test: str) -> None:
        """Run one of the reference's live tests on what was written for it. Raises
        `CheckerDisagrees` unless it passed and was not skipped."""
        said = self._out((sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test), CheckerDisagrees, cwd=REPO)
        if " passed" not in said or "skipped" in said or "failed" in said:
            raise CheckerDisagrees(f"the reference's live test {test} did not pass on what was written for it:\n"
                                   + said[-2000:])

    def typescript(self) -> Mapping[Case, str]:
        out: dict[Case, str] = {}
        for case in Case:
            done = self._done(("node", "--import", "./scripts/register-ts.mjs", "scripts/attest-check.mjs",
                               str(LIVE / case.value), self.CELL), CheckerDisagrees, cwd=WEB)
            try:
                said = json.loads(done.stdout)
            except ValueError as unread:
                raise CheckerDisagrees("the browser's checker printed no verdict:\n" + done.stdout[-2000:]) from unread
            out[case] = ACCEPT if said["accepted"] and said["image"] == (LIVE / case.value / "image.txt").read_text() \
                else str(said.get("why", "named another image"))
        return out

    def swift(self) -> Mapping[Case, str]:
        """The Vault's live test, run with the package's own tests: a pass is each case's verdict."""
        said = self._out(("swift", "test", "--filter", SWIFT_LIVE_TEST), CheckerDisagrees, cwd=VAULT)
        if "Executed 1 test, with 0 failures" not in said or " skipped" in said:
            raise CheckerDisagrees("the Vault's live test did not pass on the live cases:\n" + said[-2000:])
        return {case: case.expect for case in Case}

    def mb(self) -> Mapping[Case, str]:
        """`mb`'s checks: `accept` when every one holds; otherwise the first that failed, as it
        prints it (its order is the node's, held by tools/tests/test_mb_attest_vectors.py)."""
        server = Mb.module().StorageServer
        out: dict[Case, str] = {}
        for case in Case:
            folder = LIVE / case.value
            results = server.checks(json.loads((folder / "attestation.json").read_text()),
                                    json.loads((folder / "anchors.json").read_text()), self.CELL, time.time(),
                                    (folder / "certificate.der").read_bytes())
            failed = [what for what, ok, _ in results if not ok]
            out[case] = failed[0] if failed else ACCEPT
        return out

    def agree(self, verdicts: Mapping[Checker, Mapping[Case, str]]) -> None:
        """Every checker accepts the node as it is and refuses each negative case. The reference,
        the browser and the Vault name the expected condition; `mb` names it in its own words."""
        wrong = [f"{checker} {case}: said {said}, expected {case.expect}"
                 for checker, said_of in verdicts.items() for case, said in said_of.items()
                 if (said != case.expect if checker is not Checker.MB else (said == ACCEPT) != (case is Case.ACCEPTED))]
        if wrong:
            raise CheckerDisagrees("\n".join(wrong))

    # ── the commands ──────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _done(argv: Sequence[str], failure: type[NodeImageFailed],
              cwd: pathlib.Path | None = None) -> subprocess.CompletedProcess[str]:
        done = subprocess.run(argv, capture_output=True, text=True, cwd=cwd)
        if done.returncode != 0:
            raise failure(f"{' '.join(argv[:4])} … exited {done.returncode}:\n{(done.stdout + done.stderr)[-3000:]}")
        return done

    @classmethod
    def _out(cls, argv: Sequence[str], failure: type[NodeImageFailed], cwd: pathlib.Path | None = None) -> str:
        """What a command said, both streams: a test runner's summary may be on either."""
        done = cls._done(argv, failure, cwd)
        return done.stdout + done.stderr


class Main:
    @staticmethod
    def run(argv: Sequence[str] | None = None) -> int:
        ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
        ap.add_argument("--out", required=True, type=pathlib.Path, help="where the record is written")
        ap.add_argument("--reproducible", action="store_true",
                        help="build the commit twice clean (release/image_build.py), red unless they agree; minutes")
        args = ap.parse_args(argv)
        with tempfile.TemporaryDirectory(prefix="node-image-check-") as work:
            try:
                record = NodeImageCheck(pathlib.Path(work), clean=args.reproducible).run()
            except NodeImageFailed as failed:
                print(f"node image: {type(failed).__name__}: {failed}", file=sys.stderr)
                return 1
        args.out.write_text(record.model_dump_json(indent=1) + "\n", encoding="utf-8")
        built = "two clean builds agree" if record.clean_builds else "cached build, reproducibility not checked"
        print(f"node image {record.digest} ({built}): every checker agrees; the attestation names "
              f"{record.image_named}; inference cell {record.inference.digest}: the reference accepts it as one, "
              f"refuses it as a node and unlisted, and its model answered through the pin; recorded in {args.out}")
        return 0


if __name__ == "__main__":
    sys.exit(Main.run())
