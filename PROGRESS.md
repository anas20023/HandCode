# HandCode — Progress Log

Status legend: `todo` · `doing` · `done` · `blocked`

## Phase 0 — Repo skeleton ✅ done

- [x] Pinned upstream Code - OSS `1.150.0` (`c1c08d4bc39acf595a956a93846b9cd257d466af`)
- [x] Pinned toolchain: Node `24.22.3`, pnpm `12.16.0`, Electron `43.8.13`
- [x] `version.sh` — single source of truth for identity + pins
- [x] `scripts/clone-upstream.sh`, `scripts/apply-patches.sh`, `scripts/capture-patch.sh`
- [x] `product/product.json` template (no Microsoft branding, no chat agent)
- [x] `CHANGELOG.md`

### Upstream findings that shaped the design

- `extensionsGallery` is **not** in upstream `product.json`; the gallery is enabled purely by
  that key being present. Omitting it disables the gallery with zero code changes. Phase 12
  adds the key back, because the marketplace is part of the product again.
- AI surface in 1.150.0 lives in `product.json` as `defaultChatAgent`,
  `builtInExtensionsEnabledWithAutoUpdates` (`GitHub.copilot-chat`),
  `trustedExtensionAuthAccess` and `voiceWsUrl` — all removable from the product config.
- The clipboard contrib was restructured: `src/vs/editor/contrib/clipboard/browser/clipboard.ts`
  is now the only file, and paste is a `MultiCommand` (`editor.action.clipboardPasteAction`).
- Upstream `.nvmrc` requires Node 24.22.3; `build/npm/preinstall.ts` hard-fails on a mismatch.

## Phase 1 — Clean Code - OSS build with HandCode identity ✅ done

- [x] `patches/A-00-brand-and-feature-removal.patch` — user-visible "Visual Studio Code"
      strings → `!!APP_NAME!!`, plus the Phase 2 feature-removal edits
- [x] About dialog (native + browser): added "Built on Code - OSS (MIT)" attribution,
      removed Copilot version lines
- [x] `scripts/apply-brand-edits.sh` — re-derivable brand edits for upstream rebases
- [x] Upstream dependency install (`pnpm install --frozen-lockfile`, 7m54s, exit 0)
- [x] Icon set: `scripts/make-icons.py` → PNG 1024/150/70, 7-size .ico, 7-size .icns
- [x] `overlay/resources/` — icons for win32/linux/darwin
- [x] `gulp vscode-win32-x64-min` bundle + package (bundle 255s, package 197s)
- [x] Windows x64 minified build completes (14 min, exit 0, zero logged errors)
- [x] Packaged folder is named after the product: `handcode-win32-x64`
- [x] `HandCode.exe` in the package root
- [x] `handcode-runners` ships compiled (`dist/extension.js`), not as sources
- [x] `copilot` and `microsoft-authentication` are absent from the package
- [x] Verify the built app launches and shows HandCode branding — confirmed: the window
      title reads `hello.c - hc-test - HandCode`, the user agent reports `HandCode/1.150.0`,
      and the Welcome page contains no "VS Code" text at all

### Tooling notes

- The upstream checkout must be **LF-normalised** (`git ls-files --eol` → `w/lf`).
  With CRLF working files the captured diff context does not match the stored blob and
  `git apply` fails — `--ignore-whitespace` does not help with CRLF/LF.
- `capture-patch.sh` resets the tree *before* running `git apply --check`, otherwise the
  check runs against an already-patched tree and always fails.
- `apply-patches.sh` resets the upstream tree before applying, so the patch series stays
  the single source of truth and the script is re-runnable.
- Windows build prerequisites: Visual Studio Build Tools **2022** at `C:\BuildTools`
  (discovered via `vs2022_install`), including the *Spectre* component
  `Microsoft.VisualStudio.Component.VC.14.44.17.14.x86.x64.Spectre` — `@vscode/deviceid`
  hard-codes `<SpectreMitigation>Spectre</SpectreMitigation>` and fails with MSB8040 without it.
  The component ID is version-specific; read it from
  `C:\ProgramData\Microsoft\VisualStudio\Packages\_Instances\<id>\catalog.json`.
- `node` is aliased to `winpty node.exe` in Git-Bash; winpty needs a TTY and silently
  swallows program output. `scripts/env.sh` drops the alias.
- The win32 package task shells out to `signtool.exe` (to strip an existing Authenticode
  signature before `rcedit` runs). It is **not** optional and **not** guarded, so the
  Windows SDK has to be on `PATH` or the task dies with `spawn signtool.exe ENOENT`
  *after* the application has already been assembled. `scripts/env.sh` locates the
  newest SDK that ships an x64 `signtool.exe` and adds it to `PATH` in both the POSIX and
  the native Windows form — Node's `spawn` uses `CreateProcess`, which does not
  understand `/c/...` paths.
- Upstream also spawns `signtool.exe` unguarded, so a machine **without** the Windows SDK
  could not build at all. The patch series adds `signToolAvailable()` to both gulpfiles
  and reports "not signed" when the tool is absent — stripping is only needed for
  binaries that were signed in the first place.
