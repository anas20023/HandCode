#!/usr/bin/env python3
"""HandCode patch group B: block paste and drag-and-drop into the editor.

HandCode is a practice environment for typing. Copying existing code in would
defeat the point, so the editor must accept typed characters only.

The block is placed on the editor widget's `_paste` method, which is the single
choke point every paste path funnels through:

* `Ctrl+V` / the Edit menu go through the `Handler.Paste` command
* the context menu goes through the same command
* drag-and-drop of text into the editor is delivered as a paste
* the "paste as" variants (`Ctrl+Shift+V`) are the same command with a mode

Blocking there means there is exactly one place to reason about, and no way
for a paste to reach the model by a route that was missed.

Typing, auto-indent, auto-closing brackets, undo/redo and the explicitly
inserted snippets are untouched: they never reach `_paste`.

Usage: python scripts/apply-input-patches.py [vscode-src]
"""
from __future__ import annotations

import io
import os
import re
import sys

ROOT = ""
FAILURES: list[str] = []

# The replacement for the drop controller. It keeps the exports the rest of
# the workbench imports (the contribution itself, the command id, the context
# key and the configuration key) and drops everything that only existed to
# turn a drop into an edit.
DROPPED_CONTROLLER = """/*------------------------------------------------------------------------------
 *  Copyright (c) Microsoft Corporation. All rights reserved.
 *  Licensed under the MIT License. See License.txt in the project root for license information.
 *------------------------------------------------------------------------------*/

import { IAction } from '../../../../base/common/actions.js';
import { Disposable } from '../../../../base/common/lifecycle.js';
import { localize } from '../../../../nls.js';
import { RawContextKey } from '../../../../platform/contextkey/common/contextkey.js';
import { IInstantiationService } from '../../../../platform/instantiation/common/instantiation.js';
import { ICodeEditor } from '../../../browser/editorBrowser.js';
import { IEditorContribution } from '../../../common/editorCommon.js';

export const dropAsPreferenceConfig = 'editor.dropIntoEditor.preferences';

export const changeDropTypeCommandId = 'editor.changeDropType';

export const dropWidgetVisibleCtx = new RawContextKey<boolean>('dropWidgetVisible', false, localize('dropWidgetVisible', "Whether the drop widget is showing"));

export class DropIntoEditorController extends Disposable implements IEditorContribution {

\tpublic static readonly ID = 'editor.contrib.dropIntoEditorController';

\tpublic static get(editor: ICodeEditor): DropIntoEditorController | null {
\t\treturn editor.getContribution<DropIntoEditorController>(DropIntoEditorController.ID);
\t}

\tpublic static setConfigureDefaultAction(action: IAction) {
\t\tthis._configureDefaultAction = action;
\t}

\t// The drop widget that offered the default action is not created in
\t// HandCode, but the setter is part of the public API and other parts of
\t// the workbench still call it, so the value is kept and read back here.
\tprivate static _configureDefaultAction?: IAction;

\tpublic static getConfigureDefaultAction(): IAction | undefined {
\t\treturn this._configureDefaultAction;
\t}

\tconstructor(
\t\teditor: ICodeEditor,
\t\t@IInstantiationService instantiationService: IInstantiationService,
\t) {
\t\tsuper();

\t\tthis._register(editor.onDropIntoEditor(() => {
\t\t\t// HandCode: dropping content into the editor is not allowed.
\t\t\t// HandCode is a typing practice environment, so content cannot be
\t\t\t// dragged in. Typing, auto-indent, auto-closing and undo/redo are
\t\t\t// not affected: they never reach this handler.
\t\t}));
\t}

\tpublic clearWidgets() { }

\tpublic changeDropType() { }
}
"""


def read(path: str) -> str:
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def write(path: str, data: str) -> None:
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(data)


