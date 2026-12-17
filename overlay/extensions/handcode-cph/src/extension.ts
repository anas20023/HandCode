/*---------------------------------------------------------------------------------------------
 *  HandCode competitive programming (CPH) helpers.
 *
 *  A student solving a contest problem needs four things: a file to write the answer in, a
 *  test input, the output the judge expects, and a way to check the two against each other.
 *  This extension provides exactly that.
 *
 *  The toolchain discovery is deliberately the same as the one in `handcode-runners`: the
 *  teacher's setting, then a toolchain HandCode installed under the shared data folder, then
 *  the executable on PATH. A CPH run therefore uses the same compiler a plain run would.
 *
 *  Output is compared the way a judge compares it: trailing whitespace on every line is
 *  ignored and a missing final newline is not a difference. Anything else is a real
 *  mismatch and the report names the first line that differs.
 *--------------------------------------------------------------------------------------------*/

import * as vscode from 'vscode';
import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import { spawn } from 'child_process';
import { CphTreeProvider } from './cphView';
import {
	findToolchain,
	prefixArguments,
	setAppNameReader,
	setConfigurationReader,
	type LanguageId,
	type Toolchain,
} from '../../handcode-runners/src/toolchain';

const LANGUAGE_BY_EXTENSION: Readonly<Record<string, LanguageId>> = {
	'.c': 'c',
	'.cpp': 'cpp',
	'.cc': 'cpp',
	'.cxx': 'cpp',
	'.java': 'java',
	'.py': 'python',
};

/** Where the attached test files of the active problem are remembered. */
interface TestFiles {
	readonly input: string | undefined;
	readonly expected: string | undefined;
}

export function activate(context: vscode.ExtensionContext): void {
	// The toolchain module reads the configuration and the application name through
	// small readers, so that it does not need the `vscode` API itself.
	setConfigurationReader(key => vscode.workspace.getConfiguration().get<string>(key)?.trim() || undefined);
	setAppNameReader(() => vscode.env.appName);

	output = vscode.window.createOutputChannel('HandCode CPH');
	context.subscriptions.push(output);

	// The CPH panel lives in the Activity Bar, next to Source Control, so the student
	// can see which test cases pass without leaving the editor. The tree view is created
	// eagerly so the panel is ready as soon as the extension activates.
	treeProvider = new CphTreeProvider();
	context.subscriptions.push(
		vscode.window.createTreeView('handcode.cph.view', {
			treeDataProvider: treeProvider,
			showCollapseAll: false,
		}),
	);

	context.subscriptions.push(
		vscode.commands.registerCommand('handcode.cph.newProblem', () => newProblem()),
		vscode.commands.registerCommand('handcode.cph.setInput', () => setTestFile('input')),
		vscode.commands.registerCommand('handcode.cph.setExpected', () => setTestFile('expected')),
		vscode.commands.registerCommand('handcode.cph.run', () => runTest()),
		vscode.commands.registerCommand('handcode.cph.runAll', () => runTest()),
		vscode.commands.registerCommand('handcode.cph.clearTest', () => clearTestFiles()),
	);
}

export function deactivate(): void {
	// Nothing to clean up: the CPH extension owns no long-lived state.
}

let output: vscode.OutputChannel;
let treeProvider: CphTreeProvider;

/**
 * Creates a problem file to write the answer in.
 *
 * The file is named after the problem number, because that is how a contest sheet refers to
 * it. The number is asked for rather than guessed, since HandCode cannot know which problem
 * the student is on.
 */
