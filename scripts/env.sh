#!/usr/bin/env bash
# Sets up the build environment (Node, pnpm) for a HandCode build.
#
# Usage:
#   source scripts/env.sh          # for the current shell
#   . scripts/env.sh && pnpm install
#
# The upstream tag pins a Node version in .nvmrc; upstream's preinstall hook
# hard-fails on a mismatch, so the version has to be exact.

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

# Where the pinned Node was installed (see scripts/setup-node.sh).
HANDCODE_TOOLS_DIR="${HANDCODE_TOOLS_DIR:-${REPO_ROOT}/../tools}"

NODE_DIR="${HANDCODE_TOOLS_DIR}/node-v${NODE_VERSION}-win-x64"
if [[ -d "${NODE_DIR}" ]]; then
  export PATH="${NODE_DIR}:${PATH}"
  # Some Git-Bash setups alias `node` to `winpty node.exe`, which needs a real
  # TTY. Under a non-interactive shell winpty fails with
  # "stdout is not a tty" and swallows the program's output, so drop the alias
  # and call node.exe directly.
  unalias node 2>/dev/null || true
  unset -f node 2>/dev/null || true
  node() { "${NODE_DIR}/node.exe" "$@"; }
  export -f node 2>/dev/null || true
fi

export VSCODE_SRC="${VSCODE_SRC:-${REPO_ROOT}/../vscode}"
export HANDCODE_REPO="${REPO_ROOT}"

# --- Windows SDK ------------------------------------------------------------
# The upstream win32 packaging task shells out to `signtool.exe` to strip an
# existing Authenticode signature before it runs rcedit on the binaries. It
# is not optional and not guarded, so the Windows SDK has to be on PATH or the
# package task dies with `spawn signtool.exe ENOENT` *after* the app has
# already been assembled.
if [[ -z "${WINSDK_BIN_DIR:-}" ]]; then
  for sdk_root in "/c/Program Files (x86)/Windows Kits/10/bin"; do
    if [[ -d "${sdk_root}" ]]; then
      # Pick the newest SDK version directory that ships an x64 signtool.
      # The path contains spaces, so the candidates are read line by line
      # instead of through word splitting in a `for` over `$(...)`.
      while IFS= read -r candidate; do
        if [[ -f "${candidate}/signtool.exe" ]]; then
          WINSDK_BIN_DIR="${candidate}"
          break
        fi
      done < <(printf '%s\n' "${sdk_root}"/*/x64 | sort -V -r)
      [[ -n "${WINSDK_BIN_DIR}" ]] && break
    fi
  done
fi

if [[ -n "${WINSDK_BIN_DIR:-}" ]]; then
  export WINSDK_BIN_DIR
  # Node spawns signtool.exe with the Windows CreateProcess API, which does
  # not understand POSIX-style /c/... paths. The same directory is added in
  # its native Windows form so the child process can resolve the binary.
  export PATH="${WINSDK_BIN_DIR}:${PATH}"
  win_sdk_bin_dir="$(cygpath -w "${WINSDK_BIN_DIR}" 2>/dev/null || true)"
  if [[ -n "${win_sdk_bin_dir}" ]]; then
    export WINSDK_BIN_DIR_WIN="${win_sdk_bin_dir}"
    export PATH="${win_sdk_bin_dir}:${PATH}"
  fi
fi

# --- Visual Studio build tools ----------------------------------------------
# Upstream's preinstall hook hard-fails when it cannot find a Visual Studio
# C++ toolchain, because the native node modules are compiled with it. A
# Build Tools installation is often outside the default Program Files layout
# (for example `C:\BuildTools`), so the install root is discovered here and
# passed through the environment variable upstream looks for.
if [[ -z "${vs2022_install:-}" && -z "${vs2026_install:-}" ]]; then
  for vs_root in "/c/BuildTools" "/c/Program Files/Microsoft Visual Studio/2022/BuildTools" \
                  "/c/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools"; do
    if [[ -d "${vs_root}/VC/Tools/MSVC" ]]; then
      export vs2022_install="${vs_root}"
      break
    fi
  done
fi

# pnpm installed via corepack next to the pinned Node.
if [[ -d "${NODE_DIR}" ]]; then
  export COREPACK_HOME="${COREPACK_HOME:-${HANDCODE_TOOLS_DIR}/corepack}"
fi

# Use the pinned pnpm (12.16.0) that ships with the pinned Node, so the build
# never picks up a different pnpm from the machine.
export PNPM="${REPO_ROOT}/scripts/pnpm.sh"

# Upstream's own build expects these to be present.
export VSCODE_SKIP_NODE_VERSION_CHECK="${VSCODE_SKIP_NODE_VERSION_CHECK:-0}"

echo "HandCode env:"
echo "  Node        $(node --version 2>/dev/null || echo 'not found')"
# The pinned pnpm is used directly. A bare `pnpm --version` goes through
# corepack, which tries to fetch pnpm from the network and blocks the build
# when the machine is offline.
echo "  pnpm        $("${REPO_ROOT}/scripts/pnpm.sh" --version 2>/dev/null || echo 'not found')"
echo "  upstream    ${VSCODE_SRC} (tag ${VSCODE_TAG})"
echo "  app name    ${APP_NAME} / ${BINARY_NAME}"
echo "  win sdk     ${WINSDK_BIN_DIR:-not found}"
echo "  vs build   ${vs2022_install:-${vs2026_install:-not found}}"
