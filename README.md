# HandCode

HandCode is a desktop editor for learning to program by typing your own solutions.
It builds on [Code - OSS](https://github.com/microsoft/vscode) and includes
single-file runners for **C, C++, Java, and Python**, plus tools for checking
solutions against sample input and output.

[Build on Windows](#build-on-windows) · [Run a program](#run-a-program) ·
[Test a solution](#test-a-solution) · [Development](#development)

![HandCode showing a C program, the test panel, and its output in the integrated terminal](hc-ui-final3.png)

## How HandCode supports practice

- The editor blocks paste and drag-and-drop insertion. Notebook cells also block
  paste. Auto-indent, bracket completion, snippets, and undo still work.
- HandCode ships without Copilot, the Chat panel, or the **Open in Agents**
  title bar button. The Extensions view searches installed extensions only.
  You can install a local `.vsix` file even though the Marketplace is disabled.
- The editor includes Prettier for offline formatting, JetBrains Mono, and the
  **Learn with Sumit** dark and light themes.

The input restrictions support typing practice. Students can still open existing
files, use the terminal, and run local programs. Only run code you trust.

## Build on Windows

The [changelog](CHANGELOG.md) lists HandCode `0.1.0` as unreleased. If you
already have a packaged copy, open `HandCode.exe` and [set up a language
toolchain](#run-a-program).

**Windows x64** is the verified build target. The build script detects Linux
and macOS, but the Node and pnpm wrappers currently expect Windows executables.

### Prerequisites

- Git for Windows with **Git Bash**, `curl`, `tar`, and `unzip`
- Python 3 available as `python` in Git Bash
- Visual Studio 2022 Build Tools with the C++ workload, matching MSVC x64/x86
  Spectre-mitigated libraries, and the Windows SDK
- Internet access for the initial tool downloads, upstream clone, and dependencies

[version.sh](version.sh) pins Code - OSS `1.150.0`, Node.js `24.22.3`, pnpm
`12.16.0`, and Electron `43.8.13`. The setup script installs Node.js and pnpm
locally. The compilers and interpreters used to run student programs are separate.

### Build and launch

> [!WARNING]
> Start in a **new, empty parent directory**. The build downloads Code - OSS
> into `../vscode` relative to the HandCode repository. If that checkout already
> exists, the build discards local edits and removes untracked files there.
> It also writes to `../tools` and replaces the app in `../handcode-win32-x64`.

Run these commands in Git Bash. The clone options keep the shell scripts on LF
line endings.

```bash
git clone -c core.autocrlf=false -c core.eol=lf https://github.com/anas20023/HandCode.git
cd HandCode
bash scripts/setup-node.sh
bash scripts/build.sh --arch x64
```

After the build finishes, launch `../handcode-win32-x64/HandCode.exe`. Keep the
executable with the rest of the packaged folder.

For a compile check without packaging, use `bash scripts/build.sh --compile-only`.
Both modes prepare and clean the upstream checkout. To change the defaults,
export `VSCODE_SRC` and `HANDCODE_TOOLS_DIR` as absolute paths to dedicated
directories before setup and build. The package appears next to `VSCODE_SRC`.

## Run a program

Install a toolchain for the language you want to use. Open the Command Palette
with **Ctrl+Shift+P** and run **HandCode: Show Toolchain Status**. It lists the
paths HandCode found and checks that the C and C++ compilers can compile and link
a small program.

| Language | File extensions | Toolchain | Optional setting |
| --- | --- | --- | --- |
| C | `.c` | MinGW GCC with C11 support | `handcode.cCompiler` |
| C++ | `.cpp`, `.cc`, `.cxx` | MinGW G++ with C++17 support | `handcode.cppCompiler` |
| Java | `.java` | JDK with single-file source launch support | `handcode.javaHome` |
| Python | `.py` | Python 3 | `handcode.pythonInterpreter` |

HandCode checks the configured path first, then the local toolchain directory,
then `PATH`. If HandCode already finds your tools, [try the example](#try-a-c-program).
Otherwise, add the settings you need to `settings.json`. Replace the example
paths with your own executable paths or, for Java, the JDK root.

```json
{
  "handcode.cCompiler": "C:/MinGW/bin/gcc.exe",
  "handcode.cppCompiler": "C:/MinGW/bin/g++.exe",
  "handcode.javaHome": "C:/Java/jdk-21",
  "handcode.pythonInterpreter": "C:/Python313/python.exe",
  "handcode.terminal.profile": "auto"
}
```

For a shared installation across profiles, place toolchains under
`%USERPROFILE%/.handcode-shared/toolchains/`. Both C and C++ use `cpp/bin/`.
Keep the rest of the MinGW tree alongside `bin/`, including `libexec/`, `lib/`,
and the target directory. The other entry points are `python/python.exe` and
`java/bin/java.exe`. See the [MinGW layout guide](toolchains/README.md#the-layout-a-cc-toolchain-has-to-keep).

### Try a C++ program

Open a folder, create `sum.cpp`, and type the following program.

```cpp
#include <iostream>

int main() {
    int a, b;
    if (std::cin >> a >> b) {
        std::cout << a + b << '\n';
    }
}
```

Save the file, keep the editor focused, and press **F5** or click **Run**.
Enter `2 3` in the terminal and press Enter. The program should print `5`.
Compiler diagnostics appear in **Output → HandCode**. The default terminal
profile prefers Bash when available.

For Java, the runner captures output in the HandCode channel. The current Python
runner starts the script once to capture output and again in the terminal. For
scripts with side effects or interactive input, run `python script.py` directly
in the terminal to execute just once.

## Test a solution

**HandCode CPH** uses the same toolchains as **Run**. To check the program
above, create two small text files in the same folder as `sum.cpp`.

1. Save `sample.in` containing `2 3` and `sample.out` containing `5`.
2. Return to `sum.cpp`. Open the Command Palette and choose
   **HandCode CPH: Set Test Input File**. Select `sample.in`.
3. Choose **HandCode CPH: Set Expected Output File** and select `sample.out`.
4. Run **HandCode CPH: Run Test**. Open the beaker icon in the Activity Bar to
   see **sample.in passed**.
5. Change `sample.out` to `6`, save it, and rerun from `sum.cpp`. The
   **HandCode CPH** output channel reports the first mismatch on line 1.

HandCode CPH remembers one input/output pair per source file. **Run All Tests**
uses that same pair. The judge combines standard output and standard error,
ignores trailing spaces, tabs, and final blank lines, and stops the program
after 10 seconds by default. Adjust `handcode.cph.runTimeoutSeconds` in Settings.

For the next exercise, run **HandCode CPH: New Problem** and enter `1` to
create `problem1.cpp` with a C++ starter template.

The separate **CPH Judge** panel comes from the bundled
[Competitive Programming Helper](overlay/extensions/handcode-cph-marketplace/readme.md).
Use **Ctrl+Alt+B** there to manage multiple test cases.

## Development

[build.sh](scripts/build.sh) prepares the upstream checkout, applies HandCode's
edits, copies the overlay, and generates `product.json`. It then installs
dependencies with pnpm and runs the upstream Gulp tasks. Make persistent changes
in this repository so they survive the next build.

| Path | Purpose |
| --- | --- |
| [version.sh](version.sh) and [product/](product/) | Upstream and tool versions, product identity, and icons |
| [scripts/apply-patches.sh](scripts/apply-patches.sh) | Order of the [workbench](scripts/apply-ai-patches.py), [input](scripts/apply-input-patches.py), and [branding](scripts/apply-brand-edits.sh) edits, verification, and overlay copy |
| [patches/](patches/) | Captured diff for review. The build runs the edit scripts directly, so editing the diff alone has no effect. |
| [overlay/extensions/](overlay/extensions/) | TypeScript sources for the [runners](overlay/extensions/handcode-runners/src/), [HandCode CPH](overlay/extensions/handcode-cph/src/), and [theme](overlay/extensions/handcode-theme/), plus prebuilt CPH Judge and Prettier extensions |
| [overlay/resources/](overlay/resources/) | Platform icons copied into the upstream tree |
| [toolchains/](toolchains/) | Toolchain notes and archives generated by [make-toolchain-bundle.sh](scripts/make-toolchain-bundle.sh) |

### Verify changes

The build runs [verify-patches.py](scripts/verify-patches.py) automatically.
To check the patched source again without resetting the checkout, run this
command from the HandCode repository root.

```bash
python scripts/verify-patches.py "${VSCODE_SRC:-../vscode}"
```

For a desktop smoke test, run the [C++ example](#try-a-c-program), check both
[judge results](#test-a-solution), and confirm that typing works while pasting
and dropping text into the editor leave the document unchanged.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| Patch verification fails | Compare `git -C ../vscode rev-parse HEAD` with `VSCODE_COMMIT` in `version.sh`. An existing checkout stays on its current revision. |
| Native build fails with `MSB8040` | Install the Spectre-mitigated libraries matching the selected MSVC toolset. Set `vs2022_install` if Build Tools is outside the detected locations. |
| Packaging fails with `EBUSY` or `EPERM` | Close HandCode and any terminals using the package directory before rebuilding. |
| GCC reports a missing `cc1`, linker, or header | Restore the complete MinGW directory tree, then rerun **HandCode: Show Toolchain Status**. |

See the [changelog](CHANGELOG.md) for release notes and the
[progress log](PROGRESS.md) for build history and verification results.

## License

HandCode is distributed under the [MIT License](LICENSE) and is based on
Microsoft's MIT-licensed Code - OSS. Bundled components retain their own licenses,
including [Competitive Programming Helper](overlay/extensions/handcode-cph-marketplace/LICENSE.txt)
(GPL-3.0-or-later), [Prettier for VS Code](overlay/extensions/handcode-prettier/LICENSE.txt)
(MIT), and [JetBrains Mono](overlay/extensions/handcode-theme/media/LICENSE-OFL.txt)
(SIL Open Font License 1.1).