async function newProblem(): Promise<void> {
	const number = await vscode.window.showInputBox({
		title: 'HandCode CPH: problem number',
		prompt: 'Which problem is this? Enter the problem number.',
		placeHolder: '1',
		validateInput: value => {
			const trimmed = value.trim();
			if (!trimmed) {
				return 'Enter the problem number.';
			}
			if (!/^[A-Za-z0-9_-]+$/.test(trimmed)) {
				return 'Use letters, digits, dashes or underscores only.';
			}
			return undefined;
		},
	});
	if (number === undefined) {
		return;
	}

	const problem = number.trim();
	const folder = vscode.workspace.workspaceFolders?.[0];
	if (!folder) {
		void vscode.window.showInformationMessage('HandCode CPH: open a folder first, so the problem file has somewhere to go.');
		return;
	}

	const target = vscode.Uri.joinPath(folder.uri, `problem${problem}.cpp`);
	if (fs.existsSync(target.fsPath)) {
		void vscode.window.showInformationMessage(`HandCode CPH: ${path.basename(target.fsPath)} already exists.`);
		return;
	}

	const template = [
		`// Problem ${problem}`,
		'//',
		'// Read the input with cin, write the answer with cout.',
		'#include <iostream>',
		'',
		'using namespace std;',
		'',
		'int main() {',
		'\treturn 0;',
		'}',
		'',
	].join('\n');

	await vscode.workspace.fs.writeFile(target, Buffer.from(template, 'utf8'));
	await vscode.window.showTextDocument(target);
	void vscode.window.showInformationMessage(`HandCode CPH: created ${path.basename(target.fsPath)}.`);
}

/**
 * Attaches a test input or expected output file to the active problem.
 *
 * The chosen file is remembered next to the problem file itself, so the association
 * survives closing and reopening the workspace.
 */
async function setTestFile(kind: 'input' | 'expected'): Promise<void> {
	const editor = vscode.window.activeTextEditor;
	if (!editor) {
		void vscode.window.showInformationMessage('HandCode CPH: open the problem file first.');
		return;
	}

	const current = readTestFiles(editor.document.uri);
	const label = kind === 'input' ? 'test input' : 'expected output';

	const picked = await vscode.window.showOpenDialog({
		title: `HandCode CPH: choose the ${label} file`,
		openLabel: `Use as ${label}`,
	});
	if (!picked || picked.length === 0) {
		return;
	}

	const chosen = picked[0].fsPath;
	const updated: TestFiles = kind === 'input'
		? { input: chosen, expected: current.expected }
		: { input: current.input, expected: chosen };

	await writeTestFiles(editor.document.uri, updated);
	void vscode.window.showInformationMessage(`HandCode CPH: ${label} set to ${path.basename(chosen)}.`);
}

/** Forgets the attached test files of the active problem. */
async function clearTestFiles(): Promise<void> {
	const editor = vscode.window.activeTextEditor;
	if (!editor) {
		void vscode.window.showInformationMessage('HandCode CPH: open the problem file first.');
		return;
	}

	await writeTestFiles(editor.document.uri, { input: undefined, expected: undefined });
	void vscode.window.showInformationMessage('HandCode CPH: test files cleared.');
}

/**
 * Runs the solution against the attached test and compares the answer with the expected one.
 *
 * The program runs as a child process with the test input piped into its standard input,
 * because a judge does the same. The output is compared line by line and the result is
 * reported as a pass or a fail.
 */
