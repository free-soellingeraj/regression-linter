"""The interpreter pin, enforced at pytest collection.

ONE COPY. Three components run pytest against their own venv, and three copies
of this logic would be three things kept in step by someone remembering —
CLAUDE.md's subject. Each `tests/conftest.py` carries only a ~12-line bootstrap
that FINDS this file and calls `enforce()`; the rule itself lives here.

WHY COLLECTION AND NOT `ci-local.sh`. ci-local already gets the pin right: it
reads `.python-version`, derives the minor, and `ensure_venv` rebuilds anything
absent or mismatched. But `AGENTS.md` §3 tells every session to run
`.venv/bin/python -m pytest -q` DIRECTLY, and that path never reaches
`ensure_venv`. A venv built on the wrong interpreter is then never corrected and
never complains — it just runs green. Two such venvs were found on one machine,
on 3.13 against a 3.11 pin, three weeks old, passing the whole time.

That is worse than a crash, in CLAUDE.md's own words: "a pass on 3.12/3.13 says
nothing about prod." A green suite on the wrong interpreter is a lie told
confidently, and nothing downstream can tell it from the truth.
"""
import os
import re
import sys

OVERRIDE = "INGESTSCALE_ALLOW_UNPINNED_PYTHON"

# ── the SECOND pin, and why it is a second one ───────────────────────────────────────
#
# The interpreter check above closed one door and left its twin open. A venv can be built
# on the right Python from the right lock and still be wrong a week later, because
# `requirements.lock.txt` MOVES: on 2026-09-08 `e5b110b8` re-resolved it past nine
# advisories, and every session that rebased across that commit kept running pytest
# against the versions it installed hours earlier. Rebasing updates the file; it does not
# touch the venv, and nothing said so.
#
# WHAT THAT COST, on the night it was written. `fastapi` sat at 0.128.8 against a 0.141.1
# pin, and the older version PARSES an untyped JSON body where the newer one refuses it —
# so `test_json_body_needs_a_content_type` failed, and it failed like a code defect rather
# than an environment one. Four sessions lost time; two of us reported it as a pre-existing
# red on clean `main`; one of us "independently confirmed" it by re-running on the same
# stale venv, which is one confirmation wearing a disguise.
#
# That is the same failure as the interpreter pin and worse in one respect: a wrong
# interpreter usually breaks loudly and early, while a wrong dependency version produces a
# PLAUSIBLE test failure that people then go and debug in the wrong file.
#
# A SEPARATE OVERRIDE, deliberately. Someone bisecting a dependency upgrade needs to run
# against unpinned versions on purpose; that is a different act from running on a different
# interpreter, and folding them into one switch would mean disabling a guard you were not
# thinking about in order to disable the one you were.
DEPS_OVERRIDE = "INGESTSCALE_ALLOW_UNPINNED_DEPS"


def find_upward(start, *relative):
    """Walk UP from `start` looking for `relative`, or None.

    Searching rather than counting directories, because the first version of
    this counted three dirnames, landed one level short, found nothing, returned
    None and disabled the guard in silence. It passed its own smoke test, since
    a check that never fires never fails."""
    d = os.path.dirname(os.path.abspath(start))
    while True:
        candidate = os.path.join(d, *relative)
        if os.path.exists(candidate):
            return candidate
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def pinned_minor(start):
    """The (major, minor) `.python-version` asks for.

    Mirrors `ci-local.sh`'s derivation deliberately — first line, stripped,
    truncated to major.minor — so a pyenv-style `3.11.9` means the same thing to
    both, and the pin cannot mean two things depending on how you start."""
    path = find_upward(start, ".python-version")
    if path is None:
        # NOT a silent pass. The file is committed at the repo root, so its
        # absence means this check can no longer fire — the exact failure it
        # exists to prevent.
        raise RuntimeError(
            "cannot find .python-version above %s — the interpreter guard cannot "
            "run, and a suite that cannot check its interpreter must not quietly "
            "claim to have checked it" % start)
    with open(path) as fh:
        parts = fh.readline().strip().split(".")
    return (int(parts[0]), int(parts[1]))


def _normalize(name):
    """PEP 503 name normalisation, so `google-auth`, `google_auth` and `Google.Auth`
    are one package rather than three."""
    return re.sub(r"[-_.]+", "-", name).strip().lower()


def _requirement_names(path):
    """The DIRECT requirements a component declares, normalised.

    Extras and specifiers are stripped — `uvicorn[standard]` and `sqlalchemy>=2` name
    `uvicorn` and `sqlalchemy`. A `-r`/`-e`/option line is not a package."""
    names = []
    with open(path) as fh:
        for line in fh:
            line = line.split("#")[0].strip()
            if not line or line.startswith("-"):
                continue
            names.append(_normalize(re.split(r"[<>=!\[;~]", line)[0]))
    return names


def _lock_pins(path):
    """`{name: version}` for every `name==version` the lock states.

    Only `==` lines. A lock is a statement of exact versions; anything looser in there is
    not a pin and this must not pretend it is one."""
    pins = {}
    with open(path) as fh:
        for line in fh:
            line = line.split("#")[0].strip()
            if not line or line.startswith("-") or "==" not in line:
                continue
            name, version = line.split("==", 1)
            pins[_normalize(re.split(r"\[", name)[0])] = version.strip()
    return pins