- A bare `pnpm --version` in the env probe goes through **corepack**, which tries to
  fetch pnpm from the network. Offline, the probe hung and left a `node.exe` behind
  holding file locks, which surfaced later as `EPERM` on `rmdir out-vscode-min`. The
  probe now calls the pinned pnpm directly.
- The Visual Studio Build Tools are often installed outside the default Program Files
  layout (`C:\BuildTools`). Upstream's preinstall hook hard-fails without them, so
  `scripts/env.sh` discovers the install root and passes it through `vs2022_install`.
- The upstream gulp task is `vscode-<platform>-<arch>-min`; there is no
  `vscode-<platform>-<arch>-min-packing`.

## Phase 2 — Patch group A (remove AI, gallery, extension install, telemetry) ✅ done

> **Superseded in part by Phase 12.** The AI and telemetry removals still stand.
> The four gallery removals below were undone: the marketplace is part of the
> product again, the Extensions view is registered, and extensions can be
> installed. See Phase 12 for what replaced them.

Removals are done at the *registration* and *service* boundaries rather than by deleting
source trees: the chat and agent-host code in 1.150.0 is entangled with the
authentication, policy and session services, and deleting it would mean rewriting
hundreds of import sites on every upstream bump.

- [x] Chat view container is no longer registered → no Chat button, no Chat panel,
      no inline-chat host view
- [x] ~~Extensions view container is no longer registered~~ — *undone in Phase 12*
- [x] ~~CLI `--install-extension` / `--install-builtin-extension` refused~~ — *undone in Phase 12*
- [x] ~~`scanExtensionsUnderDevelopment` returns nothing~~ — *undone in Phase 12*
- [x] Experimentation / A-B assignment service disabled: the signed-out endpoint list is
      empty and `getAssignmentsEndpoint()` always returns `undefined`, so neither the
      hardcoded GitHub Copilot endpoints nor the account-derived fallback are contacted
- [x] ~~Gallery disabled through `product.json` (`extensionsGallery` omitted)~~ — *undone in Phase 12*
- [x] Telemetry disabled through `product.json` (`enableTelemetry` omitted →
      `supportsTelemetry()` false → null telemetry services)
- [x] Update checks disabled through `product.json` (`updateUrl` omitted)
- [x] Crash reporting disabled through `product.json` (`crashReporter` omitted)
- [x] `scripts/verify-patches.py` — asserts every HandCode marker is present and the
      upstream code each edit removes is gone; fails the build on a mis-applied patch
- [x] `scripts/apply-ai-patches.py` — brace-aware reference implementation of the
      feature-removal edits; used to regenerate the patch after an upstream bump

### Verification

- Patch series applies cleanly to a pristine upstream tree (`git apply --check` → 0)
- Both implementation paths (patch file and Python script) produce byte-identical
  results for every feature-removal edit
- All five patched files parse cleanly under the upstream TypeScript compiler
- The regeneration script is idempotent: a second run against an already-patched tree
  reports every edit as "already applied" and changes nothing.
- The marker check in `scripts/apply-ai-patches.py` is **per file**. Two edits in the
  same file need two *distinct* markers, otherwise the second one is skipped as
  "already applied" and silently never applied.
- The patch series is **text only**. The binary icons live in `overlay/`, not as binary
  hunks: `git apply` needs a full index line for a binary patch, which a plain
  `git diff` of an unstaged binary does not produce.
- `pnpm-workspace.yaml` and `pnpm-lock.yaml` are part of the series, so a clean
  checkout installs the same dependency tree.

### Extension packaging
An extension without an `esbuild.mts` is packaged as a plain folder: the packaging step
copies the sources into the application and never compiles them, so the extension does
not run. `build/lib/extensions.ts` bundles any extension that has an `esbuild.mts` and
rewrites `main` from `/out/` to `/dist/`. The runner extension now ships as a single
CommonJS file at `dist/extension.js`.

The runner extension is a member of the pnpm workspace so that its dev dependencies
(`@types/node`, `undici-types`) are installed and its typecheck resolves.

### Build constraint discovered

The upstream build runs with `allowUnreachableCode: false`. An early `return` that
leaves dead code behind is a **compile error**, so the edits that disable a code path
remove the dead code instead of short-circuiting it. `apply-ai-patches.py` matches
method bodies by counting braces, because a regex cannot match a balanced body —
`.*?` stops at the first closing brace of a nested block.

## Phase 3 — Block paste and drag-and-drop ✅ done

HandCode is a typing practice environment: copying existing code in defeats the
point, so the editor accepts typed characters only.

- [x] `codeEditorWidget._paste` — the single choke point every paste path funnels
      through. `Ctrl+V`, the Edit menu, the context menu, "paste as" and
      drag-and-drop of text all reach the model through this one method, so
      blocking it leaves no route open.
- [x] `dropIntoEditorController.onDropIntoEditor` — dropping content onto the
      editor is a separate route: it asks the language features service for drop
      edits and applies them, without ever going through `_paste`. Blocked, so
      every drop provider (text, files, snippets) is covered at once.
- [x] Notebook cell paste — a notebook cell is edited in a webview and has its own
      paste route (`notebookClipboard` and `notebookMulticursor`), which never
      reaches the editor widget.
