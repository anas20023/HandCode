#!/usr/bin/env bash
# Installs the pinned build toolchain (Node + pnpm) into ../tools.
#
# Upstream pins both versions and hard-fails on a mismatch:
#   .nvmrc          -> Node 24.22.3
#   packageManager  -> pnpm 12.16.0
#
# Corepack would download these on demand but resolves to whatever is newest, so
# the exact pnpm tarball is vendored instead.
#
# Usage: scripts/setup-node.sh
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

HANDCODE_TOOLS_DIR="${HANDCODE_TOOLS_DIR:-${REPO_ROOT}/../tools}"
NODE_DIR="${HANDCODE_TOOLS_DIR}/node-v${NODE_VERSION}-win-x64"

mkdir -p "${HANDCODE_TOOLS_DIR}"

# --- Node -------------------------------------------------------------------
if [[ ! -x "${NODE_DIR}/node.exe" && ! -x "${NODE_DIR}/bin/node" ]]; then
  echo "Downloading Node ${NODE_VERSION}..."
  case "$(uname -s)" in
    Darwin*) node_archive="node-v${NODE_VERSION}-darwin-x64.tar.gz" ;;
    Linux*)  node_archive="node-v${NODE_VERSION}-linux-x64.tar.gz" ;;
    *)       node_archive="node-v${NODE_VERSION}-win-x64.zip" ;;
  esac
  curl -fsSL -o "${HANDCODE_TOOLS_DIR}/node.archive" "https://nodejs.org/dist/v${NODE_VERSION}/${node_archive}"
  case "${node_archive}" in
    *.zip) unzip -q -o "${HANDCODE_TOOLS_DIR}/node.archive" -d "${HANDCODE_TOOLS_DIR}" ;;
    *.tar.gz) tar xzf "${HANDCODE_TOOLS_DIR}/node.archive" -C "${HANDCODE_TOOLS_DIR}" ;;
  esac
  rm -f "${HANDCODE_TOOLS_DIR}/node.archive"
  echo "Node installed at ${NODE_DIR}"
else
  echo "Node ${NODE_VERSION} already present at ${NODE_DIR}"
fi

# --- pnpm -------------------------------------------------------------------
PNPM_DIR="${NODE_DIR}/node_modules/pnpm"
if [[ ! -f "${PNPM_DIR}/bin/pnpm.mjs" ]]; then
  echo "Downloading pnpm ${PNPM_VERSION}..."
  curl -fsSL -o "${HANDCODE_TOOLS_DIR}/pnpm.tgz" "https://registry.npmjs.org/pnpm/-/pnpm-${PNPM_VERSION}.tgz"
  rm -rf "${HANDCODE_TOOLS_DIR}/pnpm-pkg"
  mkdir -p "${HANDCODE_TOOLS_DIR}/pnpm-pkg"
  tar xzf "${HANDCODE_TOOLS_DIR}/pnpm.tgz" -C "${HANDCODE_TOOLS_DIR}/pnpm-pkg"
  rm -rf "${PNPM_DIR}"
  mkdir -p "$(dirname "${PNPM_DIR}")"
  mv "${HANDCODE_TOOLS_DIR}/pnpm-pkg/package" "${PNPM_DIR}"
  rm -rf "${HANDCODE_TOOLS_DIR}/pnpm-pkg" "${HANDCODE_TOOLS_DIR}/pnpm.tgz"
  echo "pnpm installed at ${PNPM_DIR}"
else
  echo "pnpm ${PNPM_VERSION} already present at ${PNPM_DIR}"
fi

echo
echo "Toolchain ready. Source scripts/env.sh before building."
