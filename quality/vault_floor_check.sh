#!/usr/bin/env bash
# THE OLDEST VAULT THE SERVER SERVES READS THE SERVER'S ANSWERS TODAY
# (docs/plans/cloud-device-trust.md, rule R1, CT3).
#
# The minimum server answers no Vault below its floor (`server.domains.DEVICE_FLOOR`),
# so every Vault at or above it must read every answer the server gives now. This takes the floor's
# Vault release (its tag, `v<version>`) into a temporary worktree, lays today's answers over it
# (`prototypes/server/server/tests/golden/device_answers.json`), and runs that
# release's own `DeviceAnswerTests`: a server change the floor Vault cannot read is red here, before
# it ships. With no floor (DEVICE_FLOOR is None, as before the first cloud release) there is no older
# Vault to hold to: it says so and runs the Vault at HEAD. With a floor, a missing tag is a failure.
#
#     bash tools/ci/quality/vault_floor_check.sh        # from the repository root; ci-local.sh's Swift step runs it
set -euo pipefail

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
GOLDEN="prototypes/server/server/tests/golden/device_answers.json"
SERVER_PY="prototypes/server/.venv/bin/python"
[ -x "$SERVER_PY" ] || { echo "vault floor check: no minimum server venv at $SERVER_PY (ci-local.sh builds it)" >&2; exit 1; }

# The server's package beside the node's, as its pytest.ini puts them on the path.
floor="$(cd prototypes/server && PYTHONPATH=.:../node ./.venv/bin/python -c '
from server.domains import DEVICE_FLOOR
print("" if DEVICE_FLOOR is None else DEVICE_FLOOR.vault)')"

if [ -z "$floor" ]; then
  echo "vault floor check: no floor (DEVICE_FLOOR is None): the Vault at HEAD reads today's answers"
  ( cd prototypes/app && swift test --filter DeviceAnswerTests )
  exit 0
fi

tag="v$floor"
git rev-parse -q --verify "refs/tags/$tag" >/dev/null \
  || { echo "vault floor check: the floor is MatterBoard Vault $floor and there is no tag $tag" >&2; exit 1; }
work="$(mktemp -d)"
cleanup() { git worktree remove --force "$work/vault" >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT
git worktree add --detach "$work/vault" "$tag" >/dev/null
[ -f "$work/vault/prototypes/app/tests/MatterBoardTests/DeviceAnswerTests.swift" ] \
  || { echo "vault floor check: $tag has no DeviceAnswerTests: a floor below CT3 holds nothing" >&2; exit 1; }
cp "$GOLDEN" "$work/vault/$GOLDEN"
echo "vault floor check: MatterBoard Vault $floor ($tag) reads today's answers"
( cd "$work/vault/prototypes/app" && swift test --filter DeviceAnswerTests )
