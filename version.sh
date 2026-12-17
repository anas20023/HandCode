#!/usr/bin/env bash
# HandCode build configuration.
#
# Every upstream-coupled value is pinned here so that an upstream bump is a
# single-file change plus a patch rebase (see docs/UPDATING_UPSTREAM.md).

# --- Upstream pin -----------------------------------------------------------
# Pinned upstream Code - OSS tag.
VSCODE_TAG="${VSCODE_TAG:-1.150.0}"
# Commit of that tag, used for reproducible clones and for `git describe`.
VSCODE_COMMIT="${VSCODE_COMMIT:-c1c08d4bc39acf595a956a93846b9cd257d466af}"
# Node.js version required to build this upstream tag (matches upstream .nvmrc).
NODE_VERSION="${NODE_VERSION:-24.22.3}"
# Package manager pinned by upstream (package.json "packageManager").
PNPM_VERSION="${PNPM_VERSION:-12.16.0}"
# Electron version vendored by this upstream tag.
ELECTRON_VERSION="${ELECTRON_VERSION:-43.8.13}"

# --- Product identity -------------------------------------------------------
APP_NAME="${APP_NAME:-HandCode}"
APP_NAME_LC="${APP_NAME_LC:-handcode}"
# Executable / binary name (no extension).
BINARY_NAME="${BINARY_NAME:-handcode}"
# Reverse-DNS identifiers.
DARWIN_BUNDLE_ID="${DARWIN_BUNDLE_ID:-dev.handcode.editor}"
LINUX_DESKTOP_NAME="${LINUX_DESKTOP_NAME:-dev.handcode.editor}"
WIN32_REG_VALUE_NAME="${WIN32_REG_VALUE_NAME:-HandCode}"
WIN32_APP_USER_MODEL_ID="${WIN32_APP_USER_MODEL_ID:-dev.handcode.editor}"
# URL scheme handler, e.g. handcode://
URL_PROTOCOL="${URL_PROTOCOL:-handcode}"
# Folder used under the user home for user data (settings, logs, toolchains).
GLOBAL_DIRNAME="${GLOBAL_DIRNAME:-handcode}"

# --- Release / distribution -------------------------------------------------
ORG_NAME="${ORG_NAME:-HandCode}"
GH_REPO_PATH="${GH_REPO_PATH:-HandCode/HandCode}"
ASSETS_REPOSITORY="${ASSETS_REPOSITORY:-HandCode/HandCode}"
RELEASE_VERSION="${RELEASE_VERSION:-0.1.0}"
TUNNEL_APP_NAME="${TUNNEL_APP_NAME:-handcode-tunnel}"

# --- Toolchain hosting ------------------------------------------------------
# Where the first-run installer fetches toolchain archives from.
TOOLCHAIN_RELEASE_BASE="${TOOLCHAIN_RELEASE_BASE:-https://github.com/${GH_REPO_PATH}/releases/download/v${RELEASE_VERSION}}"

# --- Build knobs ------------------------------------------------------------
# Set to "no" to skip the Electron packaging step (fast compile-only iteration).
SHOULD_BUILD="${SHOULD_BUILD:-yes}"
# "yes" when building inside CI (packaging handled by a separate job).
CI_BUILD="${CI_BUILD:-no}"
# Max heap for the gulp build in MB.
MAX_OLD_SPACE_SIZE="${MAX_OLD_SPACE_SIZE:-8192}"
