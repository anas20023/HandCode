#!/usr/bin/env bash
# Builds HandCode from the pinned upstream Code - OSS tag.
#
# Steps:
#   1. clone upstream (if missing)
#   2. apply the patch series + overlay
#   3. install product.json
#   4. compile and package with the upstream gulp tasks
#
# Usage:
#   scripts/build.sh                 # full build for the host platform
#   scripts/build.sh --compile-only  # compile only (no Electron packaging)
#   scripts/build.sh --arch x64      # target a specific architecture
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"
# shellcheck source=../env.sh
source "${SCRIPT_DIR}/env.sh"

COMPILE_ONLY="no"
TARGET_ARCH=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --compile-only) COMPILE_ONLY="yes"; shift ;;
    --arch) TARGET_ARCH="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 1 ;;
  esac
done

VSCODE_SRC="${VSCODE_SRC:-${REPO_ROOT}/../vscode}"
HANDCODE_TOOLS_DIR="${HANDCODE_TOOLS_DIR:-${REPO_ROOT}/../tools}"

# --- platform detection -----------------------------------------------------
case "$(uname -s)" in
  Darwin*) PLATFORM="darwin" ;;
  Linux*)  PLATFORM="linux" ;;
  MINGW*|MSYS*|CYGWIN*) PLATFORM="win32" ;;
  *) echo "unsupported platform: $(uname -s)" >&2; exit 1 ;;
esac

if [[ -z "${TARGET_ARCH}" ]]; then
  case "$(uname -m)" in
    x86_64|amd64) TARGET_ARCH="x64" ;;
    arm64|aarch64) TARGET_ARCH="arm64" ;;
    *) TARGET_ARCH="x64" ;;
  esac
fi

echo "=== HandCode build ==="
echo "  platform : ${PLATFORM}-${TARGET_ARCH}"
echo "  upstream : ${VSCODE_TAG} (${VSCODE_SRC})"
echo "  app name : ${APP_NAME}"

# --- 1. upstream ------------------------------------------------------------
if [[ ! -d "${VSCODE_SRC}/.git" ]]; then
  bash "${REPO_ROOT}/scripts/clone-upstream.sh" "${VSCODE_SRC}"
fi

# The upstream checkout must be LF-normalised or the captured patches will not
# apply (git stores LF blobs; a CRLF working tree changes the diff context).
if [[ "$(git -C "${VSCODE_SRC}" ls-files --eol src/vs/editor/editor.main.ts | awk '{print $2}')" != "w/lf" ]]; then
  echo "Normalising upstream line endings to LF..."
  git -C "${VSCODE_SRC}" config core.autocrlf false
  git -C "${VSCODE_SRC}" config core.eol lf
  git -C "${VSCODE_SRC}" rm --cached -r . -q
  git -C "${VSCODE_SRC}" reset --hard HEAD -q
fi

# --- 2. patches + overlay ---------------------------------------------------
echo
echo "=== Applying patch series ==="
bash "${REPO_ROOT}/scripts/apply-patches.sh"

# --- 3. dependencies --------------------------------------------------------
echo
echo "=== Installing build dependencies ==="
cd "${VSCODE_SRC}"
# The runner extension is a workspace member with its own dependencies, so the
# lockfile has to know about it. The lockfile is regenerated when the frozen
# install fails for that reason, and the result is committed to the patch
# series so a normal build stays on the frozen path.
if ! "${REPO_ROOT}/scripts/pnpm.sh" install --frozen-lockfile; then
  echo "Updating the lockfile for the workspace members added by HandCode"
  "${REPO_ROOT}/scripts/pnpm.sh" install --lockfile-only
  "${REPO_ROOT}/scripts/pnpm.sh" install --frozen-lockfile
fi

# --- 4. compile -------------------------------------------------------------
echo
echo "=== Compiling (${PLATFORM}-${TARGET_ARCH}) ==="
export NODE_OPTIONS="--max-old-space-size=${MAX_OLD_SPACE_SIZE}"
export VSCODE_SKIP_PRELAUNCHER=1

if [[ "${COMPILE_ONLY}" == "yes" ]]; then
  "${REPO_ROOT}/scripts/pnpm.sh" run gulp compile
  echo "Compile-only build finished."
  exit 0
fi

"${REPO_ROOT}/scripts/pnpm.sh" run gulp "vscode-${PLATFORM}-${TARGET_ARCH}-min"

echo
echo "=== Build finished ==="
echo "Output: ${VSCODE_SRC}/../${BINARY_NAME}-${PLATFORM}-${TARGET_ARCH}"
