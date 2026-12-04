"""Turn one component's `pip-audit --format json` report into a ci-local verdict.

WHY THIS IS NOT JUST `pip-audit`'s EXIT CODE. pip-audit exits 1 whenever it finds
anything, at any severity, and it reports NO severity at all — the JSON carries
`id`, `aliases`, `description`, `fix_versions` and nothing else, on either the PyPI
or the OSV service. So the threshold ci-local applies to `npm audit`
(`AUDIT_FAIL_LEVEL=high`) has nothing to bite on here. Two honest options remain:
warn on everything, which is a gate that cannot fail and therefore decoration; or
ratchet — accept a dated, reviewed baseline and FAIL on anything new.

This is the ratchet. The accepted set lives in `tools/ci/quality/dependency_audit_accepted.txt`
with the advisory, the package, the fixed version and a reason; every entry is
mirrored by a row in `integrations/google/casa/dependency-audit-*.md`, which is the
CASA 6.1.1 evidence. The set of known-vulnerable components can shrink without
anyone editing anything, and cannot grow without the run going red.

THE EXEMPTION IS PER COMPONENT, on purpose. `starlette` is accepted for the
homeserver, whose lock file pins it; the bot resolves a fixed version and must not
inherit the homeserver's exemption for free. An accepted id therefore names the
component it applies to, and an id that fires somewhere it was never accepted is a
NEW finding.

FAILS CLOSED. Empty or unparseable input is a failure, not "no vulnerabilities" —
pip-audit dying on a network error must not read as a clean scan.

  pip-audit --format json | python3 -m tools.ci.quality.audit_verdict \
      --component homeserver --accepted tools/ci/quality/dependency_audit_accepted.txt

Exit 0 = nothing new (accepted findings are printed as warnings). Exit 1 = new
findings, or an unusable report.
"""

import argparse
import json
import sys


def parse_accepted(path):
    """Read the accepted file into {(component, advisory-id): (package, fix, note)}.

    Format, whitespace-separated, `#` starts a comment:

        <component> <advisory-id> <package> <fixed-version>   # why

    A malformed line raises rather than being skipped: a typo that silently drops
    an exemption turns a green run red for a reason nobody can find, and a typo
    that silently ADDS one is worse.
    """
    accepted = {}
    with open(path, encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 4:
                raise ValueError(
                    f"{path}:{lineno}: expected "
                    f"'<component> <advisory-id> <package> <fixed-version>', got: {line!r}"
                )
            component, advisory, package, fix = parts
            accepted[(component, advisory)] = (package, fix, raw.strip())
    return accepted


def findings(report):
    """Every (package, version, advisory-id, aliases, fix_versions), deduplicated.

    pip-audit emits the same advisory more than once when a package matches it
    through several affected ranges — the 2026-09-08 baseline shows PYSEC-2026-161
    twice for starlette. Counting those as two findings would make the printed
    total disagree with the accepted file for no reason.
    """
    seen, out = set(), []
    for dep in report.get("dependencies", []):
        name, version = dep.get("name", "?"), dep.get("version", "?")
        for vuln in dep.get("vulns", []) or []:
            advisory = vuln.get("id", "?")
            key = (name, version, advisory)
            if key in seen:
                continue
            seen.add(key)
            out.append(key + (vuln.get("aliases") or [], vuln.get("fix_versions") or []))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--component", required=True, help="which ci-local component this report is for")
    ap.add_argument("--accepted", required=True, help="path to dependency_audit_accepted.txt")
    args = ap.parse_args(argv)

    raw = sys.stdin.read().strip()
    if not raw:
        print(f"  ✗ {args.component}: pip-audit produced NO report "
              f"(it crashed, or could not reach the advisory service)")
        return 1
    try:
        report = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"  ✗ {args.component}: pip-audit output is not JSON ({exc})")
        return 1

    try:
        accepted = parse_accepted(args.accepted)
    except (OSError, ValueError) as exc:
        # A traceback here reads as "the tool is broken"; it is the accepted file
        # that is, and the operator needs the line number, not a stack.
        print(f"  ✗ {args.component}: accepted file unusable — {exc}")
        return 1
    found = findings(report)

    new, ok = [], []
    for name, version, advisory, aliases, fixes in found:
        entry = accepted.get((args.component, advisory))
        (ok if entry else new).append((name, version, advisory, aliases, fixes))

    # Locally-installed packages (`pip install -e .`) are not on PyPI, so pip-audit
    # cannot look them up. Say so rather than letting them pass for "clean": these
    # are OUR packages, and their third-party deps are audited on their own rows.
    for dep in report.get("dependencies", []):
        if dep.get("skip_reason"):
            print(f"  · {args.component}: not audited — {dep.get('name')} "
                  f"({dep.get('skip_reason')})")

    for name, version, advisory, aliases, fixes in ok:
        print(f"  ⚠ {args.component}: accepted — {name} {version} {advisory} "
              f"(fixed in {', '.join(fixes) or '—'})")

    # An exemption whose advisory no longer fires is stale. It is reported, not
    # failed: pip-audit talks to a network service, and a degraded one would make
    # every entry look stale at once — turning a prod deploy gate red for an
    # outage somewhere else. Deleting the line is housekeeping; blocking a deploy
    # on housekeeping is how a gate earns a reflexive override.
    fired = {advisory for _, _, advisory, _, _ in found}
    for (component, advisory), (package, fix, _) in sorted(accepted.items()):
        if component == args.component and advisory not in fired:
            print(f"  ⚠ {args.component}: STALE exemption — {advisory} ({package}) no longer "
                  f"fires; delete its line from the accepted file")

    for name, version, advisory, aliases, fixes in new:
        alias = f" [{', '.join(aliases)}]" if aliases else ""
        print(f"  ✗ {args.component}: NEW — {name} {version} {advisory}{alias} "
              f"→ fixed in {', '.join(fixes) or 'no fix published'}")

    def plural(n):
        return "advisory" if n == 1 else "advisories"

    if new:
        print(f"  ✗ {args.component}: {len(new)} new {plural(len(new))} since the recorded baseline.")
        print("    Upgrade the package, or — if it cannot be upgraded now — add a line to")
        print("    the accepted file AND a row to integrations/google/casa/dependency-audit-*.md")
        print("    saying why. An undocumented exemption is not an exemption.")
        return 1

    if found:
        print(f"  ✓ {args.component}: {len(found)} known {plural(len(found))}, all accepted")
    else:
        print(f"  ✓ {args.component}: no known vulnerabilities")
    return 0


if __name__ == "__main__":
    sys.exit(main())
