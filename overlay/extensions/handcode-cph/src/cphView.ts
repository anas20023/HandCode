/*---------------------------------------------------------------------------------------------
 *  The HandCode CPH panel.
 *
 *  The panel is a tree view in the Activity Bar, next to Source Control. It shows the test
 *  cases of the active problem, whether each one passed, and a way to run them all.
 *
 *  The tree is deliberately small: one group for the problem, and one item per test case.
 *  A student solving a contest problem wants to see, at a glance, which cases pass and
 *  which one to look at next.
 *--------------------------------------------------------------------------------------------*/

import * as vscode from 'vscode';
import * as path from 'path';

/** The result of running one test case. */
export interface TestCaseResult {
	/** The name of the test case, usually its input file name. */
	readonly name: string;
	/** Whether the answer matched the expected output. */
	readonly passed: boolean;
	/** What differed, when the test failed. */
	readonly detail?: string;
}

/** The kind of node in the CPH tree. */
export type CphNode =
	| { readonly kind: 'problem'; readonly name: string; readonly results: readonly TestCaseResult[] }
	| { readonly kind: 'test'; readonly result: TestCaseResult };

/**
 * The tree data provider behind the CPH panel.
 *
 * The results are pushed in by the extension whenever a run finishes, so the panel always
 * shows the outcome of the most recent run.
 */
export class CphTreeProvider implements vscode.TreeDataProvider<CphNode> {
	private readonly changeEmitter = new vscode.EventEmitter<CphNode | undefined>();
	readonly onDidChangeTreeData = this.changeEmitter.event;

	private results: readonly TestCaseResult[] = [];

	/** Replaces the shown results and refreshes the panel. */
	setResults(results: readonly TestCaseResult[]): void {
		this.results = results;
		this.changeEmitter.fire(undefined);
	}

	/** Clears the panel, for instance when the active file stops being a problem. */
	clear(): void {
		this.setResults([]);
	}

	getTreeItem(node: CphNode): vscode.TreeItem {
		if (node.kind === 'problem') {
			const item = new vscode.TreeItem(
				node.name,
				vscode.TreeItemCollapsibleState.Expanded
			);
			item.iconPath = new vscode.ThemeIcon('beaker');
			item.contextValue = 'cph.problem';
			return item;
		}

		const item = new vscode.TreeItem(
			node.result.name,
			vscode.TreeItemCollapsibleState.None
		);
		item.description = node.result.passed ? 'passed' : 'failed';
		item.iconPath = new vscode.ThemeIcon(
			node.result.passed ? 'pass' : 'error',
			new vscode.ThemeColor(
				node.result.passed ? 'testing.iconPassed' : 'testing.iconFailed'
			)
		);
		item.tooltip = node.result.detail ?? (node.result.passed ? 'passed' : 'failed');
		item.contextValue = 'cph.test';
		return item;
	}

	getChildren(node?: CphNode): CphNode[] {
		if (!node) {
			if (this.results.length === 0) {
				return [];
			}
			return [{
				kind: 'problem',
				name: 'CPH Judge: Results',
				results: this.results,
			}];
		}

		if (node.kind !== 'problem') {
			return [];
		}

		return node.results.map(result => ({ kind: 'test' as const, result }));
	}
}

/** The name of the problem shown at the top of the panel. */
export function problemName(filePath: string): string {
	return path.basename(filePath);
}