def _installed(name):
    """The installed version of one distribution, or None when it is absent."""
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def enforce_deps(caller_file, *, component=None):
    """Refuse to run against dependency versions the component's lock does not state.

    THE POPULATION IS THE DIRECT REQUIREMENTS THAT THE LOCK ACTUALLY PINS — the
    intersection of `requirements.txt` and `requirements.lock.txt`, which is 13 packages
    for the homeserver against 50 lines of lock. Both halves of that line are deliberate,
    and the second one is the half that would otherwise be got wrong:

      * NOT the whole lock. Transitive pins drift for reasons nobody reading a test
        failure can act on — a sub-dependency of `reportlab` moving is not a fact about
        this suite, and a guard that fires on it teaches people to set the override, at
        which point it protects nothing. What a lock bump is ABOUT is the direct set.

      * NOT every direct requirement either. A requirement declared in `requirements.txt`
        and absent from the lock is the lock saying it has no opinion, which is a thing a
        lock is allowed to say, so it is not an error here. `structlog` was that case
        until 2026-10-16, an optional import with a stdlib fallback; it is pinned now
        because it is the logging pipeline (`logsetup.py`), and the homeserver has no
        unpinned direct requirement left.

    A component with no `requirements.lock.txt` pins nothing, so there is nothing to
    enforce and this returns (`nemohermes-onboard` and `capability-migration-engine` were
    that case until Hermes was retired on 2026-09-25). That is not silence — it is the honest answer, and it self-extends: the day
    one of them grows a lock, its existing `enforce()` call starts checking it with nobody
    having to remember. Same reason the population is derived rather than listed.
    """
    lock = find_upward(caller_file, "requirements.lock.txt")
    if lock is None:
        return
    direct = os.path.join(os.path.dirname(lock), "requirements.txt")
    if not os.path.exists(direct):
        return
    pins = _lock_pins(lock)
    where = component or os.path.basename(os.path.dirname(lock))

    stale, missing = [], []
    for name in _requirement_names(direct):
        pinned = pins.get(name)
        if pinned is None:
            continue                      # the lock has no opinion — see the docstring
        have = _installed(name)
        if have is None:
            missing.append((name, pinned))
        elif have != pinned:
            stale.append((name, have, pinned))

    if not stale and not missing:
        return

    lines = [f"    {n}: installed {h}, lock pins {p}" for n, h, p in stale]
    lines += [f"    {n}: NOT INSTALLED, lock pins {p}" for n, p in missing]
    body = "\n".join(lines)

    if os.environ.get(DEPS_OVERRIDE):
        # Said on EVERY run, for the reason the interpreter override is: exported once in
        # a shell profile, this would disable the guard permanently and invisibly.
        print(f"\n  ⚠ {DEPS_OVERRIDE} is set: {where} is running against versions its "
              f"lock does not state.\n{body}\n    Unset it to restore the guard.\n",
              file=sys.stderr, flush=True)
        return

    raise RuntimeError(
        f"\n\n  {where}'s venv does not match requirements.lock.txt:\n\n{body}\n\n"
        f"  This is an ENVIRONMENT failure, not a code failure. A venv built correctly\n"
        f"  goes stale the moment the lock moves on main, and rebasing does not rebuild\n"
        f"  it — on 2026-09-08 a stale fastapi turned one such gap into a test failure\n"
        f"  four sessions debugged as a code defect.\n\n"
        f"  Rebuild from the lock:\n"
        f"    ./.venv/bin/pip install -q -r requirements.lock.txt pytest httpx\n\n"
        f"  Or run ./ci-local.sh, which rebuilds every venv from its lock.\n"
        f"  To override deliberately (a dependency upgrade): {DEPS_OVERRIDE}=1\n")


def enforce(caller_file, *, component=None):
    """Refuse to run on an interpreter, or against dependencies, the repo does not pin.

    `caller_file` is the conftest's `__file__`; both pins are located relative to it, so
    this works from any component and any working directory.

    TWO CHECKS BEHIND ONE CALL, so every component gets the second without editing three
    conftests — and so a component added tomorrow cannot get one and miss the other. The
    interpreter check runs first because a wrong interpreter makes the dependency question
    meaningless: `importlib.metadata` would be reading a different site-packages than the
    one the suite is about to import from."""
    _enforce_interpreter(caller_file, component=component)
    enforce_deps(caller_file, component=component)


def _enforce_interpreter(caller_file, *, component=None):
    pin = pinned_minor(caller_file)
    running = sys.version_info[:2]
    where = component or os.path.basename(
        os.path.dirname(os.path.dirname(os.path.abspath(caller_file))))

    if os.environ.get(OVERRIDE):
        if running != pin:
            # Say it on EVERY run. Exported once in a shell profile, this
            # override would otherwise disable the guard permanently and
            # invisibly — an override nobody is reminded of stops being a
            # decision and becomes the ambient state.
            print(
                f"\n  ⚠ {OVERRIDE} is set: running {where} on Python "
                f"{running[0]}.{running[1]} against a {pin[0]}.{pin[1]} pin.\n"
                f"    Results say nothing about prod. Unset it to restore the guard.\n",
                file=sys.stderr, flush=True)
        return

    if running != pin:
        raise RuntimeError(
            f"\n\n  {where} is running on Python {running[0]}.{running[1]}, but "
            f".python-version pins {pin[0]}.{pin[1]}.\n"
            f"  A pass on the wrong interpreter says nothing about prod (CLAUDE.md).\n\n"
            f"  Rebuild the venv:\n"
            f"    rm -rf .venv && python{pin[0]}.{pin[1]} -m venv .venv\n"
            f"    ./.venv/bin/pip install -q --upgrade pip\n"
            f"    ./.venv/bin/pip install -q -r requirements.lock.txt pytest httpx\n\n"
            f"  Or run ./ci-local.sh, which does it for you.\n"
            f"  To override deliberately: {OVERRIDE}=1\n")
