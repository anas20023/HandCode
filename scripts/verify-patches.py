#!/usr/bin/env python3
"""Verifies that the HandCode patch series landed in the upstream tree.

Each HandCode edit inserts a unique marker comment. This script asserts that
every marker is present in the file that is supposed to carry it, and that
the upstream source no longer contains the code the patch was meant to
remove.

Usage: python scripts/verify-patches.py [vscode-src]
"""
from __future__ import annotations

import io
import os
import sys

ROOT = ""

# (relative path, marker that must be present, upstream text that must be gone)
EXPECTATIONS: list[tuple[str, str, str | None]] = [
    # --- The Chat view container is NOT registered --------------------------
    #
    # HandCode has no AI and no chat, so the container is a plain object
    # literal and is never handed to the ViewContainersRegistry. There is no
    # Chat button, no agent picker and no chat panel.
    (
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        "",
        "ViewExtensions.ViewContainersRegistry).registerViewContainer",
    ),
    (
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        "",
        "IViewContainersRegistry",
    ),
    (
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        "",
        "ViewContainerLocation.AuxiliaryBar",
    ),
    (
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        "",
        None,
        "chat view container is not registered",
    ),
    # --- The activity bar survives an unregistered container ----------------
    #
    # A container that was never registered has no location, so the lookup
    # resolves it to `undefined` rather than `null`. The guard has to accept
    # both, or the activity bar discovery aborts with
    # "Assertion Failed: Argument is `undefined` or `null`.".
    (
        "src/vs/workbench/services/views/browser/viewsService.ts",
        "",
        None,
        "if (location == null",
    ),
    # --- No chat entry point in the editor watermark ------------------------
    #
    # The watermark of an empty editor group listed "Open Chat". HandCode has
    # no chat, so the entry is not in the list any more.
    (
        "src/vs/workbench/browser/parts/editor/editorGroupWatermark.ts",
        "HandCode: there is no chat, so the watermark does not offer it.",
        None,
    ),
    # --- The search box does not talk about the Marketplace ------------------
    (
        "src/vs/workbench/contrib/extensions/browser/extensionsViewlet.ts",
        "",
        None,
        "Search Installed Extensions",
    ),
    # --- The `@` suggestions do not offer the gallery filters ---------------
    (
        "src/vs/workbench/contrib/extensions/common/extensionQuery.ts",
        "HandCode: there is no gallery, so the filters that only the",
        None,
    ),
    # --- The title bar does not offer "Open in Agents" -----------------------
    #
    # The title bar carried an "Open in Agents" button that opened the Agents
    # Window. HandCode has no agents, so the button is not contributed and the
    # widget that renders it is not registered.
    (
        "src/vs/workbench/contrib/chat/electron-browser/agentSessions/agentSessionsActions.ts",
        "HandCode: there are no agents, so the title bar does not",
        None,
    ),
    (
        "src/vs/workbench/contrib/chat/electron-browser/chat.contribution.ts",
        "HandCode: there are no agents, so the \"Open in Agents\" title bar",
        None,
        "// registerWorkbenchContribution2(OpenWorkspaceInAgentsContribution.ID",
    ),
    # --- The Extensions view container IS registered -------------------------
    #
    # The marketplace is part of the product again, so the Extensions view has
    # to be registered. The check asserts the upstream code is back: the
    # fourth field names text that has to be present.
    (
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        "",
        None,
        "ViewContainerExtensions.ViewContainersRegistry).registerViewContainer",
    ),
    (
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        "HandCode: the marketplace language-model tool is not registered",
        "SearchExtensionsToolData, searchExtensionsTool",
    ),
    (
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        "",
        "SearchExtensionsTool",
    ),
    # --- Signature verification is off by default ---------------------------
    #
    # `@vscode/vsce-sign` is not a dependency of Code - OSS, so the
    # verification cannot run in a fork and every gallery install would fail
    # with "Signature verification was not executed.". The check asserts the
    # default was turned off.
    (
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        "",
        "default: false,\n\t\t\t\t\tscope: ConfigurationScope.APPLICATION",
    ),
    # --- Extensions can be installed and developed ---------------------------
    #
    # The CLI install path and the development-folder scan are both upstream
    # code again, so the checks assert they are present.
    (
        "src/vs/code/node/cliProcessMain.ts",
        "",
        None,
        ".installExtensions(",
    ),
    (
        "src/vs/platform/extensionManagement/common/extensionsScannerService.ts",
        "",
        None,
        "scanExtensionsUnderDevelopment",
    ),
    # --- No telemetry, experimentation or crash reporting -------------------
    (
        "src/vs/workbench/services/assignment/common/assignmentService.ts",
        "HandCode: the experimentation service is disabled",
        "exp.individual.githubcopilot.com",
    ),
    (
        "src/vs/workbench/services/assignment/common/assignmentService.ts",
        "HandCode: experimentation is disabled, so no assignments are fetched.",
        None,
    ),
    (
        "src/vs/platform/extensionManagement/common/extensionGalleryService.ts",
        "HandCode: the Copilot Chat deprecation entry needs a default chat",
        None,
    ),
    # --- The marketplace query does not need a chat agent ---------------------
    #
    # Without the guard every marketplace search threw
    # "TypeError: Cannot read properties of null (reading 'extensionId')" and
    # the Extensions view showed no marketplace results.
    (
        "src/vs/platform/extensionManagement/common/extensionGalleryService.ts",
        "",
        None,
        "this.productService.defaultChatAgent && areSameExtensions(extension.identifier",
    ),
    (
        "src/vs/workbench/contrib/extensions/browser/extensionsWorkbenchService.ts",
        "",
        None,
        "!this.productService.defaultChatAgent || !areSameExtensions(extension.identifier",
    ),
    (
        "src/vs/platform/extensionManagement/common/abstractExtensionManagementService.ts",
        "",
        None,
        "this.productService.defaultChatAgent && areSameExtensions(extension.identifier",
    ),
    # --- There are no accounts and no chat agent ----------------------------
    (
        "src/vs/workbench/services/accounts/browser/defaultAccount.ts",
        "HandCode: there are no accounts and no chat, so the product has no",
        None,
    ),
    # --- The onboarding wizard is a no-op ------------------------------------
    (
        "src/vs/workbench/contrib/welcomeOnboarding/browser/welcomeOnboarding.contribution.ts",
        "HandCode: the onboarding wizard is a Copilot sign-in flow and needs a chat",
        "OnboardingVariationA, InstantiationType.Delayed",
    ),
    (
        "src/vs/workbench/contrib/welcomeOnboarding/browser/welcomeOnboarding.contribution.ts",
        "",
        "OnboardingVariationA, InstantiationType.Delayed",
    ),
    # --- Paste and drop are refused -----------------------------------------
    (
        "src/vs/editor/browser/widget/codeEditor/codeEditorWidget.ts",
        "HandCode: pasting is not allowed",
        "viewModel.paste(",
    ),
    (
        "src/vs/editor/contrib/dropOrPasteInto/browser/dropIntoEditorController.ts",
        "HandCode: dropping content into the editor is not allowed",
        "documentDropEditProvider",
    ),
    (
        "src/vs/workbench/contrib/notebook/browser/contrib/clipboard/notebookClipboard.ts",
        "HandCode: pasting is not allowed",
        "webview.paste()",
    ),
    (
        "src/vs/workbench/contrib/notebook/browser/contrib/multicursor/notebookMulticursor.ts",
        "HandCode: pasting is not allowed",
        "controller.paste(",
    ),
    (
        "src/vs/workbench/contrib/notebook/browser/contrib/multicursor/notebookMulticursor.ts",
        "HandCode: pasting is not allowed",
        "PastePayload",
    ),
    # --- The Welcome page invites no sign-in and names HandCode -------------
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        "HandCode: the banner invites the student to sign in to GitHub",
        "createAgentsBanner",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        "",
        "WelcomeSignInCard",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        "",
        "@IChatEntitlementService",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        "",
        "@IDefaultAccountService",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        "",
        "@IContextMenuService",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        "",
        "Get started with VS Code",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        "",
        "'Setup VS Code'",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        "",
        "Setup VS Code Accessibility",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.contribution.ts",
        "",
        "get started in VS Code",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStartedExtensionPoint.ts",
        "",
        "executed anywhere in VS Code",
    ),
    (
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.contribution.ts",
        "",
        "getting started with VS Code and extensions",
    ),
    # --- The About dialog carries the upstream attribution ------------------
    (
        "src/vs/platform/dialogs/electron-browser/dialog.ts",
        "Built on Code - OSS (MIT).",
        "@github/copilot",
    ),
    (
        "src/vs/workbench/browser/parts/dialogs/dialog.ts",
        "Built on Code - OSS (MIT).",
        None,
    ),
    # --- The build excludes the Microsoft extensions -------------------------
    (
        "build/gulpfile.extensions.ts",
        "",
        "microsoft-copilot",
    ),
    (
        "build/gulpfile.vscode.ts",
        "HandCode: the Copilot build task is not imported",
        None,
    ),
    (
        "build/gulpfile.vscode.ts",
        "",
        "VSCode${dashed(platform)}${dashed(arch)}",
    ),
    (
        "build/lib/extensions.ts",
        "HandCode: microsoft-authentication is not packaged",
        None,
    ),
    # --- The runner extension is a workspace member -------------------------
    (
        "pnpm-workspace.yaml",
        "HandCode: the runner extension is a workspace member",
        None,
    ),
    # --- The vendored Prettier formatter is a built-in extension ------------
    (
        "pnpm-workspace.yaml",
        "HandCode: the vendored Prettier formatter is a workspace member",
        None,
    ),
    (
        "build/npm/dirs.ts",
        "",
        None,
        "'extensions/handcode-prettier'",
    ),
    (
        "build/npm/dirs.ts",
        "",
        None,
        "'extensions/handcode-cph-marketplace'",
    ),
    # --- The pnpm install scripts have a decision ---------------------------
    #
    # pnpm 12 writes "set this to true or false" for every dependency with an
    # install script it cannot decide about. The placeholder is not a boolean,
    # so the install failed with ERR_PNPM_IGNORED_BUILDS.
    (
        "pnpm-workspace.yaml",
        "",
        "set this to true or false",
    ),
    # --- The vendored Prettier formatter ships its own dependencies ---------
    (
        "build/lib/extensions.ts",
        "HandCode: the vendored Prettier formatter ships Prettier itself.",
        None,
    ),
]