async function runTest(): Promise<void> {
	const editor = vscode.window.activeTextEditor;
	if (!editor) {
		void vscode.window.showInformationMessage('HandCode CPH: open the problem file first.');
		return;
	}

	const problemPath = editor.document.uri.fsPath;
	const language = languageOf(problemPath);
	if (!language) {
		void vscode.window.showInformationMessage(
			`HandCode CPH: ${path.basename(problemPath)} is not a runnable file. ` +
			`HandCode can run C, C++, Java and Python.`
		);
		return;
	}

	const files = readTestFiles(editor.document.uri);
	if (!files.input) {
		void vscode.window.showInformationMessage('HandCode CPH: no test input file is attached. Run "Set Test Input File" first.');
		return;
	}
	if (!files.expected) {
		void vscode.window.showInformationMessage('HandCode CPH: no expected output file is attached. Run "Set Expected Output File" first.');
		return;
	}

	const toolchain = await findToolchain(language);
	if (!toolchain.executable) {
		void vscode.window.showErrorMessage(
			`HandCode CPH: no ${languageLabel(language)} toolchain was found. ` +
			`Install the ${languageLabel(language)} toolchain, or set ${settingFor(language)} to point at it.`
		);
		return;
	}
	if (toolchain.broken) {
		void vscode.window.showErrorMessage(
			`HandCode CPH: the ${languageLabel(language)} toolchain at ${toolchain.executable} ` +
			`is not usable: ${toolchain.broken}. Reinstall the toolchain, or set ` +
			`${settingFor(language)} to a working one.`
		);
		return;
	}

	output.show(true);
	output.appendLine(`--- HandCode CPH: run ${path.basename(problemPath)} ---`);

	const built = await build(toolchain, language, problemPath);
	if (built.code !== 0) {
		if (built.output.trim()) {
			output.append(built.output.endsWith('\n') ? built.output : `${built.output}\n`);
		}
		void vscode.window.showErrorMessage(`HandCode CPH: ${path.basename(problemPath)} did not compile. See the HandCode CPH output for the compiler messages.`);
		return;
	}

	const input = fs.readFileSync(files.input, 'utf8');
	const expected = fs.readFileSync(files.expected, 'utf8');
	const timeoutMs = timeoutSeconds() * 1000;

	if (!built.program) {
		void vscode.window.showErrorMessage(`HandCode CPH: ${path.basename(problemPath)} could not be prepared for running.`);
		return;
	}

	const run = await runWithInput(built.program, built.runArgs, input, timeoutMs);

	if (run.timedOut) {
		void vscode.window.showErrorMessage(`HandCode CPH: ${path.basename(problemPath)} did not finish within ${timeoutSeconds()} seconds.`);
		return;
	}
	if (run.code !== 0) {
		output.appendLine(`HandCode CPH: the program exited with code ${run.code}.`);
		void vscode.window.showErrorMessage(`HandCode CPH: ${path.basename(problemPath)} exited with code ${run.code}. See the HandCode CPH output.`);
		return;
	}

	const actual = run.output;
	const difference = compare(expected, actual);
	if (!difference) {
		output.appendLine('HandCode CPH: PASS');
		treeProvider.setResults([{
			name: path.basename(files.input),
			passed: true,
		}]);
		void vscode.window.showInformationMessage(`HandCode CPH: PASS -- ${path.basename(problemPath)} matched the expected output.`);
		return;
	}

	output.appendLine('HandCode CPH: FAIL');
	output.appendLine(difference);
	treeProvider.setResults([{
		name: path.basename(files.input),
		passed: false,
		detail: difference,
	}]);
	void vscode.window.showErrorMessage(`HandCode CPH: FAIL -- ${path.basename(problemPath)} did not match the expected output.`);
}

interface BuildResult {
	readonly code: number;
	readonly output: string;
	/**
	 * The program to run, and the arguments to run it with.
	 *
	 * For C and C++ this is the compiled program, not the compiler, so the
	 * solution is executed exactly as it was built.
	 */
	readonly program: string | undefined;
	readonly runArgs: readonly string[];
}

/**
 * Compiles the solution when the language needs it, and works out how to run it.
 *
 * Python runs straight from the source file, Java is run through the single-file source
 * launcher, and C and C++ are compiled to a program next to the source.
 */
