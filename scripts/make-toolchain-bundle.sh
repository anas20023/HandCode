#!/usr/bin/env bash
# Builds a downloadable HandCode toolchain bundle from an installed toolchain.
#
# The bundle is what a school distributes to its students: unpack it into
# <home>/.handcode-shared/toolchains/<language>/ and the runner finds it.
#
# Usage:
#   scripts/make-toolchain-bundle.sh python
#   scripts/make-toolchain-bundle.sh cpp --from "/c/Program Files/CodeBlocks/MinGW/bin"
#   scripts/make-toolchain-bundle.sh java --from "/c/Program Files/Java/jdk-21"
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

LANGUAGE=""
FROM=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    -*) echo "unknown argument: $1" >&2; exit 1 ;;
    *)
      if [[ -z "${LANGUAGE}" ]]; then
        LANGUAGE="$1"
      fi
      shift
      ;;
  esac
done

case "${LANGUAGE}" in
  c|cpp|python|java) ;;
  *) echo "usage: $0 <c|cpp|python|java> [--from <toolchain dir>]" >&2; exit 1 ;;
esac

OUT_DIR="${REPO_ROOT}/toolchains/dist"
mkdir -p "${OUT_DIR}"

# --- locate the toolchain ----------------------------------------------------
if [[ -z "${FROM}" ]]; then
  case "${LANGUAGE}" in
    c)   FROM="$(command -v gcc || true)"; FROM="${FROM%/*}" ;;
    cpp) FROM="$(command -v g++ || true)"; FROM="${FROM%/*}" ;;
    python) FROM="$(command -v python3 || command -v python || true)"; FROM="${FROM%/*}" ;;
    java) FROM="$(command -v java || true)"; FROM="${FROM%/*}"; FROM="${FROM%/bin}" ;;
  esac
fi

if [[ -z "${FROM}" || ! -d "${FROM}" ]]; then
  echo "error: no ${LANGUAGE} toolchain found; pass --from <dir>" >&2
  exit 1
fi

echo "=== HandCode toolchain bundle ==="
echo "  language : ${LANGUAGE}"
echo "  source   : ${FROM}"
echo "  output   : ${OUT_DIR}"

# --- collect the files -------------------------------------------------------
STAGE="$(mktemp -d)"
trap 'rm -rf "${STAGE}"' EXIT
TARGET="${STAGE}/${LANGUAGE}"

# Copies the named executables out of a directory, trying the bare name and the
# Windows `.exe` suffix. A toolchain on Windows has `python.exe`, not `python`.
copy_executables() {
  local dir="$1"; shift
  local dest="${COPY_DEST:-${TARGET}}"
  local exe
  for exe in "$@"; do
    if [[ -f "${dir}/${exe}" ]]; then
      cp "${dir}/${exe}" "${dest}/"
    elif [[ -f "${dir}/${exe}.exe" ]]; then
      cp "${dir}/${exe}.exe" "${dest}/"
    fi
  done
}