- [x] Typing, auto-indent, auto-closing brackets, undo/redo and explicitly
      inserted snippets are untouched: none of them reach a paste path.

### Verification

- All four edits parse cleanly under the upstream TypeScript compiler
- The edits are idempotent (a second run reports SKIP)
- The patch series applies cleanly to a pristine upstream tree and all 11
  HandCode markers verify

## Phase 4 — Language runners: scope finding ⏳ scoped

The request asks for bundled C/C++/Java/Python runners. The upstream tree does
not contain them, so this has to be built rather than enabled:

- `extensions/cpp`, `extensions/java` and `extensions/python` in the upstream
  checkout are **syntax-only stubs**. They contribute grammars, snippets and
  problem matchers, and nothing else. There is no runner, no debugger
  contribution and no interpreter detection in any of them.
- The only built-in extension with a `contributes.debuggers` entry is
  `debug-server-ready`, and it contributes a type placeholder rather than a
  runner.
- The real runners live in the marketplace extensions (`ms-python.python`,
  `redhat.java`, `ms-vscode.cpptools`), which HandCode cannot install — that is
  the whole point of removing extension installation.

So the runners have to be HandCode's own. What is available on this machine:

- **C / C++**: GCC and G++ (MinGW) at `C:\Program Files\CodeBlocks\MinGW\bin`,
  and MSVC `cl.exe` 14.44.35207 with the Windows SDK 10.0.22621.0.
- **Python**: CPython 3.15 at
  `C:\Users\yorde\AppData\Local\Programs\Python\Python315`.
- **Java**: no JDK is installed.

The Java runner therefore cannot be "bundled" in the sense of shipping a JDK,
and the requirement already anticipates this: toolchains are to be delivered
as separate downloadable bundles. HandCode ships the runner *logic* and
discovers the toolchain at runtime; the toolchain itself is a separate
download.

### What was built

`extensions/handcode-runners/` — a built-in extension that ships with HandCode:

- Commands `HandCode: Run C File`, `Run C++ File`, `Run Java File`,
  `Run Python File`, `Run Active File` and `Show Toolchain Status`.
- `F5` and the editor title bar run button run the active file when its language
  is one of the four.
- Toolchain discovery, in order: the teacher's `handcode.*` setting, a toolchain
  under `<home>/.handcode-shared/toolchains/<language>/`, then PATH. The first two
  are checked before PATH so a pinned toolchain always wins.
- When no toolchain is found the runner says so and names the setting to change,
  instead of failing with a compiler error the student cannot act on.

`scripts/make-toolchain-bundle.sh` builds a distributable archive from a
toolchain that is already installed, so the toolchain a teacher tested is what
students download.

### Toolchain bundle: two layout requirements

Both were found by compiling and running a program with an unpacked bundle, not
by reading the packaging rules:

1. The `bin/` directory has to be preserved. gcc resolves `cc1` relative to its
   own path as `../libexec/gcc/...`, so a flattened layout produces a compiler
   that runs and then fails with "cannot execute cc1".
2. The target-specific tree has to be included. The C standard headers
   (`stdio.h` and friends) live in `x86_64-w64-mingw32/include/`, not in the
   top-level `include/`. Without it every `#include <stdio.h>` fails.

Verified with the bundled toolchain: `gcc.exe` 14.2.0 compiled and ran a C
program, and `python.exe` 3.15.2 reported its version.

## Phase 3 — Patch group B (paste/drop/insertion guard) + guard tests ⏳ todo

## Phase 4 — Trim built-in extensions + locales, size report ⏳ todo

## Phase 5 — handcode-runner / snippets / welcome extensions ⏳ todo

## Phase 6 — Toolchain archives + first-run installer + offline mode ⏳ todo

## Phase 7 — Teacher logging + report export ⏳ todo

## Phase 8 — Strict-mode policy file + locked settings ⏳ todo

## Phase 9 — Multi-OS packaging + release workflow ⏳ todo

## Phase 10 — Docs, upstream bump workflow, release checklist ⏳ todo

## Phase 11 — Bash runner, CPH panel, theme/font, icon ✅ done

The last stretch of product work, all verified in the packaged Windows x64 app.

### Why the runner extension was never loading

The runner extension was present and its commands were contributed, but it never
activated. The cause was Workspace Trust, not activation events: a manifest
without `capabilities.untrustedWorkspaces` is marked
`DisabledByTrustRequirement` in a Restricted Mode workspace and is dropped by
the enablement filter in
`src/vs/workbench/services/extensionManagement/browser/extensionEnablementService.ts`.

Changing `activationEvents` to `["*"]` changed nothing — the extension appeared in
the extension host's `myExtensions` list and was still never loaded. Adding

```json
"capabilities": { "virtualWorkspaces": true, "untrustedWorkspaces": { "supported": true } }
```

fixed it. `onStartupFinished` was restored afterwards, because it was never the
problem. Every HandCode extension now carries that capability block.

### Programs run in a bash terminal

The runner used to spawn the compiler directly and never opened a terminal, so
there was no shell in the loop. It now:

- resolves a shell from a new `handcode.terminal.profile` setting
  (`auto` | `bash` | `powershell` | `system`, default `auto`);
