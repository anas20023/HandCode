# HandCode toolchains

HandCode ships the **runner** logic. The compilers and interpreters themselves are
separate downloads, so a school can distribute them on its own terms and a
student's machine does not carry a JDK nobody asked for.

## Why the toolchains are not bundled

Upstream Code - OSS bundles no language runners at all. The `cpp`, `java` and
`python` extensions in the upstream tree are syntax-only stubs: they contribute
grammars, snippets and problem matchers, and nothing else. The real runners
live in marketplace extensions (`ms-python.python`, `redhat.java`,
`ms-vscode.cpptools`), and HandCode removes extension installation — that is the
point of the product. So the runner had to be written, and the toolchain it
drives is a separate download.

## Where HandCode looks for a toolchain

The `handcode-runners` extension searches in this order, and stops at the first
hit:

1. **The teacher's setting.** `handcode.cCompiler`, `handcode.cppCompiler`,
   `handcode.pythonInterpreter` and `handcode.javaHome` pin an exact path. A
   pinned toolchain always wins over whatever else is on the machine.
2. **A toolchain HandCode installed itself.** Under
   `<home>/.handcode-shared/toolchains/`, with one folder per language:
   - `cpp/` — contains `gcc.exe`, `g++.exe`, `clang.exe`, `clang++.exe`
   - `python/` — contains `python.exe`
   - `java/` — contains `bin/java.exe` (a full JDK layout)
3. **PATH.** The usual executables for the platform.

When none of them finds a toolchain, the runner says so and names the setting to
change, instead of failing with a compiler error the student cannot act on.

## Installing a toolchain

The folders above are plain directories: unpack the toolchain into it and
restart HandCode. To see what was found, run **HandCode: Show Toolchain Status**
from the command palette.

```
%USERPROFILE%\.handcode-shared\toolchains\
├── cpp\
│   ├── gcc.exe
│   ├── g++.exe
│   └── ...
├── python\
│   ├── python.exe
│   └── ...
└── java\
    ├── bin\java.exe
    └── ...
```

## Toolchains used to verify this build

| Language | Toolchain |
|---|---|
| C / C++ | GCC and G++ (MinGW) — `C:\Program Files\CodeBlocks\MinGW\bin` |
| C / C++ | MSVC `cl.exe` 14.44.35207 with the Windows SDK 10.0.22621.0 |
| Python | CPython 3.15 — `%LOCALAPPDATA%\Programs\Python\Python315` |
| Java | no JDK was installed on the verification machine |

The Java runner is therefore verified by construction and by the missing-toolchain
message, not by a successful compile. A JDK has to be installed before the Java
runner can be exercised end to end.

## The layout a C/C++ toolchain has to keep

This is the part that is easy to get wrong, and it was the cause of the
`/../../x86_64-w64-mingw32/bin/ld.exe: cannot find` failure.

A compiler is not one program. `gcc` is a driver that:

- runs `cc1` out of `libexec/gcc/<target>/<version>/` to do the actual compiling,
- runs `ld` out of the target tree to link, and
- finds the C runtime in `<root>/x86_64-w64-mingw32/lib/`.

It resolves the linker **relative to its own location**, four levels up from
`lib/gcc/<target>/<version>/`, and expects the target tree to sit at the
toolchain root. A compiler that was built for one directory layout and is then
moved breaks that relationship, and the linker is not found.

So a usable MinGW toolchain looks like this, and the parts have to stay
together:

```
<toolchain>/
├── bin/                        the drivers: gcc.exe, g++.exe
├── libexec/gcc/<target>/<ver>/ cc1.exe and friends
├── lib/gcc/<target>/<ver>/     the target libraries and headers
└── x86_64-w64-mingw32/
    ├── bin/                    ld.exe, as.exe
    ├── include/                stdio.h and the rest of the C headers
    └── lib/                    the C runtime
```

Two mistakes are easy to make, and both produce a confusing error:

| What was done | What happens |
|---|---|
| Only `bin/` was copied | `cannot execute 'cc1'` — the compiler has no `libexec` |
| The tree was copied but the target directory was left out | `stdio.h: No such file or directory` |

HandCode now handles this in two ways:

1. **The toolchain is verified before it is used.** The runner compiles a small
   program with it the first time a language is run. A toolchain that cannot
   link is reported as broken, with the compiler's own message, instead of
   failing later with a linker error the student cannot act on. Run
   **HandCode: Show Toolchain Status** to see the result for every language.
2. **The compiler is told where its tools are.** The `-B` option points the
   compiler at the target tree, so a toolchain that has been moved still
   resolves its linker. The same applies to the vendored Competitive Programming
   Helper extension, whose compiler command is resolved to an absolute path.

## Building a downloadable bundle

`scripts/make-toolchain-bundle.sh` produces a distributable archive from a
toolchain that is already installed on the machine, so the same toolchain a
teacher has tested is what students download.

