#!/usr/bin/env bash
# Re-applies the HandCode branding edits to the upstream tree.
#
# Kept as a script (rather than only existing inside a patch) so that the
# branding edit can be re-derived when the upstream tree is rebased: run this
# against the new upstream, then capture a fresh patch.
#
# Usage: scripts/apply-brand-edits.sh [vscode-src]
set -euo pipefail

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
REPO_ROOT="$( cd "${SCRIPT_DIR}/.." && pwd )"

# shellcheck source=../version.sh
source "${REPO_ROOT}/version.sh"

VSCODE_SRC="${1:-${REPO_ROOT}/../vscode}"

cd "${VSCODE_SRC}"

python - "${VSCODE_SRC}" <<'PYEOF'
import io, re, sys

root = sys.argv[1]

# User-visible branding strings. Each entry: (relative path, regex, replacement).
EDITS = [
    # Extensions view: reload notices.
    ("src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
     r"Please reload Visual Studio Code to enable them\.",
     "Please reload !!APP_NAME!! to enable them."),
    ("src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
     r"Please reload Visual Studio Code to enable it\.",
     "Please reload !!APP_NAME!! to enable it."),
    ("src/vs/workbench/contrib/extensions/browser/extensionsActions.ts",
     r"Please reload Visual Studio Code to complete the uninstallation",
     "Please reload !!APP_NAME!! to complete the uninstallation"),
    ("src/vs/workbench/contrib/extensions/browser/extensionsWorkbenchService.ts",
     r"This extension is bundled with Visual Studio Code\.",
     "This extension is bundled with !!APP_NAME!!."),
    # Extension management service doc comment.
    ("src/vs/platform/extensionManagement/common/extensionManagement.ts",
     r"Service to interact with the Visual Studio Code Marketplace to get extensions\.",
     "Service to interact with the !!APP_NAME!! extension gallery to get extensions."),
    # Server CLI message.
    ("src/vs/server/node/server.cli.ts",
     r"Command is only available in WSL or inside a Visual Studio Code terminal\.",
     "Command is only available in WSL or inside a !!APP_NAME!! terminal."),
    # Onboarding overlay aria-label.
    ("src/vs/workbench/contrib/welcomeOnboarding/browser/onboardingVariationA.ts",
     r'"Welcome to Visual Studio Code"',
     '"Welcome to !!APP_NAME!!"'),
    # Issue reporter fallbacks for product.nameLong.
    ("src/vs/workbench/contrib/issue/browser/issueReporterOverlay.ts",
     r"localize\('vscode', \"Visual Studio Code\"\)",
     "localize('vscode', \"!!APP_NAME!!\")"),
    ("src/vs/workbench/contrib/issue/browser/baseIssueReporterService.ts",
     r"localize\('vscode', \"Visual Studio Code\"\)",
     "localize('vscode', \"!!APP_NAME!!\")"),
    # Sessions / remote agent host incompatibility messages.
    ("src/vs/workbench/contrib/sessions/browser/parts/sessionRemoteConnection.ts",
     r"is incompatible with this version of Visual Studio Code\.",
     "is incompatible with this version of !!APP_NAME!!."),
    ("src/vs/workbench/contrib/sessions/providers/remoteAgentHost/browser/cloudSandboxAgentHostContribution.ts",
     r"This environment is incompatible with this version of Visual Studio Code\.",
     "This environment is incompatible with this version of !!APP_NAME!!."),
    # Packaged app metadata. Electron copies `author.name` into the crashpad
    # annotation (`--annotation=_companyName=`), which is visible in the
    # Windows task manager and in crash reports.
    ("package.json",
     r'"name": "Microsoft Corporation"',
     '"name": "!!APP_NAME!!"'),
    # The "Thanks!" page of the editor walkthrough tells the user to browse
    # thousands of extensions in the integrated gallery. The marketplace is
    # part of HandCode again, so the instruction can be followed; the wording
    # is adjusted to name the built-in runners as well.
    ("src/vs/workbench/contrib/welcomeWalkthrough/browser/editor/vs_code_editor_walkthrough.ts",
     r"you will have touched on some of the editing features in Visual Studio Code\.  But don't stop now",
     "you will have touched on some of the editing features in !!APP_NAME!!.  But don't stop now"),
    ("src/vs/workbench/contrib/welcomeWalkthrough/browser/editor/vs_code_editor_walkthrough.ts",
     r"Visual Studio Code comes with the powerful IntelliSense for JavaScript and TypeScript pre-installed\.",
     "!!APP_NAME!! comes with the powerful IntelliSense for JavaScript and TypeScript pre-installed."),
    ("src/vs/workbench/contrib/welcomeWalkthrough/browser/editor/vs_code_editor_walkthrough.ts",
     r"- Browse thousands of extensions in our integrated gallery by pressing kb\(workbench\.view\.extensions\)\. The \[documentation\]\(https://code\.visualstudio\.com/docs/editor/extension-gallery\) will show you how to see the most popular extensions, disable installed ones and more\.",
     "- Browse thousands of extensions in our integrated gallery by pressing kb\\(workbench\\.view\\.extensions\\). The built-in C/C++, Java and Python runners are configured for you, so you can run a program without leaving the editor."),
]