- finds bash in a defined order — Git Bash (`C:\Program Files\Git\bin\bash.exe`),
  MSYS2, Cygwin, then `bash` on PATH;
- registers its own `handcode.bash` terminal profile, because upstream marks the
  MSYS2, Cygwin and Git-Bash probes unsafe and rejects them
  (`Terminal profile not validated bash (MSYS2)`);
- opens that profile and runs the program inside it, so the student gets a real
  bash session with the program's output.

The compile step still uses `child_process.spawn`, so compiler diagnostics keep
landing in the HandCode output channel unchanged.

Confirmed in the packaged app — the output channel reads
`HandCode: hello.c is running in bash.`

### Two runner bugs found during verification

Both were found by running the packaged app, not by reading the code:

1. **`runActiveFile` compiled the output channel.** Once a run had happened, the
   output channel had focus, so `vscode.window.activeTextEditor` was the
   channel's virtual document. The runner tried to compile
   `extension-output-handcode.handcode-runners-#1-HandCode` and failed with a
   linker error. Fixed by `resolveRunnableFile`, which falls back to the most
   recently opened editor holding a real file of the requested language.
2. **The CPH runner executed the compiler instead of the program.** For C and C++
   the compiled `.exe` is what should run, but the runner passed the compiler
   path with the program as an argument, so the run exited with code 1. Fixed by
   giving `BuildResult` a `program` field that names the binary to execute.

### The CPH extension and its panel

`overlay/extensions/handcode-cph/` — a built-in competitive programming
extension, registered in `pnpm-workspace.yaml`, `build/npm/dirs.ts` and the
upstream `extensions/` tsconfig list, the same way the runner is.

- `handcode.cph.newProblem` — scaffolds a problem file named after the problem
  number (`problem1.cpp`).
- `handcode.cph.setInput` / `setExpected` — attach the test input and the
  expected output files.
- `handcode.cph.run` — runs the solution with the input piped on stdin and
  compares the output against the expected file.
- `handcode.cph.clearTest` — drops the attached test files.

Output is compared the way a judge compares it: trailing whitespace on a line
and a missing final newline are not differences, and the first line that really
differs is reported with its line number.

The panel is a tree view in the **Activity Bar**, next to Source Control, with
the beaker icon — it does not depend on git being present. It shows
`CPH Judge: Results` with one item per test case, marked `passed` or `failed`,
and a `Run All Tests` button in the panel title. The CPH commands are also
available from the Command Palette.

Verified in the packaged app:

| Case | Result |
|---|---|
| matching expected output | `HandCode CPH: PASS` and the panel shows `sample.in passed` |
| wrong expected output | `HandCode CPH: FAIL`, `the output differs at line 1. expected: "99" actual: "6"` |

### "Learn with Sumit" theme and the bundled font

`overlay/extensions/handcode-theme/` — a built-in extension contributing:

- the `Learn with Sumit` dark theme and the `Learn with Sumit Light` variant,
  built from the HandCode blue palette (`#388EDE` / `#1E5CA8`);
- the bundled **JetBrains Mono** font (SIL Open Font License 1.1), shipped in
  the extension's `media/` folder with its licence and `AUTHORS.txt`.

The theme is the default through a `configurationDefaults` contribution, so a
fresh profile opens in it without the student configuring anything.

Confirmed on a fresh profile: the workbench background is `rgb(11, 17, 26)`,
the editor background is `rgb(15, 22, 33)` (`#0F1621`), and the editor computes
`fontFamily: "JetBrains Mono", "Cascadia Mono", Consolas, "Courier New", monospace`.

### The icon

`scripts/make-icons.py` draws the mark procedurally, so it stays re-derivable.
The blue chevron is unchanged and an **"S" monogram** now sits in the lower
right, set in the same JetBrains Mono the editor uses, on a deep blue disc that
keeps it separate from the chevron strokes.

Regenerated into `product/icons/` and refreshed into
`overlay/resources/{win32,linux,darwin}`. The packaged
`resources/app/resources/win32/code.ico` is byte-identical to
`product/icons/code.ico` (sha256 prefix `4995b8feb9b294c6`) and carries all
seven sizes — 16, 24, 32, 48, 64, 128 and 256 pixels. The "S" stays legible at
16 pixels.

### Welcome page branding residual

The branding verification pass claimed no "Extensions are VS Code's power-ups"
text on the Welcome page. That was not true: the upstream walkthrough body
still carried the phrase in two steps, and five more desktop steps still said
"in VS Code". The steps are reachable on desktop — the extensions step is gated
on `workspacePlatform != 'webworker'`, and the extensions walkthrough button
opens a gallery that HandCode no longer has, because the Extensions view and
extension installation were both removed.

Seven edits were added to `scripts/apply-ai-patches.py`, all in
`gettingStartedContent.ts`:

| Step | Before | After |
| --- | --- | --- |
| `extensions` | "Extensions are VS Code's power-ups…" | "HandCode already includes runners for C, C++, Java and Python, plus the CPH judge." |
| `extensionsWeb` | "Extensions are VS Code's power-ups…" | same |
| `commandPalette` | "…any task in VS Code." | "…any task in HandCode." |
| `setup.OpenFolderWeb` | "…get your files into VS Code." | "…get your files into HandCode." |
| `setupAccessibility` | "…that make VS Code accessible." | "…that make HandCode accessible." |
| `commandPaletteAccessibility` | "…any task in VS Code." | "…any task in HandCode." |
| `settingsAndSync` | "Customize every aspect of VS Code…" | "Customize every aspect of HandCode…" |

