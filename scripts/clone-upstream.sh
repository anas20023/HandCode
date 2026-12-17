#!/usr/bin/env bash
# Clones the pinned upstream Code - OSS tree that HandCode patches.
#
# The clone is shallow and pinned to the tag from version.sh so that a build
# is reproducible. Use --full for a tag-to-tag diff during an upstream bump.
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

DEST="${1:-${REPO_ROOT}/../vscode}"
FULL="${2:-}"

if [[ -d "${DEST}/.git" ]]; then
  echo "Upstream already present at ${DEST}"
  echo "  current tag: $(git -C "${DEST}" describe --tags 2>/dev/null || echo unknown)"
  echo "  expected   : ${VSCODE_TAG}"
  exit 0
fi

echo "Cloning microsoft/vscode at ${VSCODE_TAG} -> ${DEST}"

if [[ "${FULL}" == "--full" ]]; then
  git clone --filter=blob:none https://github.com/microsoft/vscode.git "${DEST}"
  git -C "${DEST}" checkout "${VSCODE_TAG}"
else
  git clone --depth 1 --branch "${VSCODE_TAG}" https://github.com/microsoft/vscode.git "${DEST}"
fi

echo "Pinned upstream commit: $(git -C "${DEST}" rev-parse HEAD)"
echo "Upstream .nvmrc expects Node: $(cat "${DEST}/.nvmrc" 2>/dev/null || echo unknown)"
echo "Our pinned Node version:  ${NODE_VERSION}"
