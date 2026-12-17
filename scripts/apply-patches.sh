#!/usr/bin/env bash
# Applies the HandCode patch series to a checked-out Code - OSS tree.
#
# The upstream tree is expected at $VSCODE_SRC (default: ../vscode relative to
# this script's repo root). Patches are applied in lexical order from
# patches/*.patch, then the overlay/ directory is copied over the tree.
#
# Token substitution mirrors the approach used by VSCodium so that branding
# changes live in one place (version.sh) instead of being duplicated across
# patches.
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

VSCODE_SRC="${VSCODE_SRC:-${REPO_ROOT}/../vscode}"

if [[ ! -d "${VSCODE_SRC}" ]]; then
  echo "error: upstream source tree not found at ${VSCODE_SRC}" >&2
  echo "       run scripts/clone-upstream.sh first" >&2
  exit 1
fi

cd "${VSCODE_SRC}"

# --- helpers ----------------------------------------------------------------
is_gnu_sed() { sed --version &> /dev/null; }

replace() {
  if is_gnu_sed; then
    sed -i -E "${1}" "${2}"
  else
    sed -i '' -E "${1}" "${2}"
  fi
}

# Substitutes HandCode tokens inside a patch file (in place, with backup).
apply_patch() {
  local file="$1"

  echo "  applying $(basename "${file}")"

  # Work on a copy so the series stays re-appliable after an upstream bump.
  local tmp
  tmp="$(mktemp)"
  cat "${file}" > "${tmp}"

  replace "s|!!APP_NAME!!|${APP_NAME}|g" "${tmp}"
  replace "s|!!APP_NAME_LC!!|${APP_NAME_LC}|g" "${tmp}"
  replace "s|!!BINARY_NAME!!|${BINARY_NAME}|g" "${tmp}"
  replace "s|!!ORG_NAME!!|${ORG_NAME}|g" "${tmp}"
  replace "s|!!GH_REPO_PATH!!|${GH_REPO_PATH}|g" "${tmp}"
  replace "s|!!ASSETS_REPOSITORY!!|${ASSETS_REPOSITORY}|g" "${tmp}"
  replace "s|!!GLOBAL_DIRNAME!!|${GLOBAL_DIRNAME}|g" "${tmp}"
  replace "s|!!RELEASE_VERSION!!|${RELEASE_VERSION}|g" "${tmp}"
  replace "s|!!TUNNEL_APP_NAME!!|${TUNNEL_APP_NAME}|g" "${tmp}"
  replace "s|!!DARWIN_BUNDLE_ID!!|${DARWIN_BUNDLE_ID}|g" "${tmp}"
  replace "s|!!LINUX_DESKTOP_NAME!!|${LINUX_DESKTOP_NAME}|g" "${tmp}"
  replace "s|!!URL_PROTOCOL!!|${URL_PROTOCOL}|g" "${tmp}"

  if ! git apply --ignore-whitespace --check "${tmp}" 2>/dev/null; then
    echo "error: patch does not apply cleanly: ${file}" >&2
    echo "       upstream moved; see docs/UPDATING_UPSTREAM.md" >&2
    git apply --ignore-whitespace --3way "${tmp}" 2>&1 | sed 's/^/       /' >&2 || true
    rm -f "${tmp}"
    exit 1
  fi

  git apply --ignore-whitespace "${tmp}"
  rm -f "${tmp}"
}

# --- apply the edit scripts -------------------------------------------------
# The three edit scripts are the source of truth for every upstream edit:
#
#   apply-ai-patches.py     group A: remove chat, AI, marketplace and telemetry
#   apply-input-patches.py  group B: block paste and drag-and-drop
#   apply-brand-edits.sh    group C: user-visible branding strings
#
# patches/*.patch is the captured, reviewable form of the same edits. It is
# regenerated from the patched tree by scripts/capture-patch.sh, so the two can
# never drift apart for long; the scripts are applied here because they report
# a precise failure (file, pattern) instead of a patch conflict.
echo "Applying HandCode edit scripts to ${VSCODE_SRC}"

# The tree is reset to the pinned tag first, so a hand edit cannot leak into
# the build and a rerun always starts from the same state.
git -C "${VSCODE_SRC}" checkout -- .
git -C "${VSCODE_SRC}" clean -fd -e node_modules -e out -e .build -e extensions/handcode-runners > /dev/null

python "${REPO_ROOT}/scripts/apply-ai-patches.py" "${VSCODE_SRC}"
python "${REPO_ROOT}/scripts/apply-input-patches.py" "${VSCODE_SRC}"
bash "${REPO_ROOT}/scripts/apply-brand-edits.sh" "${VSCODE_SRC}"

# --- verification ------------------------------------------------------------
# The edit scripts are the source of truth. The verification step asserts that
# every HandCode marker comment is present and that the upstream code each
# edit was meant to remove is actually gone, so a silently mis-applied patch
# fails the build instead of shipping.
echo "Verifying HandCode markers in the patched sources"
python "${REPO_ROOT}/scripts/verify-patches.py" "${VSCODE_SRC}"

# --- overlay new files ------------------------------------------------------
if [[ -d "${REPO_ROOT}/overlay" ]]; then
  echo "Copying overlay/"
  # rsync is not guaranteed on macOS runners; use tar for a portable copy.
  ( cd "${REPO_ROOT}/overlay" && tar cf - . ) | ( cd "${VSCODE_SRC}" && tar xf - )
fi

# --- product configuration --------------------------------------------------
if [[ -f "${REPO_ROOT}/product/product.json" ]]; then
  echo "Installing product.json"
  tmp="$(mktemp)"
  cat "${REPO_ROOT}/product/product.json" > "${tmp}"
  replace "s|!!APP_NAME!!|${APP_NAME}|g" "${tmp}"
  replace "s|!!APP_NAME_LC!!|${APP_NAME_LC}|g" "${tmp}"
  replace "s|!!BINARY_NAME!!|${BINARY_NAME}|g" "${tmp}"
  replace "s|!!ORG_NAME!!|${ORG_NAME}|g" "${tmp}"
  replace "s|!!GH_REPO_PATH!!|${GH_REPO_PATH}|g" "${tmp}"
  replace "s|!!ASSETS_REPOSITORY!!|${ASSETS_REPOSITORY}|g" "${tmp}"
  replace "s|!!GLOBAL_DIRNAME!!|${GLOBAL_DIRNAME}|g" "${tmp}"
  replace "s|!!TUNNEL_APP_NAME!!|${TUNNEL_APP_NAME}|g" "${tmp}"
  replace "s|!!RELEASE_VERSION!!|${RELEASE_VERSION}|g" "${tmp}"
  replace "s|!!DARWIN_BUNDLE_ID!!|${DARWIN_BUNDLE_ID}|g" "${tmp}"
  replace "s|!!LINUX_DESKTOP_NAME!!|${LINUX_DESKTOP_NAME}|g" "${tmp}"
  replace "s|!!URL_PROTOCOL!!|${URL_PROTOCOL}|g" "${tmp}"
  replace "s|!!WIN32_APP_USER_MODEL_ID!!|${WIN32_APP_USER_MODEL_ID}|g" "${tmp}"
  replace "s|!!WIN32_REG_VALUE_NAME!!|${WIN32_REG_VALUE_NAME}|g" "${tmp}"
  cp "${tmp}" "${VSCODE_SRC}/product.json"
  rm -f "${tmp}"
fi

echo "Patch series applied successfully."