def patch(rel: str, pattern: str, repl: str, marker: str) -> None:
    """Applies one whitespace-tolerant substitution to a file under ROOT.

    The marker is the idempotency sentinel: when it is already in the file
    the edit is skipped. Several edits can share one marker when they remove
    several things from the same file, in which case the marker only records
    that the removal was started. For those, the edit is skipped only when
    its own pattern is already gone.
    """
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        FAILURES.append(f"missing file: {rel}")
        print(f"  MISS {rel}")
        return

    data = read(path)
    # The edit is already applied when its own pattern is gone, whether or not
    # the marker is in the file: an edit that only removes code leaves no
    # marker behind.
    if not re.search(pattern, data, flags=re.DOTALL):
        print(f"  SKIP {rel} (already applied)")
        return
    already = marker in data

    new, n = re.subn(pattern, repl, data, count=1, flags=re.DOTALL)
    if n != 1:
        if already:
            print(f"  SKIP {rel} (already applied)")
            return
        FAILURES.append(f"{rel}: pattern matched {n} times")
        print(f"  FAIL {rel} (pattern matched {n} times)")
        return

    write(path, new)
    print(f"  OK   {rel}")


def replace_method_body(rel: str, signature: str, new_body: str, marker: str) -> None:
    """Replaces a whole method body, matching braces by counting them.

    A regex cannot match a balanced method body, because `.*?` stops at the
    first closing brace of a nested block. This helper locates the method
    signature, then walks forward counting braces to find the body that
    belongs to it.

    The upstream build runs with `allowUnreachableCode: false`, so a method
    body cannot be left in place after an early `return`: the dead code has to
    be removed.
    """
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        FAILURES.append(f"missing file: {rel}")
        print(f"  MISS {rel}")
        return

    data = read(path)
    if marker in data:
        print(f"  SKIP {rel} (already applied)")
        return

    sig = data.find(signature)
    if sig < 0:
        FAILURES.append(f"{rel}: method signature not found")
        print(f"  FAIL {rel} (method signature not found)")
        return

    open_brace = data.find("{", sig + len(signature) - 1)
    if open_brace < 0:
        FAILURES.append(f"{rel}: opening brace not found")
        print(f"  FAIL {rel} (opening brace not found)")
        return

    depth = 0
    end = -1
    for i in range(open_brace, len(data)):
        if data[i] == "{":
            depth += 1
        elif data[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end < 0:
        FAILURES.append(f"{rel}: could not find end of method body")
        print(f"  FAIL {rel} (could not find end of method body)")
        return

    write(path, data[:open_brace + 1] + new_body + "\n" + data[end:])
    print(f"  OK   {rel}")


def remove_method(rel: str, signature: str, marker: str) -> None:
    """Removes a whole method, matching braces by counting them.

    A regex cannot match a balanced method body, because `.*?` stops at the
    first closing brace of a nested block. This helper locates the method
    signature, walks forward counting braces to find the body that belongs to
    it, and removes the signature and the body together.
    """
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        FAILURES.append(f"missing file: {rel}")
        print(f"  MISS {rel}")
        return

    data = read(path)
    already = marker in data

    sig = data.find(signature)
    if sig < 0:
        if already:
            print(f"  SKIP {rel} (already applied)")
            return
        FAILURES.append(f"{rel}: method signature not found")
        print(f"  FAIL {rel} (method signature not found)")
        return

    # The signature is preceded by its own line, which is removed with it.
    line_start = data.rfind("\n", 0, sig) + 1
    indent = data[line_start:sig]

    open_brace = data.find("{", sig + len(signature) - 1)
    if open_brace < 0:
        FAILURES.append(f"{rel}: opening brace not found")
        print(f"  FAIL {rel} (opening brace not found)")
        return

    depth = 0
    end = -1
    for i in range(open_brace, len(data)):
        if data[i] == "{":
            depth += 1
        elif data[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end < 0:
        FAILURES.append(f"{rel}: could not find end of method body")
        print(f"  FAIL {rel} (could not find end of method body)")
        return

    # The line the method ends on is removed as well, so the class does not
    # keep an empty line where the method used to be.
    line_end = data.find("\n", end)
    if line_end < 0:
        line_end = len(data)

    write(path, data[:line_start] + f"{indent}// {marker}\n" + data[line_end + 1:])
    print(f"  OK   {rel}")


def write_file(rel: str, content: str, marker: str) -> None:
    """Replaces a whole file under ROOT.

    Used where an edit makes most of the original file unreachable, so
    pruning the dead parts one by one would leave a file full of fragments.
    The marker records that the replacement has already happened.
    """
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        FAILURES.append(f"missing file: {rel}")
        print(f"  MISS {rel}")
        return

    data = read(path)
    if marker in data:
        print(f"  SKIP {rel} (already applied)")
        return

    write(path, content)
    print(f"  OK   {rel}")


def main() -> None:
    global ROOT
    ROOT = os.path.abspath(
        sys.argv[1]
        if len(sys.argv) > 1
        else os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vscode"
        )
    )
    print("Applying patch group B to", ROOT)

    # ==================================================================
    # B.1  No paste into the editor
    # ==================================================================

    # `_paste` is the entry point for every paste. Returning early here means
    # the text never reaches the view model, so it cannot be inserted, and it
    # cannot be undone either because nothing was ever applied.
    replace_method_body(
        "src/vs/editor/browser/widget/codeEditor/codeEditorWidget.ts",
        "private _paste(source: string | null | undefined, text: string, pasteOnNewLine: boolean, multicursorText: string[] | null, mode: string | null, isBlock: boolean, clipboardEvent?: ClipboardEvent): void",
        "\n"
        "                // HandCode: pasting is not allowed. HandCode is a typing\n"
        "                // practice environment, so content cannot be copied in.\n"
        "                // Typing, auto-indent, auto-closing and undo/redo are not\n"
        "                // affected: they never reach this method.",
        "HandCode: pasting is not allowed",
    )

    # ==================================================================
    # B.2  No drag-and-drop into the editor
    # ==================================================================

    # Dropping content onto the editor is a separate route to the model: it
    # does not go through `_paste`, it asks the language features service for
    # drop edits and applies them. Blocking it here covers every drop
    # provider (text, files, snippets) in one place.
    # With the drop handler short-circuited, most of the controller is
    # unreachable. Pruning it part by part would leave a file full of
    # fragments, so the file is replaced by one that keeps only the public
    # API the rest of the workbench uses.
    write_file(
        "src/vs/editor/contrib/dropOrPasteInto/browser/dropIntoEditorController.ts",
        DROPPED_CONTROLLER,
        "HandCode: dropping content into the editor is not allowed",
    )

    # ==================================================================
    # B.3  No paste into a notebook cell
    # ==================================================================

    # A notebook cell is edited in a webview, so it has its own paste route
    # that never reaches the editor widget.
    patch(
        "src/vs/workbench/contrib/notebook/browser/contrib/clipboard/notebookClipboard.ts",
        r"PasteAction\?\.addImplementation\(PRIORITY, 'notebook-webview', accessor => \{[ \t]*\n[ \t]*return withWebview\(accessor, webview => webview\.paste\(\)\);",
        "PasteAction?.addImplementation(PRIORITY, 'notebook-webview', accessor => {"
        "        // HandCode: pasting is not allowed.\n"
        "        return false;",
        "HandCode: pasting is not allowed",
    )

    # The multicursor notebook controller pastes through its own command
    # handler rather than the webview paste action.
    patch(
        "src/vs/workbench/contrib/notebook/browser/contrib/multicursor/notebookMulticursor.ts",
        r"(case Handler\.Paste: \{)[ \t]*\n[ \t]*const args = <Partial<PastePayload>>e\.payload;[ \t]*\n[ \t]*controller\.paste\(eventsCollector, args\.text \|\| '', args\.pasteOnNewLine \|\| false, args\.multicursorText \|\| null, e\.source, args\.isBlock \|\| false\);[ \t]*\n[ \t]*break;[ \t]*\n",
        r"\1"
        "                                // HandCode: pasting is not allowed.\n"
        "                                break;\n",
        "HandCode: pasting is not allowed",
    )

    # The payload type is only used by the paste handler that was just
    # removed, so the import goes with it.
    patch(
        "src/vs/workbench/contrib/notebook/browser/contrib/multicursor/notebookMulticursor.ts",
        r"(import \{ ICodeEditor), PastePayload( \} from '" + r"\.\./" * 6 + r"editor/browser/editorBrowser\.js';)",
        r"\1\2",
        "HandCode: the multicursor paste handler is gone",
    )

    print()
    if FAILURES:
        print("FAILED edits:")
        for f in FAILURES:
            print("  -", f)
        sys.exit(1)
    print("Patch group B applied.")


if __name__ == "__main__":
    main()