for rel, pattern, repl in EDITS:
    path = f"{root}/{rel}"
    with io.open(path, encoding="utf-8") as f:
        data = f.read()
    new, n = re.subn(pattern, repl, data)
    if n == 0:
        print(f"WARN  no match: {rel} :: {pattern[:50]}")
        continue
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print(f"OK    {rel} ({n})")

# --- About dialog: add Code - OSS attribution, drop Copilot version lines ----
about = f"{root}/src/vs/platform/dialogs/electron-browser/dialog.ts"
with io.open(about, encoding="utf-8") as f:
    d = f.read()

# The attribution line is the marker for this edit: if it is already there the
# dialog has been branded before and the block is skipped.
if "Built on Code - OSS (MIT)." in d:
    print("SKIP  src/vs/platform/dialogs/electron-browser/dialog.ts (about)")
    about_done = True
else:
    about_done = False

d, n = re.subn(r"Electron, Chromium, Node\.js, V8 and Copilot are product names",
               "Electron, Chromium, Node.js and V8 are product names", d)
assert n in (0, 1), f"about comment: {n}"
if n == 0:
    print("SKIP  about dialog already branded")

if not about_done:
    old_fmt = ('"Version: {0}\\nCommit: {1}\\nDate: {2}\\nElectron: {3}\\nElectronBuildId: {4}'
               '\\nChromium: {5}\\nNode.js: {6}\\nV8: {7}\\n@github/copilot: {8}'
               '\\n@microsoft/copilot-sdk: {9}\\nOS: {10}",')
    new_fmt = ('"Version: {0}\\nCommit: {1}\\nDate: {2}\\nElectron: {3}\\nElectronBuildId: {4}'
               '\\nChromium: {5}\\nNode.js: {6}\\nV8: {7}\\nOS: {8}\\n\\n'
               'Built on Code - OSS (MIT).\\nhttps://github.com/microsoft/vscode",')
    assert d.count(old_fmt) == 1, "about format string"
    d = d.replace(old_fmt, new_fmt)

    d, n = re.subn(r"[ \t]*copilotRuntimeVersion,\n[ \t]*copilotSdkVersion,\n", "", d)
    assert n == 1, f"about copilot args: {n}"

    start = d.index("function formatCopilotVersion(")
    d = d[:start] + d[d.index("\n}\n", start) + len("\n}\n"):]

    d, n = re.subn(r"[ \t]*const copilotRuntimeVersion = formatCopilotVersion\([^\n]*\n"
                   r"[ \t]*const copilotSdkVersion = formatCopilotVersion\([^\n]*\n", "", d)
    assert n == 1, f"about copilot locals: {n}"

    with io.open(about, "w", encoding="utf-8", newline="") as f:
        f.write(d)
    print("OK    src/vs/platform/dialogs/electron-browser/dialog.ts (about)")

# --- Browser About dialog: same attribution ---------------------------------
babout = f"{root}/src/vs/workbench/browser/parts/dialogs/dialog.ts"
with io.open(babout, encoding="utf-8") as f:
    d = f.read()
if "Built on Code - OSS (MIT)." in d:
    print("SKIP  src/vs/workbench/browser/parts/dialogs/dialog.ts (about)")
else:
    old = '"Version: {0}\\nCommit: {1}\\nDate: {2}\\nBrowser: {3}"'
    new = ('"Version: {0}\\nCommit: {1}\\nDate: {2}\\nBrowser: {3}\\n\\n'
           'Built on Code - OSS (MIT).\\nhttps://github.com/microsoft/vscode"')
    assert d.count(old) == 1, "browser about format"
    with io.open(babout, "w", encoding="utf-8", newline="") as f:
        f.write(d.replace(old, new))
    print("OK    src/vs/workbench/browser/parts/dialogs/dialog.ts (about)")

PYEOF

echo "Brand edits applied to ${VSCODE_SRC}"
