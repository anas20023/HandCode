#!/usr/bin/env bash
# Runs the pinned pnpm (12.16.0) with the pinned Node (24.22.3).
#
# The upstream tag pins both versions:
#   - .nvmrc        -> Node 24.22.3  (build/npm/preinstall.ts hard-fails on mismatch)
#   - packageManager -> pnpm@12.16.0
#
# Corepack would download these on demand but is slow and may resolve a newer
# pnpm, so the exact tarball is vendored into the tools directory instead.
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

HANDCODE_TOOLS_DIR="${HANDCODE_TOOLS_DIR:-${REPO_ROOT}/../tools}"

NODE_BIN="${HANDCODE_TOOLS_DIR}/node-v${NODE_VERSION}-win-x64/node.exe"
PNPM_JS="${HANDCODE_TOOLS_DIR}/node-v${NODE_VERSION}-win-x64/node_modules/pnpm/bin/pnpm.mjs"

if [[ ! -f "${NODE_BIN}" ]]; then
  echo "error: pinned Node not found at ${NODE_BIN}" >&2
  echo "       run scripts/setup-node.sh" >&2
  exit 1
fi

if [[ ! -f "${PNPM_JS}" ]]; then
  echo "error: pinned pnpm not found at ${PNPM_JS}" >&2
  echo "       run scripts/setup-node.sh" >&2
  exit 1
fi

exec "${NODE_BIN}" "${PNPM_JS}" "$@"
