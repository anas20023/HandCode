# Changelog

All notable changes to HandCode are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Upstream Code - OSS versions are tracked in the `[upstream]` section of each
release; see `docs/UPDATING_UPSTREAM.md` for the rebase procedure.

## [Unreleased]

### Added
- **Prettier** — the `esbenp.prettier-vscode` marketplace build (version
  `12.4.0`) ships as a built-in extension
  (`overlay/extensions/handcode-prettier/`). It carries Prettier `3.7.4` inside
  it, so it formats without a network connection. The extension is MIT
  licensed and ships with its own `LICENSE.txt` and `THIRDPARTY.md`.
- **Icon-only Run button** — the editor title shows a play icon instead of the
  "Run Active File (F5)" text. The contribution is available for every file
  with a language (`resourceLangId != ''`), not only for the four languages
  the runner can execute.
- **Competitive Programming Helper** — the marketplace build of
  `DivyanshuAgrawal.competitive-programming-helper` (version
  `2026.11.1795106943`) ships as a built-in extension
  (`overlay/extensions/handcode-cph-marketplace/`). It brings the judge panel
  with the run button, the test-case tree and the Codeforces submission
  integration. It is a minified bundle, so it is patched in place rather than
  rebuilt; `scripts/patch-cph-extension.py` re-runs the patch against a fresh
  copy after an upstream update.
- **HandCode CPH** — a built-in competitive programming extension
  (`overlay/extensions/handcode-cph/`). It scaffolds a problem file named after
  the problem number, attaches a test input file and an expected output file,
  runs the solution with the input piped on stdin, and reports a pass or a fail
  with the first line that differs. Output is compared the way a judge compares
  it, so trailing whitespace and a missing final newline are not differences.
- **CPH panel** — a tree view in the Activity Bar, next to Source Control, with
  the beaker icon. It shows `CPH Judge: Results` with one item per test case
  marked `passed` or `failed`, and a `Run All Tests` button in the panel title.
  The panel does not depend on git being present.
- **"Learn with Sumit" theme** — a built-in colour theme extension
  (`overlay/extensions/handcode-theme/`) contributing a dark theme and a light
  variant, built from the HandCode blue palette (`#388EDE` / `#1E5CA8`). It is
  the app default through a `configurationDefaults` contribution, so a fresh
  profile opens in it without any configuration.
- **Bundled coding font** — JetBrains Mono is shipped inside the theme
  extension and set as the editor and terminal font, so HandCode looks the same
  on every machine. JetBrains Mono is licensed under the SIL Open Font License
  1.1; the licence and `AUTHORS.txt` ship alongside the font in
  `overlay/extensions/handcode-theme/media/`.
- **Bash terminal for running programs** — the runner now resolves a shell from
  the new `handcode.terminal.profile` setting (`auto`, `bash`, `powershell` or
  `system`) and runs the program inside a real terminal session. Bash is found
  in a defined order: Git Bash, MSYS2, Cygwin, then `bash` on `PATH`. The
  runner registers its own `handcode.bash` terminal profile, because upstream
  rejects the MSYS2, Cygwin and Git-Bash probes as unsafe.
- **"S" monogram in the app icon** — `scripts/make-icons.py` keeps the blue
  `< />` chevron and adds an "S" monogram in the lower right, set in the same
  JetBrains Mono the editor uses. The mark is still drawn procedurally, so it
  stays re-derivable after an upstream bump.
- Repo skeleton: pinned upstream tag, patch-series tooling, product.json template.
- `scripts/apply-patches.sh` — applies the ordered patch series plus `overlay/`.
- `scripts/clone-upstream.sh` — clones the pinned Code - OSS tag.
- `scripts/capture-patch.sh` — records upstream edits as a patch and resets the tree.
  Takes `--force` to update an existing patch in place, and parses its flags in any
  order rather than by position.
- `scripts/apply-brand-edits.sh` — re-derivable branding edits for upstream rebases.
- `scripts/setup-node.sh` — installs the pinned Node 24.22.3 + pnpm 12.16.0 toolchain.
- `scripts/pnpm.sh` — runs the pinned pnpm with the pinned Node.
- `scripts/build.sh` — clone → patch → install → compile/package pipeline.
- `scripts/make-icons.py` — generates the HandCode icon set procedurally
  (PNG 1024/150/70, multi-size .ico, multi-size .icns).
- `scripts/apply-ai-patches.py` — brace-aware reference implementation of the
  feature-removal edits, used to regenerate the patch after an upstream bump.
- `scripts/verify-patches.py` — asserts every HandCode marker is present and that
  the upstream code each edit removes is gone.
- `scripts/patch-cph-extension.py` — patches the vendored Competitive Programming
  Helper bundle so its compiler is resolved to an absolute path and the
  live-user-count banner is off. Re-runnable against a fresh copy of the
  extension after an upstream update.