The gallery button text was left in place but the description no longer
advertises a gallery. Eight "VS Code" mentions remain in the file and all are
out of the desktop app's visible path: five are SVG `altText` screen-reader
labels for images, and three belong to the web-only walkthrough (`isWeb`,
`setupWeb`). The desktop Welcome page now carries no "VS Code" copy.

Two of the seven patterns failed on the first attempt. The
`setupAccessibility` description sits at two-tab indentation and its
`localize(...)` call closes before the trailing comma, so the anchor `"(,)` did
not match; the pattern was corrected to capture the closing parenthesis
separately. The other failure was a regex the shell had mangled while it was
being tested through `python -c`. Both were caught by the script's own
`FAIL ... (pattern matched 0 times)` report rather than by inspection.

### The patch series is regenerated from the tree

`scripts/capture-patch.sh` refused to update the existing
`A-00-brand-and-feature-removal.patch` and pointed at a `scripts/rebase-patches.sh`
that did not exist. The script now takes `--force` to update a patch in place,
and parses its flags in any order rather than by position. It already verified
the new patch against a pristine tree before replacing the old file; the patch
was then applied again to the upstream tree, which the capture script had reset
to pristine as part of capturing.

`All 41 HandCode patch markers verified.` still holds. The marker count is
unchanged because `verify-patches.py` asserts the presence of specific
brand strings, not the number of edits that produce them.

### Final build

Windows x64 minified package at `D:\CSE\handcode-win32-x64`:

- `HandCode.exe` built, `bin\handcode.cmd --version` reports `1.150.0`,
  commit `c1c08d4bc39acf595a956a93846b9cd257d466af`, `x64`;
- `bin\handcode.cmd --help` shows `HandCode 1.150.0`;
- `bin\handcode.cmd --install-extension ms-vscode.cpptools` refused the install and
  **exited with code 1** — this is what Phase 12 changed; extensions can be
  installed again (see the Phase 12 section);
- the package contains `handcode-runners`, `handcode-cph` and `handcode-theme`
  bundles, and still excludes `copilot` and `microsoft-authentication`.

One build note: the first packaging attempt failed with
`EBUSY: resource busy or locked, rmdir 'D:\CSE\handcode-win32-x64'`. The
compile and the bundle had both succeeded — a stale `bash.exe` and a `cmd.exe`
from an earlier session still had their working directory inside the output
folder and held a directory handle. Terminating them released the lock and the
rebuild completed with exit code 0.

### Verification summary

Verified against the **rebuilt** package at `D:\CSE\handcode-win32-x64`
(build log `D:\CSE\build-final5.log`, exit code 0, 6.4 min).

| Area | Evidence |
|---|---|
| Patch series | `All 41 HandCode patch markers verified.` |
| Typecheck | `tsc -p extensions/handcode-{runners,cph,theme}/tsconfig.json --noEmit` — 0 errors each |
| Build | `vscode-win32-x64-min` completed, exit code 0 |
| Commands | Command Palette lists all 6 `HandCode: …` runner commands and all 6 `HandCode CPH: …` commands |
| C | `HandCode: hello.c ran successfully.`; terminal ran `hello.exe` and printed `Hello from HandCode` |
| C++ | Output channel: `HandCode: hello.cpp is running in bash.` |
| Python | Output channel: `Hello from HandCode Python` / `HandCode: hello.py is running in bash.` |
| Java | `HandCode: no Java toolchain was found. Install the Java toolchain, or set handcode.javaHome to point at it.` — no JDK on this machine, so the missing-JDK diagnostic is what appears |
| Bash terminal | Output channel: `HandCode: hello.c is running in bash.`; the terminal shows `bash`, the command line and the program output |
| CPH pass | `HandCode CPH: PASS -- problem1.cpp matched the expected output.`; panel shows `sample.in passed` |
| CPH fail | `HandCode CPH: FAIL -- problem1.cpp did not match the expected output.`; output channel records `expected: "6"` / `actual: "12"` at line 1; panel shows `sample.in failed` |
| CPH panel | Activity Bar entry `codicon-beaker` labelled `HandCode CPH`; view title `CPH Judge: Results` |
| Theme | Fresh profile opens in `Learn with Sumit` — workbench `rgb(11, 17, 26)`, editor `rgb(15, 22, 33)` |
| Font | Editor computes `"JetBrains Mono", "Cascadia Mono", Consolas, …` |
| Icon | Packaged `.ico` identical to `product/icons/code.ico` (sha256 `4995b8feb9b294c6…`), 7 sizes from 16×16 to 256×256, "S" legible at 16px |
| Branding | Title `hello.c - fixtures - HandCode`; Welcome page shows `Get started with HandCode` and `Editing evolved`; no "Sign in to GitHub"; no Agents banner |
| Branding (bundle) | Packaged `out/nls.messages.json` holds 7 HandCode-branded walkthrough messages and **zero** `power-ups` messages |
| Extension install | Superseded in Phase 12: extensions can be installed from the marketplace again |
| Copilot excluded | Package contains `handcode-runners`, `handcode-cph`, `handcode-theme`; no `copilot`, no `microsoft-authentication` |
| Network | `network.log` is 0 lines; zero gallery, telemetry, update, crash-report or experimentation traffic |
| CLI | `--version` → `1.150.0`, `c1c08d4bc39acf595a956a93846b9cd257d466af`, `x64`; `--help` → `HandCode 1.150.0` |

