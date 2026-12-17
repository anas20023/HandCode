#!/usr/bin/env bash
# Captures the current diff of the upstream tree as a new patch file.
#
# This is the only supported way to change upstream code: make the edit in the
# upstream tree, then run this script. The edit is recorded as a patch in
# patches/ and the upstream tree is reset, so the upstream checkout always
# matches the pinned tag and `git apply` stays the single source of truth.
#
# Usage:
#   scripts/capture-patch.sh A-00-brand-identity   # captures src/ changes
#   scripts/capture-patch.sh A-00-brand-identity --include-overlay
#   scripts/capture-patch.sh A-00-brand-identity --force
#
# --force updates an existing patch in place. Use it when the upstream tree
# gained new edits that belong in the series; the captured patch must still
# apply cleanly to a pristine tree, which the script verifies before it
# replaces the old file.
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

VSCODE_SRC="${VSCODE_SRC:-${REPO_ROOT}/../vscode}"
PATCH_NAME=""
INCLUDE_OVERLAY=""
FORCE=""

# Flags may appear in any order; the patch name is the first non-flag argument.
for arg in "$@"; do
  case "${arg}" in
    --include-overlay) INCLUDE_OVERLAY="1" ;;
    --force)           FORCE="1" ;;
    -*)
      echo "error: unknown option ${arg}" >&2
      exit 1
      ;;
    *)                 PATCH_NAME="${arg}" ;;
  esac
done

if [[ -z "${PATCH_NAME}" ]]; then
  echo "usage: capture-patch.sh <patch-name> [--include-overlay] [--force]" >&2
  exit 1
fi

if [[ ! -d "${VSCODE_SRC}" ]]; then
  echo "error: upstream source tree not found at ${VSCODE_SRC}" >&2
  exit 1
fi

PATCH_FILE="${REPO_ROOT}/patches/${PATCH_NAME}.patch"

if [[ -e "${PATCH_FILE}" && -z "${FORCE}" ]]; then
  echo "error: patch already exists: ${PATCH_FILE}" >&2
  echo "       re-run with --force to update it in place" >&2
  exit 1
fi

cd "${VSCODE_SRC}"

# --- collect the upstream diff ----------------------------------------------
# A plain forward diff: the working tree holds the *new* content, so the patch
# turns a pristine upstream tree into the patched one. Do not reverse it.
#
# The upstream checkout must be LF-normalised (`git ls-files --eol` should show
# "w/lf"). With CRLF working files the diff context would not match the stored
# blob and `git apply` would fail.
git diff --no-color --src-prefix=a/ --dst-prefix=b/ \
	-- . ':(exclude)resources/win32/code.ico' \
	      ':(exclude)resources/win32/code_150x150.png' \
	      ':(exclude)resources/win32/code_70x70.png' \
	      ':(exclude)resources/linux/code.png' \
	      ':(exclude)resources/darwin/code.icns' > "${PATCH_FILE}.tmp"

if [[ ! -s "${PATCH_FILE}.tmp" ]]; then
  rm -f "${PATCH_FILE}.tmp"
  echo "error: no changes in the upstream tree; nothing captured" >&2
  exit 1
fi

# Sanity check: the patch must apply cleanly to a pristine tree. Reset first so
# the working tree matches HEAD again, then check the patch against it.
git checkout -- .

if ! git apply --check "${PATCH_FILE}.tmp" 2>/dev/null; then
  echo "error: captured patch does not apply cleanly" >&2
  git apply --check "${PATCH_FILE}.tmp" 2>&1 | sed 's/^/       /' >&2
  rm -f "${PATCH_FILE}.tmp"
  exit 1
fi

mv "${PATCH_FILE}.tmp" "${PATCH_FILE}"

echo "Captured ${PATCH_FILE}"
echo "  $(grep -c '^diff --git' "${PATCH_FILE}") file(s) changed"