- `product/product.json` — HandCode product identity (no Microsoft branding,
  no chat agent, no auto-updating built-in extensions).
- `product/icons/` + `overlay/resources/` — HandCode icons for all three platforms.

### Changed
- Product identity renamed from "Code - OSS" to "HandCode".
- About dialog (native + browser) now shows "Built on Code - OSS (MIT)" and no
  longer lists Copilot runtime versions.
- Pasting into the editor is blocked at `codeEditorWidget._paste`, the single
  method every paste route funnels through.
- Dropping content onto the editor is blocked at
  `dropIntoEditorController.onDropIntoEditor`, which covers every drop provider.
- Pasting into a notebook cell is blocked in both the webview clipboard action
  and the multicursor controller.
- The chat view container is not registered, so there is no Chat button, no
  agent picker and no chat panel. The container object is still built,
  because the module exports it and other files read its icon and title from
  it; only the registration is gone.
- The editor watermark of an empty editor group no longer offers "Open Chat".
  The entry and the context key that only it used are removed.
- The title bar no longer offers an **"Open in Agents"** button. The `menu`
  entry that put it in the title bar is removed, and so is the workbench
  contribution that renders the widget. The command itself stays, so the
  Agents Window is still reachable through the command palette.
- `product/product.json` carries no `extensionsGallery` key, so there is no
  Extensions Marketplace. The Extensions view shows the installed extensions
  and still installs a `.vsix` file, but there is no Popular section, no
  Recommended section and no marketplace search. The search box says "Search
  Installed Extensions", and the `@` suggestions no longer offer the
  gallery-only filters.
- Extensions under development are scanned again, so `--extensionDevelopmentPath`
  loads an extension folder.
- The Extensions view no longer registers the marketplace language-model tool, so
  no AI model can search for extensions.
- `extensions.verifySignature` defaults to `false`. The check is done by
  `@vscode/vsce-sign`, which only ships with Microsoft's own build of VS Code;
  in a fork the import fails, the verification never runs, and every install
  fails with "Signature verification was not executed." Only the gallery
  download path verifies a signature; the `.vsix` path reads the file directly
  and never verifies it.
- The experimentation / A-B assignment service is disabled: the signed-out endpoint
  list is empty and the account-derived endpoint is never returned, so no request
  reaches the GitHub Copilot experimentation endpoints.
- The packaged `package.json` author name is "HandCode" instead of
  "Microsoft Corporation"; Electron copies it into the crashpad annotation, which
  is visible in the Windows task manager and in crash reports.
- The editor walkthrough names HandCode rather than VS Code, and the gallery
  button stays.
- `scripts/env.sh` puts the Windows SDK on `PATH` so the win32 package task can run
  `signtool.exe`; without it the task fails after the application is already built.
- `scripts/apply-input-patches.py` — the reference implementation of the
  paste and drag-and-drop blocks.

### Fixed
- The editor title bar shows a **run button**, not the words "Run Active File
  (F5)". The command contributed to `editor/title/run` had no icon, so the
  workbench rendered its title. It now carries `"icon": "$(play)"` and the
  title is `Run`.
- The run button and `F5` work for **any** file, not only for C, C++, Java and
  Python. Both were gated on `resourceLangId in handcode.runnableLanguages`.
  A file the runner cannot run reports that instead of hiding the button.
- The **gallery query does not crash** when there is no chat agent. The gallery
  query sorted the default chat agent to the end of the result list, and the
  dereference of `product.defaultChatAgent` was not optional. With no chat
  agent in the product every search threw
  "TypeError: Cannot read properties of null (reading 'extensionId')". The
  three places that dereference it now check the product first.
- The **activity bar no longer aborts** with
  "Assertion Failed: Argument is `undefined` or `null`." A view container
  that was never registered has no location, and the lookup resolves it to
  `undefined` rather than `null`; the guard in `viewsService` only checked for
  `null`, so the lookup continued and asserted. The guard now accepts both.
- The **build installs** its dependencies again. pnpm 12 writes
  "set this to true or false" into `allowBuilds` for every dependency with an
  install script it cannot decide about; the placeholder is not a boolean, so
  the install failed with `ERR_PNPM_IGNORED_BUILDS`.
- The **Prettier formatter is packaged**. An extension that has production
  dependencies but is packaged without bundling was refused by the packaging
  task. The vendored Prettier ships its dependencies the way an esbuild
  extension does.
- The Welcome page no longer says "Extensions are VS Code's power-ups". The
  upstream walkthrough body still carried the phrase in two steps, and five more
  desktop steps still said "in VS Code". One of those steps also offered a
  button that opened the extension gallery, which HandCode no longer has. The
  desktop Welcome page now carries no "VS Code" copy. The web-only walkthroughs
  and the SVG screen-reader labels are left as upstream has them.