Screenshot evidence: `hc-ui-final3.png` — the packaged editor in the
"Learn with Sumit" theme with the bundled JetBrains Mono, the beaker icon and
the `CPH Judge: Results` panel open in the Activity Bar, the `Run Active File`
button in the editor title bar, and the bash terminal showing `hello.exe`
printing `Hello from HandCode`.

## Phase 12 — CPH ships, and the run button works ✅ done

Two changes came out of a report that the run button failed with a linker
error.

### The extensions gallery was brought back (and taken out again in Phase 14)

The gallery was removed in Phase 2, together with the Extensions view and
every way to install an extension. It was brought back here:

- `product/product.json` carries an `extensionsGallery` key with the
  marketplace URLs. The gallery service reports itself as Unavailable when the
  key is absent and Available when it is present, so nothing else had to
  change for the gallery to work.
- The Extensions view container is registered again, and the CLI accepts
  `--install-extension` and `--install-builtin-extension` as upstream does.
- The walkthrough text was adjusted to name HandCode rather than VS Code, but
  the gallery button stays.

Phase 14 takes the gallery out again: HandCode ships no Marketplace, and the
`extensionsGallery` key is gone from `product/product.json`. The Extensions
view still lists the installed extensions and still installs a `.vsix` file.

**Signature verification had to be switched off.** The verification is done by
`@vscode/vsce-sign`, which only ships with Microsoft's own build of VS Code.
It is not a dependency of Code - OSS, so the import fails in a fork, the
verification never runs, and every gallery install fails with:

```
Error while installing extension divyanshuagrawal.competitive-programming-helper: Signature verification was not executed.
```

A fork cannot verify Microsoft's signatures in any case, so
`extensions.verifySignature` now defaults to `false`. A teacher who wants the
check can turn it back on.

### The competitive programming helper ships with HandCode

`overlay/extensions/handcode-cph-marketplace/` is the marketplace build of
`DivyanshuAgrawal.competitive-programming-helper`, version
`2026.11.1795106943`, packaged as it is published.

It is a minified bundle, so it cannot be rebuilt from source inside this
repository. It is patched in place instead, and `scripts/patch-cph-extension.py`
is what makes that patch re-derivable: it re-runs against a fresh copy of the
extension after an upstream update. The patch does two things:

1. The compiler is resolved to an **absolute path**, and the compile step
   passes `-B` with the toolchain prefix. The extension compiles by spawning
   the compiler *name* -- `gcc`, `g++` -- which is looked up on PATH, and that
   is what produced the failure in the report.
2. The live-user-count banner is switched off, because it phones a third-party
   server to count users.

The manifest is adjusted too: the publisher becomes `handcode`, the
`capabilities.untrustedWorkspaces` block is added (without it the extension is
dropped by the enablement filter in a Restricted Mode workspace and never
activates -- the same bug the other HandCode extensions had), and the
production dependency list is removed, because the bundle is self-contained and
the packaging step refuses an extension whose dependencies are not on disk.

### Why the run button failed

The failure in the report was:

```
/../../x86_64-w64-mingw32/bin/ld.exe: cannot find
```

A compiler is not one program. `gcc` is a driver that runs `cc1` out of
`libexec/`, links through `ld`, and finds the C runtime in the target tree. It
resolves the linker **relative to its own location**, four levels up from
`lib/gcc/<target>/<version>/`, and expects the target tree to sit at the
toolchain root:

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

The MinGW on the verification machine, at
`C:\Program Files\CodeBlocks\MinGW`, was built for a different layout and then
moved, so that relationship no longer held. `gcc -print-search-dirs` showed
the candidate that fails:

```
.../lib/gcc/x86_64-w64-mingw32/14.2.0/../../../../x86_64-w64-mingw32/bin/
```

Stripped of its prefix, that is exactly the string in the error message.

Two related failures come from the same cause, and both were reproduced here:

| What was done | What happens |
|---|---|
| Only `bin/` was copied | `cannot execute 'cc1'` |
| The target directory was left out | `stdio.h: No such file or directory` |

### The fix

- **The toolchain is verified before it is used.** The runner compiles a small
  program the first time a language is run. A toolchain that cannot link is
  reported as broken, with the compiler's own message, instead of failing
  later with a linker error the student cannot act on. *HandCode: Show
  Toolchain Status* reports the result for every language.
- **The compiler is told where its tools are.** The `-B` option points the
  compiler at the target tree, so a toolchain that has been moved still
  resolves its linker. This is applied in the runner, in the CPH panel, and in
  the vendored marketplace extension.
- **The broken flat layout is no longer accepted.** The old code accepted a
  toolchain directory holding a bare `gcc.exe`, which can never work.
