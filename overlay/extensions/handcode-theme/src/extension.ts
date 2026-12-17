/*---------------------------------------------------------------------------------------------
 *  The "Learn with Sumit" theme.
 *
 *  The extension contributes this theme and the bundled JetBrains Mono font. There is no
 *  runtime logic to speak of, so this file only keeps the extension alive and leaves the
 *  work to the contributed theme and configuration defaults.
 *--------------------------------------------------------------------------------------------*/

import * as vscode from 'vscode';

export function activate(context: vscode.ExtensionContext): void {
	// The theme and the font are contributed through the manifest. Nothing needs to run
	// at activation, but the extension has to be present for the contributions to be
	// registered, so the context is kept alive for the lifetime of the window.
	void context;
}

export function deactivate(): void {
	// Nothing to clean up.
}