- The runner extension is no longer disabled by Workspace Trust. It carried no
  `capabilities.untrustedWorkspaces`, so in a Restricted Mode workspace it was
  marked `DisabledByTrustRequirement` and never activated — which is why its
  commands were missing. `activationEvents` was never the cause; changing it to
  `["*"]` made no difference.
- `HandCode: Run Active File` no longer compiles the output channel. Once a run
  had happened the channel had focus, so the active editor was the channel's
  virtual document and the runner tried to compile it. The runner now falls
  back to the most recently opened editor holding a real file of the requested
  language.
- The CPH runner now executes the compiled program instead of the compiler. For
  C and C++ the run passed the compiler path with the program as an argument, so
  every C and C++ test exited with code 1.
- The patch series is shipped as a single `patches/A-00-brand-and-feature-removal.patch`.
  The branding edits and the feature-removal edits touched the same files, and two
  separate patches with overlapping context could not both be applied in order.
- The patch script is idempotent: every edit carries a marker comment, so re-running
  it against an already-patched tree reports SKIP instead of duplicating code.
- The feature-removal edits remove dead code instead of short-circuiting with an
  early `return`, because the upstream build sets `allowUnreachableCode: false`.

### Fixed
- **The run button failed with `/../../x86_64-w64-mingw32/bin/ld.exe: cannot
  find`.** A compiler is not one program: `gcc` is a driver that runs `cc1` out
  of `libexec/`, links through `ld`, and finds the C runtime in the target
  tree. It resolves the linker *relative to its own location*, four levels up
  from `lib/gcc/<target>/<version>/`, and expects the target tree to sit at the
  toolchain root. A MinGW that was built for one layout and then moved loses
  that relationship. The compiler is now told where its tools are with `-B`, so
  it keeps working wherever it is installed.
- **A broken toolchain is reported instead of failing later.** The runner
  compiles a small program the first time a language is used. A toolchain that
  cannot link is reported as broken, with the compiler's own message, rather
  than failing later with a linker error the student cannot act on. *HandCode:
  Show Toolchain Status* reports the result for every language.
- **A toolchain that cannot work is no longer accepted.** The runner used to
  take a directory holding a bare `gcc.exe`, which can never work: the compiler
  has no `libexec` next to it and fails with `cannot execute 'cc1'`. Only the
  `bin` layout is accepted now.
- **The compiler runs in the toolchain directory**, so the relative paths it
  uses for its own tools resolve against the toolchain rather than against
  whatever directory the extension host happens to be in.
- **`scripts/make-toolchain-bundle.sh` verifies the bundle it builds.** It
  compiles and runs a real program out of the staged directory before the
  archive is written, so a broken bundle never gets published.

### Notes
- The Windows x64 package was rebuilt after the Welcome page branding edits and
  re-verified: `D:\CSE\handcode-win32-x64`, build log `D:\CSE\build-final5.log`,
  exit code 0. The packaged `out/nls.messages.json` holds the seven HandCode-branded
  walkthrough messages and no `power-ups` message. The CPH panel renders
  `CPH Judge: Results` with `sample.in passed` and `sample.in failed`, the runner
  reports `HandCode: hello.c is running in bash.`, and `network.log` is empty.
- Upstream checkout must be LF-normalised (`git ls-files --eol` → `w/lf`); a CRLF
  working tree makes captured patches fail to apply.
- `node` is aliased to `winpty node.exe` in some Git-Bash setups; the alias is
  dropped in `scripts/env.sh` because winpty needs a real TTY.
- The Windows SDK directory must be on `PATH` in its native Windows form as well:
  Node spawns `signtool.exe` through `CreateProcess`, which does not understand
  POSIX-style `/c/...` paths.
- A stale `bash.exe` or `cmd.exe` whose working directory sits inside
  `handcode-win32-x64` holds a directory handle and makes the packaging step
  fail with `EBUSY: resource busy or locked`. Terminate those processes before
  packaging.
- Changing a built-in extension's `package.json` while the app is running makes
  it report "Extensions have been modified on disk. Please reload the window."
  and the new menus are not picked up until the window is reloaded.
- The patch capture script excludes the binary icon files
  (`resources/{win32,linux,darwin}/code.*`). `git diff` cannot carry a binary
  patch without a full index line, and the icons are re-derivable from
  `scripts/make-icons.py` into `product/icons/` and `overlay/resources/`, so
  they do not belong in the text series.

## [0.1.0] - Unreleased

Initial release. Phases 1-10 of the build plan are tracked in `PROGRESS.md`.

[Unreleased]: https://github.com/HandCode/HandCode/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/HandCode/HandCode/releases/tag/v0.1.0