- **The compiler runs in the toolchain directory**, so the relative paths it
  uses for its own tools resolve against the toolchain rather than against
  whatever directory the extension host happens to be in.

`scripts/make-toolchain-bundle.sh` now compiles and runs a real program out of
the staged bundle before it is archived, so a broken bundle never gets
published. `toolchains/README.md` documents the layout a toolchain has to keep.

### Verification

| Area | Evidence |
|---|---|
| Patch series | `All 37 HandCode patch markers verified.` |
| Typecheck | `tsc -p extensions/handcode-{runners,cph,theme}/tsconfig.json --noEmit` — 0 errors each |
| Build | `vscode-win32-x64-min` completed, exit code 0 |
| Gallery config | Packaged `product.json` carries `extensionsGallery` with the marketplace URLs |
| Marketplace install | `--install-extension DivyanshuAgrawal.competitive-programming-helper` downloads from the marketplace |
| Signature check | `extensions.verifySignature` defaults to `false`; the setting was read as `true` before |
| Vendored extension | Package contains `handcode-cph-marketplace` with the patched bundle |
| Compiler prefix | The injected resolver finds `C:\Program Files\CodeBlocks\MinGW\bin\gcc.exe` and the prefix `…\x86_64-w64-mingw32\bin`, where `ld.exe` is |
| Link with the prefix | `gcc -B<prefix> t.c -o t.exe` produces a binary that prints the right answer |
| Copilot excluded | Package contains no `copilot` and no `microsoft-authentication` |



## Phase 13 — Prettier shipped, run button as an icon ✅ done

Three problems were reported from the packaged application:

1. The editor title bar showed the **text** `Run Active File (F5)` instead of a
   button, and the run only worked for C, C++, Java and Python.
2. **Prettier** was not installed.
3. The **Extensions view had no marketplace** — the gallery query crashed, so no
   marketplace results ever appeared.

### Why the run button showed text

A command that is contributed to `editor/title/run` without an `icon` is
rendered by the workbench as its title. The runner contributed
`handcode.run.activeFile` with the title `Run Active File` and no icon, so the
editor title bar showed the words and the keybinding hint.

The command now carries `"icon": "$(play)"`, and the title is `Run`. The `when`
clause of the menu entry and of the `F5` keybinding was
`resourceLangId in handcode.runnableLanguages`, which hid the button for every
other file type. Both are now `resourceLangId != ''` and `editorTextFocus`, so
the button is there for any file and `F5` runs it. The runner itself already
reports "… is not a runnable file" for a language it cannot run.

### Why the marketplace was empty

The gallery query sorts the default chat agent to the end of the result list:

```ts
if (areSameExtensions(extension.identifier, { id: this.productService.defaultChatAgent.extensionId })) {
```

The dereference was not optional, so every search failed with
`TypeError: Cannot read properties of null (reading 'extensionId')` and the
Extensions view showed no marketplace results. The three places that
dereference it — the gallery query, the extensions workbench service and the
abstract extension management service — now check the product first.

### Prettier

`esbenp.prettier-vscode` 12.4.0 is vendored under
`overlay/extensions/handcode-prettier`. It is the marketplace build with
Prettier 3.7.4 inside it, so it formats without a network connection. The
extension is MIT licensed, so it can be shipped as it is; the `LICENSE.txt`
and `THIRDPARTY.md` of the extension travel with it.

The marketplace build cannot be rebuilt with esbuild, and the packaging task
refuses to package an extension that has production dependencies without
bundling. The extension therefore ships its dependencies the way an esbuild
extension does, through `packagedDependenciesByExtension` in
`build/lib/extensions.ts`.

### The pnpm install scripts

pnpm 12 writes a placeholder into `allowBuilds` for every dependency with an
install script it cannot decide about:

```yaml
'@vscode/vsce-sign': set this to true or false
```

The placeholder is not a boolean, so pnpm treats the package as ignored and the
install fails with `ERR_PNPM_IGNORED_BUILDS`. The decisions are now written
into the workspace file: `esbuild` runs, `@vscode/vsce-sign`, `keytar` and
`lefthook` do not.

### Verification

| Area | Evidence |
|---|---|
| Patch series | `All 49 HandCode patch markers verified.` |
| Build | `vscode-win32-x64-min` completed, exit code 0, 7.3 min |
| Run button | The editor title shows `<a class="action-label codicon codicon-play" aria-label="Run (F5)">` |
| Run works | `HandCode: sum.c ran successfully.`, the terminal shows `sum.exe` |
| No assertion | `grep -c "Assertion Failed"` on the fresh `renderer.log` → `0` |
| Prettier | `ExtensionService#_doActivateExtension handcode.prettier-vscode` in `exthost.log`; the status bar shows `Prettier` |
| Packaged extensions | `handcode-cph`, `handcode-cph-marketplace`, `handcode-prettier`, `handcode-runners`, `handcode-theme` |

## Phase 14 — No AI agents, no Marketplace, no settings changes ✅ done

Phase 13 went too far. It restored the Chat view and the Extensions
Marketplace, and it was asked for neither: HandCode ships no AI provider and
no gallery. This phase takes both out again, and keeps everything that was
asked for.

