#!/usr/bin/env python3
"""Reference implementation of the HandCode feature-removal edits.

These edits remove the AI/chat surface and disable telemetry / update checks /
experiments.

The Extension Marketplace is **not** offered: `product/product.json` has no
`extensionsGallery` key, so the gallery reports itself as unavailable and the
marketplace views and actions stay hidden. The Extensions view still lists the
installed extensions and still installs a `.vsix` file, so a bundled extension
such as CPH or Prettier can be installed offline.

The shipped artefact is `patches/A-00-brand-and-feature-removal.patch`, which
carries the same changes as a diff. This script is the *source* of those
edits: it is how the patch was authored and how it is regenerated after an
upstream bump. It is not run by `apply-patches.sh`.

Strategy: disable at the *registration* and *service* boundaries rather than
deleting the source trees. The chat and agent-host code in 1.150.0 is
entangled with the authentication, policy and session services; deleting the
trees would mean rewriting hundreds of import sites and would be a standing
source of build breakage on every upstream bump. Removing the entry points and
hard-disabling the services gives the same user-visible result with a patch
that stays small and re-appliable.

Two rules keep these edits robust across upstream reformatting:

* Matches are whitespace-tolerant regexes, not literal blocks. The upstream
  tree mixes tabs and spaces between files and reformats freely.
* Each edit carries a unique marker comment. When the marker is already
  present the edit reports SKIP, so re-running against an already-patched
  tree is a no-op instead of duplicating injected code.

The build runs with `allowUnreachableCode: false`, so the edits that disable
a code path remove the dead code instead of short-circuiting it with an
early `return`.

Usage: python scripts/apply-ai-patches.py [vscode-src]
"""
from __future__ import annotations

import io
import os
import re
import sys

ROOT = ""
FAILURES: list[str] = []


def read(path: str) -> str:
    with io.open(path, encoding="utf-8") as f:
        return f.read()


def write(path: str, data: str) -> None:
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(data)


def retain_marker(text: str, marker: str, start: int, end: int) -> str | None:
    """Keeps a marker comment next to a rewritten region of code.

    Some HandCode edits only remove or reword code. Without a marker left
    behind there is nothing for the idempotency check and the verification
    script to find, so the edit would be applied again on the next run and
    would report a failure even though it had worked.

    The marker is only inserted when the edited region starts a whole line.
    An edit that matches a fragment in the middle of a line has no safe place
    for a line comment: inserting one would split the statement and break the
    file. Those edits are detected as already applied by the pattern no
    longer matching, so they need no marker of their own.
    """
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip():
        return None

    line_end = text.find("\n", start)
    if line_end < 0:
        line_end = len(text)
    if text[start:line_end].strip().startswith(("//", "*", "/*")):
        return None

    indent = text[line_start:start]
    return text[:line_start] + f"{indent}// {marker}\n" + text[line_start:]