async function build(toolchain: Toolchain, language: LanguageId, filePath: string): Promise<BuildResult> {
	const executable = toolchain.executable as string;
	switch (language) {
		case 'python':
			return { code: 0, output: '', program: executable, runArgs: [filePath] };
		case 'java':
			return { code: 0, output: '', program: executable, runArgs: [filePath] };
		case 'c':
		case 'cpp': {
			const flags = language === 'c' ? ['-std=c11', '-Wall', '-g'] : ['-std=c++17', '-Wall', '-g'];
			const programPath = path.join(
				path.dirname(filePath),
				`${path.basename(filePath, path.extname(filePath))}${process.platform === 'win32' ? '.exe' : ''}`
			);
			// `-B` tells the compiler where its own tools live. Without it a compiler
			// that was moved to a different folder looks for its linker at a relative
			// path that no longer exists, and the compile fails with
			// "/../../x86_64-w64-mingw32/bin/ld.exe: cannot find".
			const compiled = await runProcess(
				executable,
				[...prefixArguments(toolchain.prefix), ...flags, filePath, '-o', programPath],
				toolchain.prefix
			);
			return { code: compiled.code, output: compiled.output, program: programPath, runArgs: [] };
		}
	}
}

interface RunResult {
	readonly code: number;
	readonly output: string;
	readonly timedOut: boolean;
}

/**
 * Runs a program with the test input on its standard input.
 *
 * This is how a judge runs a submission, so the student sees the same behaviour they will
 * get on the contest day.
 */
function runWithInput(
	executable: string,
	args: readonly string[],
	input: string,
	timeoutMs: number
): Promise<RunResult> {
	return new Promise<RunResult>(resolve => {
		let text = '';
		let settled = false;
		let timedOut = false;
		let child: ReturnType<typeof spawn>;

		try {
			child = spawn(executable, [...args], { windowsHide: true });
		} catch (error) {
			resolve({ code: -1, output: `Could not start ${executable}: ${error instanceof Error ? error.message : String(error)}`, timedOut: false });
			return;
		}

		const timer = setTimeout(() => {
			timedOut = true;
			child.kill();
		}, timeoutMs);

		const finish = (code: number): void => {
			if (settled) {
				return;
			}
			settled = true;
			clearTimeout(timer);
			resolve({ code, output: text, timedOut });
		};

		child.stdout?.on('data', (chunk: Buffer) => { text += chunk.toString(); });
		child.stderr?.on('data', (chunk: Buffer) => { text += chunk.toString(); });
		child.on('error', (error: Error) => {
			text += `${error.message}\n`;
			finish(-1);
		});
		child.on('close', (code: number | null) => finish(code ?? -1));

		// A program that never reads its input should not be blocked by the pipe, so
		// a write error ends the write and not the run.
		child.stdin?.on('error', () => { /* the program closed stdin: that is fine */ });
		try {
			child.stdin?.end(input);
		} catch {
			// The program already finished; the exit code is what matters.
		}
	});
}

/**
 * Compares the program output with the expected output the way a judge would.
 *
 * Trailing whitespace on a line and a missing final newline are not differences. The first
 * line that really differs is reported, with the line number, so the student knows where
 * to look.
 */
function compare(expected: string, actual: string): string | undefined {
	const expectedLines = normalise(expected);
	const actualLines = normalise(actual);

	for (let i = 0; i < Math.max(expectedLines.length, actualLines.length); i++) {
		const expectedLine = expectedLines[i];
		const actualLine = actualLines[i];
		if (expectedLine === actualLine) {
			continue;
		}

		const details = [
			`HandCode CPH: the output differs at line ${i + 1}.`,
			`  expected: ${expectedLine === undefined ? '(no line)' : JSON.stringify(expectedLine)}`,
			`  actual:   ${actualLine === undefined ? '(no line)' : JSON.stringify(actualLine)}`,
		];
		if (expectedLines.length !== actualLines.length) {
			details.push(`  the expected output has ${expectedLines.length} line(s), the program printed ${actualLines.length}.`);
		}
		return details.join('\n');
	}

	return undefined;
}

/** Splits text into lines, dropping trailing whitespace and the final empty line. */
function normalise(text: string): string[] {
	const lines = text.replace(/\r\n/g, '\n').split('\n');
	while (lines.length > 0 && lines[lines.length - 1].trim() === '') {
		lines.pop();
	}
	return lines.map(line => line.replace(/[ \t]+$/, ''));
}