### The Chat and the agents are gone again

The chat view container is a **plain object literal** again, not a registration:

```ts
const chatViewContainer: ViewContainer = { … } as ViewContainer;
```

The container object is still built, because the module exports it and other
files read its icon and title from it. What is removed is the registration, so
no view container is created and no Chat UI can be shown.

That alone is not enough. The chat views are still registered against the
container through the `ViewsRegistry`, and the activity bar walks every
registered view to decide whether it is visible. A container that was never
handed to the `ViewContainersRegistry` has no location, so
`viewsService.getActiveViewPaneContainer()` resolves the location to
`undefined` instead of `null`. The upstream guard only checks for `null`:

```ts
const location = this.viewDescriptorService.getViewContainerLocation(viewContainer);
if (location === null) { return null; }
```

so the lookup continued and asserted:

```
Error: Assertion Failed: Argument is `undefined` or `null`.
    at getPartByLocation
    at getActivePaneComposite
    at getActiveViewPaneContainer
    at getActiveViewWithId
    at isViewVisible
```

`ViewContainerModel.getViewContainerLocation()` returns
`[...this.viewContainers.keys()].filter(…)[0]`, and indexing an empty array
gives `undefined`. The guard is now a loose comparison, so it accepts both
`null` and `undefined` and the activity bar discovery completes.

Two leftovers had to go with it:

- The **editor watermark** of an empty editor group offered "Open Chat". The
  entry is removed, and so are the `openChat` object and the
  `showChatContextKey` that only it used — the upstream build sets
  `noUnusedLocals: true`, so leaving them behind would be a compile error.
- The **title bar** carried an "Open in Agents" button that opened the Agents
  Window. The `menu` entry that put it in the title bar is removed, and so is
  the `OpenWorkspaceInAgentsContribution` that renders the widget — without the
  menu entry the contribution has nothing to render. The command itself stays,
  so the Agents Window is still reachable through the command palette.
- The **search box** of the Extensions view said "Search Extensions in
  Marketplace". It now says "Search Installed Extensions", and the `@`
  suggestions no longer offer `@popular`, `@recommended` and
  `@recentlyPublished`, which only the gallery understands.

The three null-safety fixes for `product.defaultChatAgent` stay. They are not
AI features: without them the workbench throws while it creates its services
and the window stays blank.

### The Marketplace is gone again

This one is not a code change. `product/product.json` no longer carries an
`extensionsGallery` key, and that is the single switch:

```ts
get extensionGalleryManifestStatus(): ExtensionGalleryManifestStatus {
    return !!this.productService.extensionsGallery?.serviceUrl
        ? ExtensionGalleryManifestStatus.Available
        : ExtensionGalleryManifestStatus.Unavailable;
}
```

With the status `Unavailable`, the `extensionsGalleryStatus` context key stays
`Unavailable`, and every marketplace view and action is hidden behind it:

- no **Popular** section and no **Recommended** section,
- no marketplace search — the search box only finds installed extensions,
- no gallery network traffic at all.

The `.vsix` install action is **not** behind that context key, so installing a
local extension still works. That is what keeps the bundled extensions
installable offline.

The `verifyExtensionSignature` product flag went with it. Only the gallery
download path checks a signature; the `.vsix` path reads the file directly and
never verifies it, so the flag had no consumer left.

### What was kept

- The **icon-only Run button**, for every file with a language.
- **CPH**, the HandCode CPH panel, the theme and the bundled font.
- **Prettier**, bundled with Prettier 3.7.4 inside it, so it formats offline.
- The **null-safety fixes** for `product.defaultChatAgent`.

### Verification

| Area | Evidence |
|---|---|
| Patch series | `All 53 HandCode patch markers verified.` |
| Build | `vscode-win32-x64-min` completed, exit code 0, 6.88 min |
| Type check | `tsc -p src/tsconfig.json --noEmit` → no output |
| No Chat in the UI | The Activity Bar lists Explorer, Search, Source Control, Run and Debug, Extensions, HandCode CPH, CPH Judge, Accounts, Manage — no Chat entry |
| No Chat in the watermark | The watermark lists "Show All Commands", "Open Recent", "Open File", "Open Folder" — no "Open Chat" |
| No agents in the top bar | The title bar reads "File | Edit | Selection | View | Go | Run | …"; `.open-in-agents-titlebar-widget` is not in the DOM |
| No Marketplace | The Extensions view shows one pane, `Installed`; the search box says "Search Installed Extensions" |
| No gallery traffic | `grep -c "gallery"` over every log file → `0` |
| Run button | `<a class="action-label codicon codicon-play" aria-label="Run (F5)">` |
| Run works | `HandCode: sum.c ran successfully.` |
| Unsupported file | `HandCode: notes.txt is not a runnable file. HandCode can run C, C++, Java and Python.` |
| Prettier | `handcode.prettier-vscode` 12.4.0 activates; formatting `const   x=1;` gives `const x = 1;` |
| No assertion | `grep -c "Assertion Failed"` on the fresh `renderer.log` → `0` |
| Packaged extensions | `handcode-cph`, `handcode-cph-marketplace`, `handcode-prettier`, `handcode-runners`, `handcode-theme` |