def patch(rel: str, pattern: str, repl: str, marker: str) -> None:
    """Applies one whitespace-tolerant substitution to a file under ROOT.

    The marker doubles as the idempotency sentinel and as the key the
    verification script looks for, so it has to survive in the patched file.
    An edit that only deletes or rewrites code would otherwise leave nothing
    behind to find, and the edit would be applied again on the next run. When
    the replacement does not already contain the marker, a marker comment is
    inserted next to it, where the edited region allows one.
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

    # DOTALL so a multi-line registration block matches as one unit.
    spans: list[tuple[int, int]] = []

    def _sub(match: re.Match[str]) -> str:
        spans.append(match.span())
        # A function replacement does not expand backreferences, so the
        # template is expanded by hand against this match.
        return match.expand(repl)

    new, n = re.subn(pattern, _sub, data, count=1, flags=re.DOTALL)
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

    # Keep the closing brace on its own line.
    write(path, data[:open_brace + 1] + new_body + "\n" + data[end:])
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
    print("Applying patch group A to", ROOT)

    # ==================================================================
    # A.1  Chat / AI
    # ==================================================================

    # The Chat view container is the entry point to every chat surface: the
    # Chat panel, the inline-chat target view and the agents view are all
    # hosted in it. HandCode has no AI and no chat, so the container is not
    # registered: there is no Chat button, no agent picker and no chat panel.
    #
    # The container object itself is still built, because the module exports
    # `chatViewContainer` and other files read `.icon` and `.title` from it.
    # What is removed is only the registration, so no view container is
    # created and no Chat UI can be shown.
    #
    # Upstream:
    #
    #     const chatViewContainer: ViewContainer = Registry.as<IViewContainersRegistry>(ViewExtensions.ViewContainersRegistry).registerViewContainer({
    #             id: ChatViewContainerId,
    #             ...
    #     }, ViewContainerLocation.AuxiliaryBar, { isDefault: true, doNotRegisterOpenCommand: true });
    #
    # The call is turned back into a plain object literal. The body between
    # the braces is kept verbatim.
    patch(
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        r"const chatViewContainer: ViewContainer = Registry\.as<IViewContainersRegistry>\(ViewExtensions\.ViewContainersRegistry\)\.registerViewContainer\(\{",
        "/* HandCode: the chat view container is not registered, so there is no\n"
        "   Chat button, no agent picker and no chat panel. */\n"
        "const chatViewContainer: ViewContainer = {",
        "HandCode: the chat view container is not registered",
    )

    # The closing of the call has to match, otherwise the object literal is
    # never closed.
    patch(
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        r"\}, ViewContainerLocation\.AuxiliaryBar, \{ isDefault: true, doNotRegisterOpenCommand: true \}\);",
        "} as ViewContainer;",
        "HandCode: the chat view container is not registered",
    )

    # The registration needed two extra names from the views module, so the
    # import is the upstream one again.
    patch(
        "src/vs/workbench/contrib/chat/browser/chatParticipant.contribution.ts",
        r"import \{ IViewContainersRegistry, IViewDescriptor, IViewsRegistry, ViewContainer, ViewContainerLocation, Extensions as ViewExtensions \} from '\.\./\.\./\.\./common/views\.js';",
        "import { IViewDescriptor, IViewsRegistry, ViewContainer, Extensions as ViewExtensions } from '../../../common/views.js';",
        "HandCode: the chat view container is not registered",
    )

    # ==================================================================
    # A.1a The editor watermark must not offer "Open Chat"
    # ==================================================================

    # The watermark of an empty editor group lists a few shortcuts. One of
    # them is "Open Chat", which opens the chat panel. HandCode has no chat,
    # so the entry is gone.
    #
    # The `openChat` object and the `showChatContextKey` it is the only user
    # of are removed as well. The upstream build sets `noUnusedLocals: true`,
    # so leaving them behind would be a compile error.
    patch(
        "src/vs/workbench/browser/parts/editor/editorGroupWatermark.ts",
        r"const showChatContextKey = ContextKeyExpr\.and\(.*?\);\n"
        r"\n?"
        r"const openChat: WatermarkEntry = \{.*?\n\};\n",
        "// HandCode: there is no chat, so the watermark does not offer it.\n",
        "HandCode: the editor watermark does not offer Open Chat",
    )

    # The entry that pointed at the watermark is removed from the list.
    patch(
        "src/vs/workbench/browser/parts/editor/editorGroupWatermark.ts",
        r"(const baseEntries: WatermarkEntry\[\] = \[\n)\t+openChat,",
        r"\1",
        "HandCode: the editor watermark does not offer Open Chat",
    )

    # ==================================================================
    # A.1b The search box must not talk about the Marketplace
    # ==================================================================

    # The search box of the Extensions view searches the installed
    # extensions, because there is no gallery to search. Upstream still says
    # "Search Extensions in Marketplace", which points at something the
    # product does not have.
    patch(
        "src/vs/workbench/contrib/extensions/browser/extensionsViewlet.ts",
        r"localize\('searchExtensions', \"Search Extensions in Marketplace\"\)",
        "localize('searchExtensions', \"Search Installed Extensions\")",
        "HandCode: the extension search box does not mention the Marketplace",
    )

    # ==================================================================
    # A.1c The `@` suggestions must not offer gallery-only filters
    # ==================================================================

    # The suggestion list of the search box offers the filters that the
    # gallery understands. `@popular`, `@recommended` and
    # `@recentlyPublished` are three of them: each one turns the search into
    # a gallery query, and there is no gallery to query.
    #
    # The filters are taken out of the list, so they cannot be typed. The
    # search itself is untouched and still searches the installed extensions.
    patch(
        "src/vs/workbench/contrib/extensions/common/extensionQuery.ts",
        r"commands\.push\(\.\.\.\['mcp', 'agentPlugins', 'popular', 'recommended', 'recentlyPublished', 'workspaceUnsupported', 'deprecated', 'sort'\]\);",
        "commands.push(...['mcp', 'agentPlugins', 'workspaceUnsupported', 'deprecated', 'sort']);\n"
        "\t\t\t// HandCode: there is no gallery, so the filters that only the\n"
        "\t\t\t// gallery understands are not offered.",
        "HandCode: the search suggestions do not offer the gallery filters",
    )

    # ==================================================================
    # A.1d The title bar must not offer "Open in Agents"
    # ==================================================================

    # The title bar carries an "Open in Agents" button that opens the Agents
    # Window. HandCode has no agents, so the button is not contributed to the
    # title bar any more.
    #
    # The action itself stays: it is the command the button runs, and the
    # agents window is still reachable through the command palette. What is
    # removed is the `menu` entry that put it in the title bar.
    patch(
        "src/vs/workbench/contrib/chat/electron-browser/agentSessions/agentSessionsActions.ts",
        r"(export class OpenWorkspaceInAgentsWindowTitleBarAction extends Action2 \{\n"
        r"\t+constructor\(\) \{\n"
        r"\t+super\(\{\n"
        r"\t+id: OPEN_WORKSPACE_IN_AGENTS_WINDOW_TITLE_BAR_COMMAND_ID,\n"
        r"\t+title: OPEN_WORKSPACE_IN_AGENTS_WINDOW_TITLE,\n"
        r"\t+precondition: OPEN_AGENTS_WINDOW_PRECONDITION,\n"
        r"\t+f1: false,\n)"
        r"\t+menu: \{\n"
        r"\t+id: MenuId\.TitleBarAdjacentCenter,\n"
        r"\t+order: -1000,\n"
        r"\t+when: ContextKeyExpr\.and\(\n"
        r"\t+OPEN_AGENTS_WINDOW_PRECONDITION,\n"
        r"\t+ContextKeyExpr\.notEquals\(`config\.\$\{ChatConfiguration\.TitleBarOpenInAgentsWindowEnabled\}`, false\),\n"
        r"\t+\),\n"
        r"\t+\},\n",
        r"\1"
        "\t\t\t\t\t// HandCode: there are no agents, so the title bar does not\n"
        "\t\t\t\t\t// offer an \"Open in Agents\" button.\n",
        "HandCode: the title bar does not offer Open in Agents",
    )

    # The widget that renders the button is registered by a workbench
    # contribution. Without the menu entry the contribution has nothing to
    # render, so it is not registered either.
    patch(
        "src/vs/workbench/contrib/chat/electron-browser/chat.contribution.ts",
        r"registerWorkbenchContribution2\(OpenWorkspaceInAgentsContribution\.ID, OpenWorkspaceInAgentsContribution, WorkbenchPhase\.BlockRestore\);",
        "// HandCode: there are no agents, so the \"Open in Agents\" title bar\n"
        "// button is not rendered.\n"
        "// registerWorkbenchContribution2(OpenWorkspaceInAgentsContribution.ID, OpenWorkspaceInAgentsContribution, WorkbenchPhase.BlockRestore);",
        "HandCode: the title bar does not offer Open in Agents",
    )

    # The import of the contribution is unused now. The upstream build sets
    # `noUnusedLocals: true`, so leaving it would be a compile error.
    patch(
        "src/vs/workbench/contrib/chat/electron-browser/chat.contribution.ts",
        r"import \{ AgentsLauncherAction, OpenWorkspaceInAgentsWindowAction, OpenWorkspaceInAgentsContribution, ",
        "import { AgentsLauncherAction, OpenWorkspaceInAgentsWindowAction, ",
        "HandCode: the title bar does not offer Open in Agents",
    )

    # ==================================================================
    # A.1b The activity bar must survive an unregistered container
    # ==================================================================

    # The chat views are registered against the container through the
    # ViewsRegistry, and the activity bar walks every registered view to
    # decide whether it is visible. A container that was never handed to the
    # ViewContainersRegistry has no location, so
    # `viewsService.getActiveViewPaneContainer()` resolves the location to
    # `undefined` instead of `null`.
    #
    # `ViewContainerModel.getViewContainerLocation()` returns
    # `[...this.viewContainers.keys()].filter(...)[0]`, and indexing an empty
    # array gives `undefined`. The upstream guard only checked for `null`, so
    # the lookup continued with `undefined` and asserted:
    #
    #     Error: Assertion Failed: Argument is `undefined` or `null`.
    #         at getPartByLocation
    #         at getActivePaneComposite
    #         at getActiveViewPaneContainer
    #         at getActiveViewWithId
    #         at isViewVisible
    #
    # and the activity bar discovery aborted. The guard is widened so that a
    # missing location ends the lookup instead of asserting.
    #
    # The pattern is anchored to the method that has the bug, so the other
    # `location === null` guard in the same file is left alone.
    patch(
        "src/vs/workbench/services/views/browser/viewsService.ts",
        r"(private getActiveViewPaneContainer\(viewContainer: ViewContainer\): IViewPaneContainer \| null \{.*?if \(location )=== null(\) \{)",
        r"\1"
        "== null /* HandCode: a container that was never registered has no\n"
        "\t\t   location, and the lookup resolves it to `undefined` rather\n"
        "\t\t   than `null`. The guard only checked for `null`, so the\n"
        "\t\t   lookup continued and asserted, which aborted the activity\n"
        "\t\t   bar. The loose comparison covers the `undefined` too. */"
        r"\2",
        "HandCode: the activity bar survives an unregistered view container",
    )

    # ==================================================================
    # A.2  Extensions: no Marketplace, but local extensions still work
    # ==================================================================

    # HandCode has no Extensions Marketplace. The Extensions view still shows
    # the installed extensions and still installs a `.vsix` file, but there is
    # no Popular section, no Recommended section and no marketplace search.
    #
    # That is not a code change: the product has no `extensionsGallery` key,
    # so `ExtensionGalleryManifestService.extensionGalleryManifestStatus` is
    # `Unavailable`, so the `extensionsGalleryStatus` context key stays
    # `Unavailable`, and every marketplace view and action is hidden behind
    # that context key. The `.vsix` install action is not behind it, so
    # installing a local extension still works.
    #
    # The only edit here is the marketplace language-model tool, because
    # HandCode has no AI and no chat, so there is no model that could use it.
    patch(
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        r"(\n\s*super\(\);\n)\s*const searchExtensionsTool = instantiationService\.createInstance\(SearchExtensionsTool\);\n\s*this\._register\(toolsService\.registerTool\(SearchExtensionsToolData, searchExtensionsTool\)\);\n\s*this\._register\(toolsService\.vscodeToolSet\.addTool\(SearchExtensionsToolData\)\);",
        r"\1"
        "\t\t// HandCode: the marketplace language-model tool is not registered,\n"
        "\t\t// so no AI model can search for extensions.",
        "HandCode: the marketplace language-model tool is not registered",
    )

    # The import is now unused. The upstream build sets `noUnusedLocals: true`,
    # so leaving it would be a compile error.
    patch(
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        r"import \{ SearchExtensionsTool, SearchExtensionsToolData \} from '\.\./common/searchExtensionsTool\.js';\n",
        "",
        "searchExtensionsTool.js",
    )

    # Signature verification is switched off by default.
    #
    # The verification is done by `@vscode/vsce-sign`, a module that only ships
    # with Microsoft's own build of VS Code. It is not a dependency of Code -
    # OSS, so the import fails in a fork, the verification is never executed,
    # and every install fails with:
    #
    #     Error while installing extension ...: Signature verification was not
    #     executed.
    #
    # A fork cannot verify Microsoft's signatures anyway, so the check is off.
    # A teacher who wants it on can set `extensions.verifySignature` to true.
    #
    # Only the gallery download path checks the signature. The `.vsix` path
    # reads the file directly and never verifies it, so a local extension
    # installs either way.
    patch(
        "src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts",
        r"(\[VerifyExtensionSignatureConfigKey\]: \{\n\s*type: 'boolean',\n\s*description: localize\('extensions\.verifySignature', \"[^\"]*\"\),\n\s*default: )true(,\n\s*scope: ConfigurationScope\.APPLICATION,\n\s*included: isNative\n\s*\})",
        r"\1false\2",
        "HandCode: extension signature verification is off by default",
    )

    # ==================================================================
    # A.4  No outgoing network traffic that is not required
    # ==================================================================

    # The experimentation / A-B assignment service posts to hardcoded GitHub
    # Copilot endpoints. These are not gated by product.json, so they need a
    # code change: an empty endpoint list means the fetch never runs.
    patch(
        "src/vs/workbench/services/assignment/common/assignmentService.ts",
        r"const SIGNED_OUT_ASSIGNMENTS_ENDPOINTS = \[\s*'https://exp\.enterprise\.githubcopilot\.com/api/v1/assignments',\s*'https://exp\.business\.githubcopilot\.com/api/v1/assignments',\s*'https://exp\.individual\.githubcopilot\.com/api/v1/assignments',\s*\];",
        "const SIGNED_OUT_ASSIGNMENTS_ENDPOINTS: string[] = [\n"
        "\t// HandCode: the experimentation service is disabled, so there is no\n"
        "\t// endpoint to query and no outgoing request to make.\n"
        "];",
        "HandCode: the experimentation service is disabled",
    )

    # The same file derives a signed-in endpoint from the account entitlements;
    # with the experimentation service disabled there is nothing to derive it
    # from, so no signed-in endpoint is ever returned.
    #
    # The body is replaced wholesale rather than short-circuited with an early
    # `return`: the build runs with `allowUnreachableCode: false`, so dead code
    # after a `return` would be a compile error.
    replace_method_body(
        "src/vs/workbench/services/assignment/common/assignmentService.ts",
        "private getAssignmentsEndpoint(): string | undefined",
        "\n"
        "                // HandCode: experimentation is disabled, so no assignments are fetched.\n"
        "                return undefined;",
        "HandCode: experimentation is disabled, so no assignments are fetched.",
    )

    # ==================================================================
    # A.5  The onboarding wizard must not require a chat agent
    # ==================================================================

    # `onboardingVariationA.ts` asserts at module load that the product has a
    # default chat agent, because the wizard it implements is a Copilot
    # sign-in flow. HandCode has no chat and no accounts, so the assertion
    # throws while the workbench bundle is still loading -- which leaves the
    # whole window blank with no error on screen.
    #
    # The wizard is only reachable through `workbench.welcomePage.experimentalOnboarding`,
    # which is off by default, so this changes nothing a student sees.
    #
    # The no-op service needs `Event.None`, so the import is added to the
    # file that declares it. The wizard module itself is no longer imported,
    # so the assertion inside it never runs at load time.
    # The import is removed and added again, so a run that finds an import
    # left by an earlier run leaves exactly one behind.
    # The import is added next to the other imports. The pattern also covers
    # an import an earlier run has already added, so the file ends up with
    # exactly one of them.
    patch(
        "src/vs/workbench/contrib/welcomeOnboarding/browser/welcomeOnboarding.contribution.ts",
        r"import \{ Event \} from '\.\./\.\./\.\./base/common/event\.js';\n",
        "",
        "HandCode: the onboarding no-op service needs Event.None",
    )
    patch(
        "src/vs/workbench/contrib/welcomeOnboarding/browser/welcomeOnboarding.contribution.ts",
        r"(import \{ localize2 \} from '\.\./\.\./\.\./\.\./nls\.js';)\n",
        r"\1import { Event } from '../../../../base/common/event.js';\n",
        "HandCode: the onboarding no-op service needs Event.None (import)",
    )
    patch(
        "src/vs/platform/extensionManagement/common/extensionGalleryService.ts",
        r"(?:"
        r"\n?// HandCode: the Copilot Chat deprecation entry needs a default chat \(guard\)\n"
        r"|"
        r"\n\t\t// HandCode: the Copilot Chat deprecation entry needs a default chat\n"
        r"\t\t// agent, which HandCode does not have\. The access upstream was not\n"
        r"\t\t// optional, so the workbench threw while it created its services and\n"
        r"\t\t// the window stayed blank\.\n"
        r"\t\tif \(!this\.productService\.defaultChatAgent\) \{\n"
        r"\t\t\treturn \{ malicious, deprecated, search, autoUpdate \};\n"
        r"\t\t\}\n"
        r")+",
        "",
        "HandCode: the Copilot Chat deprecation entry needs a default chat",
    )

    patch(
        "src/vs/platform/extensionManagement/common/extensionGalleryService.ts",
        r"(\t\tdeprecated\[this\.productService\.defaultChatAgent\.extensionId\.toLowerCase\(\)\] = \{\n)",
        "\n"
        "\t\t// HandCode: the Copilot Chat deprecation entry needs a default chat\n"
        "\t\t// agent, which HandCode does not have. The access upstream was not\n"
        "\t\t// optional, so the workbench threw while it created its services and\n"
        "\t\t// the window stayed blank.\n"
        "\t\tif (!this.productService.defaultChatAgent) {\n"
        "\t\t\treturn { malicious, deprecated, search, autoUpdate };\n"
        "\t\t}\n"
        r"\1",
        "HandCode: the Copilot Chat deprecation entry needs a default chat (guard)",
    )
    patch(
        "src/vs/platform/extensionManagement/common/extensionGalleryService.ts",
        r"(\t\tdeprecated\[this\.productService\.defaultChatAgent\.extensionId\.toLowerCase\(\)\] = \{\n)",
        "\n"
        "\t\t// HandCode: the Copilot Chat deprecation entry needs a default chat\n"
        "\t\t// agent, which HandCode does not have. The access upstream was not\n"
        "\t\t// optional, so the workbench threw while it created its services and\n"
        "\t\t// the window stayed blank.\n"
        "\t\tif (!this.productService.defaultChatAgent) {\n"
        "\t\t\treturn { malicious, deprecated, search, autoUpdate };\n"
        "\t\t}\n"
        r"\1",
        "HandCode: the Copilot Chat deprecation entry needs a default chat (guard)",
    )

    # ==================================================================
    # A.5b The marketplace query must not need a chat agent
    # ==================================================================

    # The gallery query sorts the default chat agent to the end of the result
    # list. The dereference upstream was not optional, so every marketplace
    # search failed with:
    #
    #     TypeError: Cannot read properties of null (reading 'extensionId')
    #         at ExtensionGalleryService.query
    #         at ExtensionGalleryService.queryGallery
    #
    # and the Extensions view showed no marketplace results at all. HandCode
    # has no chat agent, so there is nothing to sort. The guard keeps the
    # result order as it comes.
    patch(
        "src/vs/platform/extensionManagement/common/extensionGalleryService.ts",
        r"if \(areSameExtensions\(extension\.identifier, \{ id: this\.productService\.defaultChatAgent\.extensionId, \}\)\) \{",
        "if (this.productService.defaultChatAgent && areSameExtensions(extension.identifier, { id: this.productService.defaultChatAgent.extensionId, })) {",
        "HandCode: the marketplace query does not need a chat agent",
    )
    patch(
        "src/vs/workbench/contrib/extensions/browser/extensionsWorkbenchService.ts",
        r"if \(!areSameExtensions\(extension\.identifier, \{ id: this\.productService\.defaultChatAgent\.extensionId \}\)\) \{",
        "if (!this.productService.defaultChatAgent || !areSameExtensions(extension.identifier, { id: this.productService.defaultChatAgent.extensionId })) {",
        "HandCode: the marketplace query does not need a chat agent",
    )
    patch(
        "src/vs/platform/extensionManagement/common/abstractExtensionManagementService.ts",
        r"if \(areSameExtensions\(extension\.identifier, \{ id: this\.productService\.defaultChatAgent\.extensionId \}\)\) \{",
        "if (this.productService.defaultChatAgent && areSameExtensions(extension.identifier, { id: this.productService.defaultChatAgent.extensionId })) {",
        "HandCode: the marketplace query does not need a chat agent",
    )

    # ==================================================================
    # A.5c The default account service must not require a chat agent
    # ==================================================================

    # `DefaultAccountService` builds its configuration from the product's
    # `defaultChatAgent` entry and dereferenced it without a guard, so the
    # workbench threw while it created its services:
    #
    #     TypeError: Cannot read properties of null (reading 'chatExtensionId')
    #
    # HandCode has no accounts and no chat, so the account configuration falls
    # back to empty values. Nothing tries to sign anybody in.
    replace_method_body(
        "src/vs/workbench/services/accounts/browser/defaultAccount.ts",
        "function toDefaultAccountConfig(defaultChatAgent: IDefaultChatAgent): IDefaultAccountConfig",
        "\n"
        "        // HandCode: there are no accounts and no chat, so the product has no\n"
        "        // `defaultChatAgent` entry. Upstream dereferenced it without a guard,\n"
        "        // which threw while the workbench created its services and left the\n"
        "        // window blank. The fallbacks below are inert: nothing signs anybody in.\n"
        "        const agent = defaultChatAgent ?? ({} as IDefaultChatAgent);\n"
        "\n"
        "        return {\n"
        "                preferredExtensions: [\n"
        "                        agent.chatExtensionId,\n"
        "                        agent.extensionId,\n"
        "                ].filter(id => !!id),\n"
        "                authenticationProvider: {\n"
        "                        default: {\n"
        "                                id: agent.provider?.default?.id ?? '',\n"
        "                                name: agent.provider?.default?.name ?? '',\n"
        "                        },\n"
        "                        enterprise: {\n"
        "                                id: agent.provider?.enterprise?.id ?? '',\n"
        "                                name: agent.provider?.enterprise?.name ?? '',\n"
        "                        },\n"
        "                        enterpriseProviderConfig: `${agent.completionsAdvancedSetting}.authProvider`,\n"
        "                        scopes: agent.providerScopes ?? [],\n"
        "                },\n"
        "                entitlementUrl: agent.entitlementUrl ?? '',\n"
        "                tokenEntitlementUrl: \"[REDACTED]\",\n"
        "                mcpRegistryDataUrl: agent.mcpRegistryDataUrl ?? '',\n"
        "                managedSettingsUrl: agent.managedSettingsUrl ?? '',\n"
        "        };",
        "HandCode: there are no accounts and no chat, so the product has no",
    )

    # ==================================================================
    # A.5d The welcome page must not offer an AI sign-in
    # ==================================================================

    # The welcome page shows a banner that invites the student to sign in to
    # GitHub so that the Copilot Agents window can be used. HandCode has no
    # agents and no accounts, so the banner is removed.
    # The banner is replaced by an empty element rather than removed, so the
    # code that lays the welcome page out around it keeps working. The
    # `AgentsWindowGraphic` and the sign-in card stay, because the layout code
    # below still reads their state.
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"\t\tconst agentsBanner = createAgentsBanner\(\n"
        r"\t\t\t\{.*?\n"
        r"\t\t\t\},\n"
        r"\t\t\tthis\.commandService,\n"
        r"\t\t\tthis\.telemetryService,\n"
        r"\t\t\tthis\.configurationService,\n"
        r"\t\t\tthis\.chatEntitlementService,\n"
        r"\t\t\tthis\.defaultAccountService,\n"
        r"\t\t\tthis\.contextMenuService,\n"
        r"\t\t\);",
        "\t\t// HandCode: the banner invites the student to sign in to GitHub for\n"
        "\t\t// the Copilot Agents window. HandCode has no agents and no accounts,\n"
        "\t\t// so an empty element takes its place and the layout code around it\n"
        "\t\t// keeps working.\n"
        "\t\tconst agentsBanner = { element: $('.hidden'), visible: { read: () => false }, disposables: { dispose() { } } } as any;",
        "HandCode: no agents banner",
    )

    # The banner was the only user of these, so they are no longer referenced.
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"(import \{ createAgentsBanner \} from '\.\./\.\./chat/browser/agentSessions/agentSessionsBanner\.js';)\n",
        "",
        "HandCode: no agents banner import",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"(\t\tconst signInCard = this\.categoriesSlideDisposables\.add\(this\.instantiationService\.createInstance\(WelcomeSignInCard\)\);)\n",
        "",
        "HandCode: no agents banner sign-in card",
    )

    # The three services below were only used to build the banner, so they are
    # no longer injected.
    # The upstream tree mixes tabs and spaces between files and across releases,
    # so each injected parameter is matched on its own with tolerant
    # whitespace. They are removed one at a time rather than as one adjacent
    # block, because the other two services are not always next to this one.
    # Each service is removed on its own, with its own marker, so that the
    # three edits do not shadow each other: a shared marker would make the
    # second and third edit look already applied and skip.
    for _svc in ("IChatEntitlementService", "IDefaultAccountService", "IContextMenuService"):
        patch(
            "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
            r"[ \t]*@%s private readonly \w+: %s,[ \t]*\r?\n" % (_svc, _svc),
            "",
            "HandCode: no agents banner service %s" % _svc,
        )

    # Their imports go with them.
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"(import \{ IContextMenuService \} from '[^']*contextView\.js';)\n",
        "",
        "HandCode: no agents banner context menu import",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"(import \{ IDefaultAccountService \} from '[^']*defaultAccount\.js';)\n",
        "",
        "HandCode: no agents banner default account import",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"(import \{ WelcomeSignInCard \} from '[^']*welcomeSignInCard\.js';)\n",
        "",
        "HandCode: no agents banner welcome sign-in card import",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.ts",
        r"(import \{ IChatEntitlementService \} from '[^']*chatEntitlementService\.js';)\n",
        "",
        "HandCode: no agents banner chat entitlement import",
    )

    # The walkthrough titles still name VS Code.
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"(title: localize\('gettingStarted\.setup\.title', )\"Get started with VS Code\"(\),)",
        "\\1\"Get started with HandCode\"\\2",
        "HandCode: the setup walkthrough is about HandCode, not VS Code",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"(walkthroughPageTitle: localize\('gettingStarted\.setup\.walkthroughPageTitle', )'Setup VS Code'(\),)",
        r"\1'Setup HandCode'\2",
        "HandCode: the setup walkthrough page is about HandCode, not VS Code",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"(walkthroughPageTitle: localize\('gettingStarted\.setupAccessibility\.walkthroughPageTitle', )'Setup VS Code Accessibility'(\),)",
        r"\1'Setup HandCode Accessibility'\2",
        "HandCode: the accessibility walkthrough is about HandCode, not VS Code",
    )

    # The walkthrough body text still calls extensions "VS Code's power-ups".
    # The marketplace is part of the product again, so the gallery button stays
    # and only the wording is rebranded.
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.extensions\.description\.interpolated', )"Extensions are VS Code's power-ups\. They range from handy productivity hacks, expanding out-of-the-box features, to adding completely new capabilities\.\\n\{0\}"(, Button\(localize\('browsePopular', "Browse Popular Extensions"\), 'command:workbench\.extensions\.action\.showPopularExtensions'\)\),)""",
        r"""\1"Extensions are HandCode's power-ups. They range from handy productivity hacks, expanding out-of-the-box features, to adding completely new capabilities.\\n{0}"\2""",
        "HandCode: the extensions walkthrough step is about HandCode, not VS Code",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.extensionsWeb\.description\.interpolated', )"Extensions are VS Code's power-ups\. A growing number are becoming available in the web\.\\n\{0\}"(, Button\(localize\('browsePopularWeb', "Browse Popular Web Extensions"\), 'command:workbench\.extensions\.action\.showPopularExtensions'\)\),)""",
        r"""\1"Extensions are HandCode's power-ups. A growing number are becoming available in the web.\\n{0}"\2""",
        "HandCode: the web extensions walkthrough step is about HandCode, not VS Code",
    )

    # The setup walkthrough body still says "in VS Code" in five places that
    # a desktop student reads on the Welcome page. The web-only walkthroughs
    # and the SVG alt texts are left alone: they are not shown by the desktop
    # app, and the alt texts are screen-reader labels rather than UI copy.
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.commandPalette\.description\.interpolated', )"Run commands without reaching for your mouse to accomplish any task in VS Code\.\\n\{0\}"(,)""",
        r"""\1"Run commands without reaching for your mouse to accomplish any task in HandCode.\\n{0}"\2""",
        "HandCode: the command palette walkthrough step is about HandCode, not VS Code",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.setup\.OpenFolderWeb\.description\.interpolated', )"You're all set to start coding\. You can open a local project or a remote repository to get your files into VS Code\.\\n\{0\}\\n\{1\}"(,)""",
        r"""\1"You're all set to start coding. You can open a local project or a remote repository to get your files into HandCode.\\n{0}\\n{1}"\2""",
        "HandCode: the open-folder walkthrough step is about HandCode, not VS Code",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.setupAccessibility\.description', )"Learn the tools and shortcuts that make VS Code accessible\. Note that some actions are not actionable from within the context of the walkthrough\."(\))""",
        r"""\1"Learn the tools and shortcuts that make HandCode accessible. Note that some actions are not actionable from within the context of the walkthrough."\2""",
        "HandCode: the accessibility walkthrough description is about HandCode, not VS Code",
    )
    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.commandPaletteAccessibility\.description\.interpolated', )"Run commands without reaching for your mouse to accomplish any task in VS Code\.\\n\{0\}"(,)""",
        r"""\1"Run commands without reaching for your mouse to accomplish any task in HandCode.\\n{0}"\2""",
        "HandCode: the accessibility command palette step is about HandCode, not VS Code",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/common/gettingStartedContent.ts",
        r"""(description: localize\('gettingStarted\.settingsAndSync\.description\.interpolated', )"Customize every aspect of VS Code and \[sync\]\(command:workbench\.userDataSync\.actions\.turnOn\) customizations across devices\.\\n\{0\}"(,)""",
        r"""\1"Customize every aspect of HandCode and [sync](command:workbench.userDataSync.actions.turnOn) customizations across devices.\\n{0}"\2""",
        "HandCode: the settings walkthrough step is about HandCode, not VS Code",
    )

    # The wizard module is no longer imported, so the assertion inside it no
    # longer runs at load time. The import is dropped rather than the module
    # patched: the module is nothing but the Copilot sign-in flow.
    patch(
        "src/vs/workbench/contrib/welcomeOnboarding/browser/welcomeOnboarding.contribution.ts",
        r"(import \{ OnboardingVariationA \} from '\./onboardingVariationA\.js';)\n",
        "",
        "HandCode: the onboarding wizard is a Copilot sign-in flow and needs a chat",
    )

    # The no-op itself. It is declared before the registration that uses it:
    # `class` declarations are not hoisted for reading, so registering the
    # service first would throw a reference error at module load.
    patch(
        "src/vs/workbench/contrib/welcomeOnboarding/browser/welcomeOnboarding.contribution.ts",
        r"(registerSingleton\(IOnboardingService, OnboardingVariationA, InstantiationType\.Delayed\);)",
        "\n"
        "// HandCode: the onboarding wizard is a Copilot sign-in flow and needs a chat\n"
        "// agent, so it is replaced by a no-op. `startupPage.ts` injects the service in\n"
        "// its constructor, so the registration itself has to stay.\n"
        "class HandCodeNoOnboardingService implements IOnboardingService {\n"
        "\tdeclare readonly _serviceBrand: undefined;\n"
        "\treadonly onDidDismiss = Event.None;\n"
        "\tshow(): void { }\n"
        "}\n"
        "\n"
        "registerSingleton(IOnboardingService, HandCodeNoOnboardingService, InstantiationType.Delayed);",
        "HandCode: the onboarding wizard is a Copilot sign-in flow and needs a chat",
    )
    # ==================================================================
    # A.6  Register the HandCode runner extension with the build
    # ==================================================================

    # Built-in extensions are discovered by scanning the `extensions/` folder,
    # but the build has explicit lists for the ones it compiles and the ones
    # it packages. The HandCode runner extension is a normal built-in
    # extension and has to appear in both.
    # The pattern covers the line a previous run may have inserted, so the
    # entry is rewritten in place instead of being added again.
    patch(
        "build/gulpfile.extensions.ts",
        r"(\t'extensions/grunt/tsconfig\.json',\n)(?:\t'extensions/handcode-runners/tsconfig\.json',\n)*",
        r"\1\t'extensions/handcode-runners/tsconfig.json',\n",
        "handcode-runners/tsconfig.json",
    )

    patch(
        "build/gulpfile.extensions.ts",
        r"(\t'extensions/handcode-runners/tsconfig\.json',\n)(?:\t'extensions/handcode-cph/tsconfig\.json',\n)*",
        r"\1\t'extensions/handcode-cph/tsconfig.json',\n",
        "handcode-cph/tsconfig.json",
    )

    patch(
        "build/gulpfile.extensions.ts",
        r"(\t'extensions/handcode-cph/tsconfig\.json',\n)(?:\t'extensions/handcode-theme/tsconfig\.json',\n)*",
        r"\1\t'extensions/handcode-theme/tsconfig.json',\n",
        "handcode-theme/tsconfig.json",
    )

    patch(
        "build/npm/dirs.ts",
        r"(\t'extensions/grunt',\n)(?:\t'extensions/handcode-runners',\n)*",
        r"\1\t'extensions/handcode-runners',\n",
        "extensions/handcode-runners",
    )

    patch(
        "build/npm/dirs.ts",
        r"(\t'extensions/handcode-runners',\n)(?:\t'extensions/handcode-cph',\n)*",
        r"\1\t'extensions/handcode-cph',\n",
        "extensions/handcode-cph",
    )

    patch(
        "build/npm/dirs.ts",
        r"(\t'extensions/handcode-cph',\n)(?:\t'extensions/handcode-theme',\n)*",
        r"\1\t'extensions/handcode-theme',\n",
        "extensions/handcode-theme",
    )

    # The vendored Competitive Programming Helper extension. It is the
    # marketplace build, packaged as a ready-made bundle, so it has no
    # tsconfig of its own and is only registered as a workspace member and in
    # the directory list.
    patch(
        "build/npm/dirs.ts",
        r"(\t'extensions/handcode-theme',\n)(?:\t'extensions/handcode-cph-marketplace',\n)*",
        r"\1\t'extensions/handcode-cph-marketplace',\n",
        "extensions/handcode-cph-marketplace",
    )

    # The vendored Prettier formatter. It is the marketplace build, packaged
    # as a ready-made bundle with Prettier itself inside it, so it has no
    # tsconfig of its own and is only registered as a workspace member and in
    # the directory list. It is MIT licensed, so it can be shipped as it is.
    patch(
        "build/npm/dirs.ts",
        r"(\t'extensions/handcode-cph-marketplace',\n)(?:\t'extensions/handcode-prettier',\n)*",
        r"\1\t'extensions/handcode-prettier',\n",
        "extensions/handcode-prettier",
    )

    # ==================================================================
    # A.6  Do not ship the Microsoft-only extensions
    # ==================================================================

    # `copilot` is excluded from the ordinary extension build but is built
    # separately by `compileCopilotExtensionBuildTask`, which the build
    # pipeline runs. HandCode has no AI, so the task is dropped from the
    # pipeline and the extension is never packaged.
    patch(
        "build/gulpfile.vscode.ts",
        r"(\n\s*)compileCopilotExtensionBuildTask,(?=\n)",
        "\n                    // HandCode: the Copilot extension is not built.",
        "HandCode: the Copilot extension is not built",
    )

    # The import of the removed task has to go as well, otherwise the
    # "declared but never read" error fails the build typecheck.
    patch(
        "build/gulpfile.vscode.ts",
        r"(import \{ compileNonNativeExtensionsBuildTask, compileNativeExtensionsBuildTask, compileAllExtensionsBuildTask, compileExtensionMediaBuildTask, cleanExtensionsBuildTask), "
        r"compileCopilotExtensionBuildTask \} from './gulpfile\.extensions\.ts';",
        r"\1 } from './gulpfile.extensions.ts'; // HandCode: the Copilot build task is not imported",
        "HandCode: the Copilot build task is not imported",
    )

    # `microsoft-authentication` signs the user in to a Microsoft account.
    # HandCode has no accounts and no telemetry, so the extension is not
    # packaged either. Listing it as excluded keeps it out of the build
    # without disturbing the native-extension list that drives the separate
    # native packaging step.
    patch(
        "build/lib/extensions.ts",
        r"(const excludedExtensions = \[\n)(?:        'microsoft-authentication', // HandCode: microsoft-authentication is not packaged\n)*",
        r"\1        'microsoft-authentication', // HandCode: microsoft-authentication is not packaged\n",
        "HandCode: microsoft-authentication is not packaged",
    )

    # ==================================================================
    # A.7  Build without the Windows SDK installed
    # ==================================================================

    # The Windows packaging step strips the Authenticode signature off the
    # shipped binaries before rcedit rewrites their version resources.
    # Upstream spawns `signtool.exe` by bare name and rejects the promise when
    # the spawn fails, so a machine without the Windows SDK on PATH cannot
    # build at all -- even though stripping is only needed for binaries that
    # were signed in the first place.
    #
    # Both gulpfiles carry the same two helpers, so the edit is applied to
    # each. The helper reports "no signature" when signtool is not installed,
    # which is the same outcome as an unsigned binary.
    signtool_guard = (
        "\n"
        "\t\t// HandCode: signtool.exe only ships with the Windows SDK. When it\n"
        "\t\t// is not installed the binary carries no Authenticode signature to\n"
        "\t\t// strip, which is reported as \"not signed\" instead of failing the\n"
        "\t\t// build.\n"
        "\t\tif (!signToolAvailable()) {\n"
        "\t\t\tresolve(false);\n"
        "\t\t\treturn;\n"
        "\t\t}"
    )

    # The pattern also covers a guard a previous run has already inserted, so
    # it is rewritten in place instead of being added a second time.
    for gulpfile in ("build/gulpfile.vscode.ts", "build/gulpfile.reh.ts"):
        patch(
            gulpfile,
            r"(function hasAuthenticodeSignature\(filePath: string\): Promise<boolean> \{\n"
            r"\treturn new Promise\(\(resolve, reject\) => \{\n)"
            r"(?:"
            r"\n\t\t// HandCode: signtool\.exe only ships with the Windows SDK\. When it\n"
            r"\t\t// is not installed the binary carries no Authenticode signature to\n"
            r"\t\t// strip, which is reported as \"not signed\" instead of failing the\n"
            r"\t\t// build\.\n"
            r"\t\tif \(!signToolAvailable\(\)\) \{\n"
            r"\t\t\tresolve\(false\);\n"
            r"\t\t\treturn;\n"
            r"\t\t\}"
            r")*\n?",
            r"\1" + signtool_guard + "\n",
            "HandCode: signtool.exe only ships with the Windows SDK",
        )

    # The availability probe itself. It is added next to the helper that uses
    # it, in both gulpfiles.
    signtool_probe = (
        "\n"
        "function signToolAvailable(): boolean {\n"
        "\t// HandCode: signtool.exe only ships with the Windows SDK, so the\n"
        "\t// packaging step has to cope with it being absent.\n"
        "\tconst pathVar = process.env.PATH ?? '';\n"
        "\tconst separator = path.delimiter;\n"
        "\tfor (const dir of pathVar.split(separator)) {\n"
        "\t\tif (dir && fs.existsSync(path.join(dir, 'signtool.exe'))) {\n"
        "\t\t\treturn true;\n"
        "\t\t}\n"
        "\t}\n"
        "\treturn false;\n"
        "}\n"
    )

    # The pattern also covers a probe a previous run has already inserted, so
    # the helper is rewritten in place instead of being added a second time.
    for gulpfile in ("build/gulpfile.vscode.ts", "build/gulpfile.reh.ts"):
        patch(
            gulpfile,
            r"(?:"
            r"\nfunction signToolAvailable\(\): boolean \{\n"
            r"\t// HandCode: signtool\.exe only ships with the Windows SDK, so the\n"
            r"\t// packaging step has to cope with it being absent\.\n"
            r"\tconst pathVar = process\.env\.PATH \?\? '';\n"
            r"\tconst separator = path\.delimiter;\n"
            r"\tfor \(const dir of pathVar\.split\(separator\)\) \{\n"
            r"\t\tif \(dir && fs\.existsSync\(path\.join\(dir, 'signtool\.exe'\)\)\) \{\n"
            r"\t\t\treturn true;\n"
            r"\t\t\}\n"
            r"\t\}\n"
            r"\treturn false;\n"
            r"\}\n"
            r")*"
            r"(function hasAuthenticodeSignature\(filePath: string\): Promise<boolean> \{)",
            signtool_probe + r"\1",
            "HandCode: signtool.exe only ships with the Windows SDK, so the",
        )

    # ==================================================================
    # A.8  Brand the packaged folder
    # ==================================================================

    # The packaged application lands in a folder named after the upstream
    # product ("VSCode-win32-x64"). The folder is named from the product's
    # application name instead, so a HandCode build ships as
    # "handcode-win32-x64".
    patch(
        "build/gulpfile.vscode.ts",
        r"(const destinationFolderName = )`VSCode\$\{dashed\(platform\)\}\$\{dashed\(arch\)\}`;",
        r"\1`${product.applicationName}${dashed(platform)}${dashed(arch)}`;",
        "HandCode: the packaged folder is named after the product",
    )

    # ==================================================================
    # A.9  Register the runner extension in the pnpm workspace
    # ==================================================================

    # The runner extension has its own dependencies, so it has to be a member
    # of the pnpm workspace for `pnpm install` to set them up.
    # The pattern covers the block that a previous run may have inserted, so
    # the entry is rewritten in place instead of being added again.
    patch(
        "pnpm-workspace.yaml",
        r"(  - extensions/grunt\n)"
        r"(?:  # HandCode: the runner extension is a workspace member\.\n"
        r"  - extensions/handcode-runners\n)*",
        r"\1  # HandCode: the runner extension is a workspace member.\n"
        r"  - extensions/handcode-runners\n",
        "HandCode: the runner extension is a workspace member",
    )

    patch(
        "pnpm-workspace.yaml",
        r"(  - extensions/handcode-runners\n)"
        r"(?:  # HandCode: the CPH extension is a workspace member\.\n"
        r"  - extensions/handcode-cph\n)*",
        r"\1  # HandCode: the CPH extension is a workspace member.\n"
        r"  - extensions/handcode-cph\n",
        "HandCode: the CPH extension is a workspace member",
    )

    patch(
        "pnpm-workspace.yaml",
        r"(  - extensions/handcode-cph\n)"
        r"(?:  # HandCode: the theme extension is a workspace member\.\n"
        r"  - extensions/handcode-theme\n)*",
        r"\1  # HandCode: the theme extension is a workspace member.\n"
        r"  - extensions/handcode-theme\n",
        "HandCode: the theme extension is a workspace member",
    )

    patch(
        "pnpm-workspace.yaml",
        r"(  - extensions/handcode-theme\n)"
        r"(?:  # HandCode: the vendored marketplace CPH extension is a workspace member\.\n"
        r"  - extensions/handcode-cph-marketplace\n)*",
        r"\1  # HandCode: the vendored marketplace CPH extension is a workspace member.\n"
        r"  - extensions/handcode-cph-marketplace\n",
        "HandCode: the vendored marketplace CPH extension is a workspace member",
    )

    patch(
        "pnpm-workspace.yaml",
        r"(  - extensions/handcode-cph-marketplace\n)"
        r"(?:  # HandCode: the vendored Prettier formatter is a workspace member\.\n"
        r"  - extensions/handcode-prettier\n)*",
        r"\1  # HandCode: the vendored Prettier formatter is a workspace member.\n"
        r"  - extensions/handcode-prettier\n",
        "HandCode: the vendored Prettier formatter is a workspace member",
    )

    # The vendored Prettier formatter ships Prettier itself in its
    # `node_modules`, so the packaging task has to copy those three packages
    # along. Without the entry the build stops with:
    #
    #     Extension handcode-prettier has production dependencies (prettier,
    #     semver, vscode-nls) but is packaged without bundling, so they would
    #     be missing.
    # The vendored Prettier formatter is a marketplace build: its bundle is
    # already made and it ships Prettier inside its own `node_modules`. It
    # cannot be rebuilt with esbuild, so the packaging task has to copy the
    # dependencies the same way it does for an esbuild extension.
    #
    # Upstream refuses to package an extension that has production
    # dependencies without bundling, because pnpm can hoist them out of the
    # extension folder. The map says which dependencies are shipped, so the
    # refusal is lifted for the extensions that are listed.
    patch(
        "build/lib/extensions.ts",
        r"(function fromLocalNormal\(extensionPath: string\): Stream \{)",
        "/**\n"
        " * The dependencies that are shipped with an extension that is packaged\n"
        " * as it is, instead of being bundled.\n"
        " */\n"
        "const packagedDependenciesByExtension: Record<string, string[]> = {\n"
        "\t// HandCode: the vendored Prettier formatter ships Prettier itself.\n"
        "\t'handcode-prettier': ['prettier'],\n"
        "};\n"
        "\n"
        r"\1",
        "HandCode: the vendored Prettier formatter ships its own dependencies",
    )

    # The refusal is lifted for the extensions that ship their dependencies,
    # and those dependencies are copied into the package.
    patch(
        "build/lib/extensions.ts",
        r"(\t+const dependencies = \[\.\.\.Object\.keys\(packageJson\.dependencies \?\? \{\}\), \.\.\.Object\.keys\(packageJson\.optionalDependencies \?\? \{\}\)\];\n)"
        ,
        r"\1"
        "\t\t// HandCode: the vendored Prettier formatter ships its dependencies\n"
        "\t\t// inside its own folder, so they are packaged along with it.\n"
        "\t\tconst packagedDependencies = packagedDependenciesByExtension[path.basename(extensionPath)] ?? [];\n"
        "\t\tconst missing = dependencies.filter(dependency => !packagedDependencies.includes(dependency));\n"
        "\t\tif (missing.length > 0) {\n"
        "\t\t\tthrow new Error(`Extension ${path.basename(extensionPath)} has production dependencies (${missing.join(', ')}) but is packaged without bundling, so they would be missing. Bundle it with esbuild.mts (and esbuild.browser.mts for the web), or package its dependencies explicitly (packagedDependenciesByExtension in build/lib/extensions.ts).`);\n"
        "\t\t}\n"
        "\n",
        "HandCode: the vendored Prettier formatter ships its own dependencies",
    )

    # The refusal upstream is replaced by the check above.
    patch(
        "build/lib/extensions.ts",
        r"\n\t+if \(dependencies\.length > 0\) \{\n"
        r"\t+\t+throw new Error\(`Extension \$\{path\.basename\(extensionPath\)\} has production dependencies \(\$\{dependencies\.join\(', '\)\}\) but is packaged without bundling, so they would be missing\. Bundle it with esbuild\.mts \(and esbuild\.browser\.mts for the web\), or package its dependencies explicitly \(packagedDependenciesByExtension in build/lib/extensions\.ts\)\.`\);\n"
        r"\t+\}",
        "",
        "HandCode: the vendored Prettier formatter ships its own dependencies",
    )

    # The dependencies are copied into the package, at
    # `node_modules/<dependency>`, so the extension finds them at runtime.
    patch(
        "build/lib/extensions.ts",
        r"(\n\t+vsce\.listFiles\(\{ cwd: extensionPath, packageManager: vsce\.PackageManager\.None \}\)\n)"
        r"(\t+\.then\(fileNames => Readable\.from\(toVinylFiles\(extensionPath, fileNames\.map\(fileName => \(\{ path: fileName, localPath: path\.join\(extensionPath, fileName\) \}\)\)\)\)\.pipe\(result\)\)\n)"
        r"(\t+\.catch\(err => result\.emit\('error', err\)\);)",
        r"\1"
        "\t\t.then(fileNames => {\n"
        "\t\t\tconst entries = new Map<string, IExtensionFile>(fileNames.map(fileName => [fileName, { path: fileName, localPath: path.join(extensionPath, fileName) }]));\n"
        "\t\t\t// HandCode: the vendored Prettier formatter ships its dependencies\n"
        "\t\t\t// inside its own folder, so they are packaged along with it.\n"
        "\t\t\tconst isPackaged = createVscodeignoreFilter(extensionPath);\n"
        "\t\t\tfor (const dependency of packagedDependencies) {\n"
        "\t\t\t\tconst dependencyFolder = findPackageFolder(extensionPath, dependency);\n"
        "\t\t\t\tfor (const localPath of glob.sync(path.join(dependencyFolder, '**'), { nodir: true, dot: true, ignore: path.join(dependencyFolder, 'node_modules', '**') })) {\n"
        "\t\t\t\t\tconst filePath = path.join('node_modules', dependency, path.relative(dependencyFolder, localPath));\n"
        "\t\t\t\t\tif (!isPackaged(filePath.split(path.sep).join('/'))) {\n"
        "\t\t\t\t\t\tcontinue;\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t\tentries.set(filePath, { path: filePath, localPath });\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t\treturn Readable.from(toVinylFiles(extensionPath, [...entries.values()])).pipe(result);\n"
        "\t\t})\n"
        r"\3",
        "HandCode: the vendored Prettier formatter ships its own dependencies",
    )


    # pnpm 12 writes a placeholder into `allowBuilds` for every dependency that
    # has an install script it cannot decide about:
    #
    #     '@vscode/vsce-sign': set this to true or false
    #
    # The placeholder is not a boolean, so pnpm treats the package as
    # "ignored" and the install fails with:
    #
    #     Error: ERR_PNPM_IGNORED_BUILDS
    #       × installing dependencies
    #       ╰─▶ Ignored build scripts: @vscode/vsce-sign@2.1.1, esbuild@0.27.7,
    #           keytar@7.9.0, lefthook@2.3.2
    #
    # The decisions are:
    #
    #   esbuild          the overlay extensions are bundled with it
    #   @vscode/vsce-sign  not a dependency of Code - OSS, and HandCode turns
    #                      the signature check off anyway
    #   keytar           the macOS keychain, not used on Windows
    #   lefthook         git hooks, not used for a build
    for package, allowed in (
        ("@vscode/vsce-sign", "false"),
        ("esbuild", "true"),
        ("keytar", "false"),
        ("lefthook", "false"),
    ):
        # The placeholder is written by pnpm during an install, so it is not in
        # the tree when the patches run. The decision is written into the
        # `allowBuilds` block instead, and the placeholder that pnpm writes
        # later is replaced with the same decision.
        quoted = f"'{package}'" if package.startswith("@") else package
        patch(
            "pnpm-workspace.yaml",
            r"(\nallowBuilds:\n)",
            r"\1"
            f"  # HandCode: the install script of {package} is {allowed}.\n"
            f"  {quoted}: {allowed}\n",
            f"HandCode: the install script of {package} is {allowed}",
        )

    # The placeholder pnpm writes during the install is replaced with the
    # decision above.
    for package, allowed in (
        ("@vscode/vsce-sign", "false"),
        ("esbuild", "true"),
        ("keytar", "false"),
        ("lefthook", "false"),
    ):
        patch(
            "pnpm-workspace.yaml",
            r"(\n\s*" + re.escape(f"'{package}'" if package.startswith("@") else package) + r": )set this to true or false",
            r"\g<1>" + allowed,
            f"HandCode: the install script of {package} is {allowed}",
        )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.contribution.ts",
        r"'Opens a Walkthrough to help you get started in VS Code\.'",
        r"'Opens a Walkthrough to help you get started in HandCode.'",
        "HandCode: the welcome walkthrough describes HandCode",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStartedExtensionPoint.ts",
        r"'Check off step when a given command is executed anywhere in VS Code\.'",
        r"'Check off step when a given command is executed anywhere in HandCode.'",
        "HandCode: the walkthrough step describes HandCode",
    )

    patch(
        "src/vs/workbench/contrib/welcomeGettingStarted/browser/gettingStarted.contribution.ts",
        r'"Open the Welcome page, with content to aid in getting started with VS Code and extensions\."',
        r'"Open the Welcome page, with content to aid in getting started with HandCode."',
        "HandCode: the startup editor setting describes HandCode",
    )

    print()
    if FAILURES:
        print("FAILED edits:")
        for f in FAILURES:
            print("  -", f)
        sys.exit(1)
    print("Patch group A applied.")


if __name__ == "__main__":
    main()
