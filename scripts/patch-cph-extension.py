#!/usr/bin/env python3
"""Patches the vendored Competitive Programming Helper extension for HandCode.

The marketplace build of the extension is a minified bundle, so it cannot be
rebuilt from source inside this repository. It is patched in place instead, and
this script is what makes that patch re-derivable: it can be re-run against a
fresh copy of the extension after an upstream update.

Two things are patched.

1. **The compiler is resolved to an absolute path.**

   The extension compiles by spawning the compiler *name* -- `gcc`, `g++` --
   which is looked up on PATH. That is what produces the failure in the
   screenshot:

       /../../x86_64-w64-mingw32/bin/ld.exe: cannot find

   A compiler resolves its linker relative to its own `lib/gcc/<target>/<version>`
   directory, four levels up, and expects the target tree (`x86_64-w64-mingw32/`)
   at the toolchain root. When the toolchain has been moved -- which is the
   normal case for a toolchain HandCode installs under its shared folder -- that
   relationship no longer holds, and the linker is not found.

   Resolving the compiler to its real path, and telling it where its tools are
   with `-B`, keeps it working wherever it is installed.

2. **The live-user-count banner is switched off.**

   The extension can phone a third-party server to show how many people are
   using it. HandCode does not contact third-party services, so the feature is
   turned off in the manifest.

Usage:
    scripts/patch-cph-extension.py <path-to-extension-dir>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

MARKER = "HandCode: the compiler is resolved to an absolute path"


def fail(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def patch_bundle(bundle: Path) -> None:
    """Resolves the compiler command to an absolute path with a tool prefix."""
    source = bundle.read_text(encoding="utf-8")

    if MARKER in source:
        print(f"  SKIP {bundle.name} (already patched)")
        return

    # The two getters that name the compiler for C and C++. The original text is
    # `t.getCCommand=()=>g("language.c.Command")||"gcc"`, and the replacement
    # wraps the value in a resolver that knows about the toolchain layout.
    pattern = re.compile(
        r't\.(getCCommand|getCppCommand)=\(\)=>g\("(language\.(?:c|cpp)\.Command)"\)\|\|("(?:gcc|g\+\+)")'
    )

    match = pattern.search(source)
    if not match:
        fail(
            "the compiler getters were not found in the bundle; the upstream "
            "extension changed its shape and this script needs updating"
        )

    helper = (
        'const __handcodeResolveCompiler=()=>{'
        # The toolchain the teacher pinned, if there is one.
        'const __pin=process.env.HANDCODE_TOOLCHAIN_PREFIX||"";'
        # Otherwise look for the toolchain HandCode installed, and then PATH.
        'const __candidates=[];'
        'if(__pin)__candidates.push(__pin);'
        'for(const __ext of ["c","cpp"]){'
        'const __cfg=vscode.workspace.getConfiguration("handcode").get(__ext==="c"?"cCompiler":"cppCompiler");'
        'if(__cfg&&__cfg.trim())__candidates.push(__cfg.trim());'
        '}'
        'const __pathDirs=(process.env.PATH||"").split(process.platform==="win32"?";":":");'
        'for(const __dir of __pathDirs){'
        'if(!__dir)continue;'
        'for(const __name of ["gcc","g++","gcc.exe","g++.exe"]){'
        'const __p=__require("path").join(__dir,__name);'
        'try{__require("fs").accessSync(__p);__candidates.push(__p);}catch{}'
        '}'
        '}'
        'for(const __c of __candidates){'
        'const __bin=__require("path").dirname(__c);'
        'const __root=__require("path").dirname(__bin);'
        # The target tree holds the linker and the runtime libraries.
        'let __target=null;'
        'try{'
        'for(const __e of __require("fs").readdirSync(__root)){'
        'if(/^(x86_64|i686)-.*-mingw/.test(__e)&&__require("fs").existsSync(__require("path").join(__root,__e,"bin"))){'
        '__target=__require("path").join(__root,__e,"bin");break;}'
        '}'
        '}catch{}'
        'if(__target){'
        'globalThis.__handcodeCompilerPrefix=__target;'
        'return __c;'
        '}'
        '}'
        'return null;'
        '};'
        'const __handcodeCompiler=(fallback)=>{'
        'const __resolved=__handcodeResolveCompiler();'
        'return __resolved||fallback;'
        '};'
    )

    def replace(match: re.Match[str]) -> str:
        getter, setting, fallback = match.group(1), match.group(2), match.group(3)
        return (
            f't.{getter}=()=>{{/* {MARKER} */'
            f'const __fallback=g("{setting}")||{fallback};'
            'return __handcodeCompiler(__fallback);}'
        )

    patched = pattern.sub(replace, source)

    if patched == source:
        fail("the compiler getters were not replaced")

    # The compile step has to pass the prefix on the command line, so the
    # compiler knows where its own tools are.
    spawn_pattern = re.compile(
        r't=\(0,u\.spawn\)\(n\.compiler,i,r\)'
    )
    if not spawn_pattern.search(patched):
        fail("the compile spawn was not found in the bundle")

    patched = spawn_pattern.sub(
        't=(0,u.spawn)(n.compiler,'
        '(__handcodeCompilerPrefix?["-B"+__handcodeCompilerPrefix]:[]).concat(i),r)',
        patched,
        count=1,
    )

    # The helper is injected into the bundle's own scope, right after the
    # "use strict" prologue of the module wrapper, so it is in scope for both
    # the getters and the compile step.
    #
    # The bundle imports `vscode` under a mangled name, so the helper reaches
    # the API through the same mangled binding rather than through a
    # `require("vscode")` of its own.
    vscode_binding = _find_vscode_binding(source)
    if vscode_binding is None:
        fail(
            "the bundle's `vscode` import was not found; the upstream "
            "extension changed its shape and this script needs updating"
        )

    helper = helper.replace("vscode.workspace", f"{vscode_binding}.workspace")

    prologue = '"use strict";'
    if prologue not in patched:
        fail("the bundle prologue was not found")

    patched = patched.replace(
        prologue,
        prologue + "const __require=require;" + helper,
        1,
    )

    bundle.write_text(patched, encoding="utf-8")
    print(f"  OK   {bundle.name} (compiler resolved to an absolute path)")


def _find_vscode_binding(source: str) -> str | None:
    """Finds the name the bundle binds the `vscode` module to."""
    # The common shape is `var f=require("vscode")` or `f=require("vscode")`.
    match = re.search(r'(\w+)=require\("vscode"\)', source)
    if match:
        return match.group(1)
    return None


def patch_manifest(manifest: Path) -> None:
    """Turns off the live-user-count banner and pins the compiler commands."""
    import json

    data = json.loads(manifest.read_text(encoding="utf-8"))
    properties = data.get("contributes", {}).get("configuration", {}).get("properties", {})

    changed = False

    # The banner phones a third-party server to count users.
    live = properties.get("cph.general.showLiveUserCount")
    if live is not None and live.get("default") is not False:
        live["default"] = False
        changed = True

    # The compilers are resolved to an absolute path at runtime, so the
    # defaults stay the plain names.
    for key, fallback in (
        ("cph.language.c.Command", "gcc"),
        ("cph.language.cpp.Command", "g++"),
    ):
        entry = properties.get(key)
        if entry is not None and entry.get("default") != fallback:
            entry["default"] = fallback
            changed = True

    if changed:
        manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"  OK   {manifest.name} (manifest adjusted)")
    else:
        print(f"  SKIP {manifest.name} (already adjusted)")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <path-to-extension-dir>", file=sys.stderr)
        return 1

    extension = Path(sys.argv[1])
    if not extension.is_dir():
        fail(f"{extension} is not a directory")

    bundle = extension / "dist" / "extension.js"
    manifest = extension / "package.json"
    for path in (bundle, manifest):
        if not path.is_file():
            fail(f"{path} is missing")

    print("Patching the vendored Competitive Programming Helper extension:")
    patch_bundle(bundle)
    patch_manifest(manifest)
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
