"""The release workflow, and what PyPI is told of the project: both read from their text.

The workflow publishes to PyPI from `main`. What keeps that safe is in its text and is held here: each action it
runs is one fixed commit, only the job that publishes may ask for an identity token, that job never runs for a
pull request, and no token or password is named anywhere in it.
"""
from __future__ import annotations

import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "publish.yml"
#: A step that runs an action: the action, what it is pinned to, and what follows on the line.
USES = re.compile(r"^\s*- uses: (?P<action>[\w./-]+)@(?P<pin>\S+)(?P<after>.*)$", re.MULTILINE)
COMMIT = re.compile(r"[0-9a-f]{40}")
#: The version the commit is, said beside it for a reader.
VERSION = re.compile(r" # v\d+\.\d+\.\d+")
TOKEN = "id-token: write"


def workflow() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def job(name: str) -> str:
    """One job's text: what follows its name, up to the next job's."""
    jobs = workflow().split("\njobs:\n", 1)[1]
    parts = re.split(r"^  (\w[\w-]*):\n", jobs, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))[name]


def test_each_action_is_one_fixed_commit_with_its_version_said_beside_it() -> None:
    found = list(USES.finditer(workflow()))
    assert sorted(each["action"] for each in found) == [
        "actions/checkout", "actions/download-artifact", "actions/setup-python", "actions/upload-artifact",
        "pypa/gh-action-pypi-publish"]
    assert workflow().count("uses:") == len(found)
    for each in found:
        assert COMMIT.fullmatch(each["pin"]), each["action"]
        assert VERSION.fullmatch(each["after"]), each["action"]


def test_only_the_job_that_publishes_may_ask_for_an_identity_token() -> None:
    assert "\npermissions:\n  contents: read\n" in workflow()
    assert workflow().count(TOKEN) == 1
    assert TOKEN in job("publish") and TOKEN not in job("build")


def test_the_job_that_publishes_runs_for_main_alone_and_in_the_environment_pypi_is_told_of() -> None:
    publish = job("publish")
    assert "github.event_name != 'pull_request'" in publish
    assert "github.ref == 'refs/heads/main'" in publish
    assert "needs.build.outputs.answer == '404'" in publish
    assert "    environment:\n      name: pypi\n" in publish
    # It builds nothing and checks nothing out: what it publishes is what the build job tried.
    assert "actions/checkout" not in publish and "run:" not in publish


def test_no_token_and_no_password_is_named() -> None:
    assert "secrets." not in workflow()
    assert "password" not in workflow()


def test_the_build_runs_the_customer_tests_against_the_wheel_from_outside_the_checkout() -> None:
    build = job("build")
    assert 'cp tests/test_customer.py "$RUNNER_TEMP/customer/"' in build
    # The file reads nothing of this repository, so it runs beside a wheel as it runs here.
    customer = (ROOT / "tests" / "test_customer.py").read_text(encoding="utf-8")
    assert "parents[" not in customer


def test_the_project_says_what_pypi_shows() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["name"] == "regression_linter"
    assert project["readme"] == "README.md" and (ROOT / project["readme"]).is_file()
    assert project["license"] == "MIT" and (ROOT / "LICENSE").is_file()
    assert project["scripts"] == {"rlint": "regression_linter.__main__:run"}
    assert set(project["urls"]) == {"Repository"}