case "${LANGUAGE}" in
  c|cpp)
    # A compiler is not a single executable: gcc drives `cc1` out of libexec
    # and links against the runtime in lib and the MinGW DLLs. Copying only
    # the driver produces a toolchain that fails with "cannot execute cc1".
    #
    # So the whole toolchain tree is copied, and only the parts that are not
    # needed for compiling and linking are left out.
    local_root="${FROM%/bin}"
    if [[ -d "${local_root}/libexec" ]]; then
      # The `bin` directory has to be preserved: gcc resolves `cc1` relative
      # to its own path as `../libexec/gcc/...`, so a flattened layout makes
      # the compiler fail with "cannot execute cc1".
      mkdir -p "${TARGET}/bin"
      COPY_DEST="${TARGET}/bin"
      copy_executables "${FROM}" gcc g++ cc c++ clang clang++ cpp
      COPY_DEST=""
      for part in libexec lib include; do
        [[ -d "${local_root}/${part}" ]] && cp -r "${local_root}/${part}" "${TARGET}/"
      done
      # The target-specific tree: the C standard headers (`stdio.h` and
      # friends) live here, not in the top-level `include`. Without it the
      # compiler runs but every `#include <stdio.h>` fails.
      for target in "${local_root}"/x86_64-*-mingw32; do
        if [[ -d "${target}" ]]; then
          cp -r "${target}" "${TARGET}/"
          break
        fi
      done
      # The MinGW runtime: the DLLs the produced programs link against.
      if [[ -d "${local_root}/bin" ]]; then
        for dll in "${local_root}"/bin/*.dll; do
          [[ -f "${dll}" ]] && cp "${dll}" "${TARGET}/bin/"
        done
      fi
    else
      # Not a MinGW-style layout: fall back to the executables alone.
      mkdir -p "${TARGET}"
      copy_executables "${FROM}" gcc g++ cc c++ clang clang++ cpp
    fi
    ;;
  python)
    mkdir -p "${TARGET}"
    copy_executables "${FROM}" python python3
    ;;  java)
    # A JDK is a directory tree; copy it whole so the JVM keeps working.
    mkdir -p "${TARGET}"
    cp -r "${FROM}/." "${TARGET}/"
    ;;
esac

if [[ -z "$(ls -A "${TARGET}")" ]]; then
  echo "error: nothing collected from ${FROM}" >&2
  exit 1
fi

# --- verify the staged bundle ------------------------------------------------
#
# The bundle is checked by compiling and running a real program out of the
# staged directory. A toolchain that has been laid out wrongly only fails when
# something is linked, and the failure is a linker error that tells the student
# nothing. Checking here means a broken bundle never gets published.
if [[ "${LANGUAGE}" == "cpp" || "${LANGUAGE}" == "c" ]]; then
  echo "verifying the staged toolchain"
  VERIFY_DIR="$(mktemp -d)"
  trap 'rm -rf "${VERIFY_DIR}"' EXIT

  if [[ "${LANGUAGE}" == "cpp" ]]; then
    cat > "${VERIFY_DIR}/probe.cpp" <<'PROBE'
#include <iostream>
int main() { std::cout << "handcode-toolchain-ok" << std::endl; return 0; }
PROBE
    COMPILER="${TARGET}/bin/g++"
    SOURCE="${VERIFY_DIR}/probe.cpp"
  else
    cat > "${VERIFY_DIR}/probe.c" <<'PROBE'
#include <stdio.h>
int main(void) { printf("handcode-toolchain-ok\n"); return 0; }
PROBE
    COMPILER="${TARGET}/bin/gcc"
    SOURCE="${VERIFY_DIR}/probe.c"
  fi

  if [[ ! -x "${COMPILER}" ]]; then
    echo "error: ${COMPILER} is missing from the bundle" >&2
    exit 1
  fi

  # `-B` points the compiler at its own tools, the same way the runner does at
  # runtime, so the check exercises the real invocation.
  PREFIX=""
  for target in "${TARGET}"/x86_64-*-mingw32; do
    if [[ -d "${target}/bin" ]]; then
      PREFIX="-B${target}/bin"
      break
    fi
  done

  if ! "${COMPILER}" ${PREFIX} "${SOURCE}" -o "${VERIFY_DIR}/probe" 2>"${VERIFY_DIR}/err.txt"; then
    echo "error: the staged toolchain cannot compile a program:" >&2
    sed 's/^/       /' "${VERIFY_DIR}/err.txt" >&2
    exit 1
  fi

  if ! "${VERIFY_DIR}/probe" | grep -q "handcode-toolchain-ok"; then
    echo "error: the program built by the staged toolchain did not run" >&2
    exit 1
  fi

  echo "  the staged toolchain compiles and runs"
fi

ARCHIVE="${OUT_DIR}/handcode-toolchain-${LANGUAGE}-$(uname -m).zip"
if command -v 7z >/dev/null 2>&1; then
  ( cd "${STAGE}" && 7z a -tzip -bso0 -bsp0 "${ARCHIVE}" "${LANGUAGE}" >/dev/null )
else
  ( cd "${STAGE}" && zip -qr "${ARCHIVE}" "${LANGUAGE}" )
fi

echo
echo "Bundle written: ${ARCHIVE}"
du -h "${ARCHIVE}"
echo
echo "Install it by unpacking into <home>/.handcode-shared/toolchains/"