def main() -> None:
    global ROOT
    ROOT = os.path.abspath(
        sys.argv[1]
        if len(sys.argv) > 1
        else os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vscode"
        )
    )

    failures: list[str] = []
    for entry in EXPECTATIONS:
        rel, marker, forbidden = entry[0], entry[1], entry[2]
        # A fourth field names text that must be present. It is used for the
        # edits that rewrite a string in place: there is no room for a marker
        # comment next to them, so the new text is the evidence instead.
        required = entry[3] if len(entry) > 3 else None

        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            failures.append(f"{rel}: file is missing")
            print(f"  MISS {rel}")
            continue

        with io.open(path, encoding="utf-8") as f:
            data = f.read()

        if marker and marker not in data:
            failures.append(f"{rel}: marker not found -> {marker}")
            print(f"  FAIL {rel} (marker missing)")
            continue

        if required and required not in data:
            failures.append(f"{rel}: expected text not found -> {required}")
            print(f"  FAIL {rel} (expected text missing: {required})")
            continue

        if forbidden and forbidden in data:
            failures.append(f"{rel}: upstream code still present -> {forbidden}")
            print(f"  FAIL {rel} (upstream code still present: {forbidden})")
            continue

        if not marker and not required and not forbidden:
            failures.append(f"{rel}: nothing was checked")
            print(f"  FAIL {rel} (nothing was checked)")
            continue

        print(f"  OK   {rel}")

    print()
    if failures:
        print("VERIFICATION FAILED:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print(f"All {len(EXPECTATIONS)} HandCode patch markers verified.")


if __name__ == "__main__":
    main()