/** Runs a compiler and collects what it printed. */
function runProcess(executable: string, args: readonly string[], cwd?: string): Promise<BuildResult> {
	return new Promise<BuildResult>(resolve => {
		let text = '';
		let child: ReturnType<typeof spawn>;
		try {
			child = spawn(executable, [...args], { windowsHide: true, cwd });
		} catch (error) {
			resolve({ code: -1, output: `Could not start ${executable}: ${error instanceof Error ? error.message : String(error)}`, program: undefined, runArgs: [] });
			return;
		}
		child.stdout?.on('data', (chunk: Buffer) => { text += chunk.toString(); });
		child.stderr?.on('data', (chunk: Buffer) => { text += chunk.toString(); });
		child.on('error', (error: Error) => {
			text += `${error.message}\n`;
			resolve({ code: -1, output: text, program: undefined, runArgs: [] });
		});
		child.on('close', (code: number | null) => {
			resolve({ code: code ?? -1, output: text, program: undefined, runArgs: [] });
		});
	});
}

/** The folder the attached test files are remembered in. */
function testFilesDirectory(): string | undefined {
	const shared = vscode.env.appName;
	if (!shared) {
		return undefined;
	}
	return path.join(os.homedir(), `.${shared.toLowerCase()}`, 'cph');
}

/**
 * Reads the test files attached to a problem.
 *
 * The attachment is stored in a small JSON file named after the problem, so each problem
 * keeps its own test files and the association survives a restart.
 */
function readTestFiles(problemUri: vscode.Uri): TestFiles {
	const directory = testFilesDirectory();
	if (!directory) {
		return { input: undefined, expected: undefined };
	}

	const store = path.join(directory, `${hashName(problemUri.fsPath)}.json`);
	try {
		const parsed = JSON.parse(fs.readFileSync(store, 'utf8')) as Partial<TestFiles>;
		return { input: parsed.input, expected: parsed.expected };
	} catch {
		// No attachment yet, or the file is unreadable: start fresh.
		return { input: undefined, expected: undefined };
	}
}

/** Writes the test files attached to a problem. */
async function writeTestFiles(problemUri: vscode.Uri, files: TestFiles): Promise<void> {
	const directory = testFilesDirectory();
	if (!directory) {
		return;
	}

	await vscode.workspace.fs.createDirectory(vscode.Uri.file(directory));
	const store = path.join(directory, `${hashName(problemUri.fsPath)}.json`);
	await vscode.workspace.fs.writeFile(
		vscode.Uri.file(store),
		Buffer.from(JSON.stringify(files, undefined, '\t'), 'utf8')
	);
}

/** Turns a file path into a name that is safe to use as a file name. */
function hashName(value: string): string {
	let hash = 0;
	for (let i = 0; i < value.length; i++) {
		hash = ((hash << 5) - hash + value.charCodeAt(i)) | 0;
	}
	const safeName = path.basename(value).replace(/[^A-Za-z0-9._-]/g, '_');
	return `${safeName}-${(hash >>> 0).toString(16)}`;
}

function timeoutSeconds(): number {
	return vscode.workspace.getConfiguration('handcode.cph').get<number>('runTimeoutSeconds', 10);
}

function languageOf(filePath: string): LanguageId | undefined {
	return LANGUAGE_BY_EXTENSION[path.extname(filePath).toLowerCase()];
}

function languageLabel(language: LanguageId): string {
	switch (language) {
		case 'c': return 'C';
		case 'cpp': return 'C++';
		case 'java': return 'Java';
		case 'python': return 'Python';
	}
}

function settingFor(language: LanguageId): string {
	switch (language) {
		case 'c': return 'handcode.cCompiler';
		case 'cpp': return 'handcode.cppCompiler';
		case 'java': return 'handcode.javaHome';
		case 'python': return 'handcode.pythonInterpreter';
	}
}
