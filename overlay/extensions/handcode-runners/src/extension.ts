/*---------------------------------------------------------------------------------------------
 *  HandCode language runners.
 *
 *  HandCode ships the runner logic; the compilers and interpreters themselves are separate
 *  downloadable toolchains. This extension discovers an installed toolchain, compiles the
 *  active file when the language needs it, and runs it.
 *
 *  Compiling happens through a child process, so the compiler messages are captured
 *  reliably and end up in the HandCode output channel. The program itself then runs in a
 *  bash terminal, so the student sees the output live and can type at the program when it
 *  asks for input.
 *
 *  The terminal shell is resolved in this order:
 *    1. the `handcode.terminal.profile` setting, when it names a specific shell
 *    2. bash, looked for in Git Bash, then MSYS2, then Cygwin, then on PATH
 *    3. the shell the system would use anyway
 *
 *  HandCode registers its own bash terminal profile rather than relying on the built-in
 *  probe, because upstream marks the MSYS2 and Cygwin candidates unsafe and refuses to
 *  offer them. A registered profile is always available.
 *
 *  The toolchain is discovered in this order:
 *    1. the matching `handcode.*` setting, if the teacher has pinned one
 *    2. a toolchain HandCode installed itself under the shared data folder
 *    3. the executable on PATH
 *
 *  A toolchain is checked before it is used: the extension compiles a small program
 *  with it, so a toolchain that cannot link is reported as broken with the reason
 *  rather than failing later with a linker error the student cannot act on.
 *--------------------------------------------------------------------------------------------*/

import * as vscode from 'vscode';
import * as fs from 'fs';
import * as path from 'path';
import {
	findToolchain,
	prefixArguments,
	runProcess,
	setAppNameReader,
	setConfigurationReader,
	verifyCompiler,
	type LanguageId,
	type Toolchain,
} from './toolchain';

type ShellId = 'bash' | 'powershell' | 'system';

interface Shell {
	readonly id: ShellId;
	readonly label: string;
	readonly executable: string | undefined;
}

/**
 * Works out which shell the program should run in.
 *
 * The `handcode.terminal.profile` setting wins when it names a specific shell. Otherwise
 * bash is preferred, because a student following a course usually has the same commands
 * in front of them on any platform, and the system shell is the last resort.
 */
async function resolveShell(): Promise<Shell> {
	const configured = vscode.workspace.getConfiguration('handcode.terminal').get<string>('profile', 'auto').trim().toLowerCase();

	if (configured === 'bash') {
		return { id: 'bash', label: 'bash', executable: await findBash() };
	}
	if (configured === 'powershell') {
		const powershell = await findOnPath([process.platform === 'win32' ? 'powershell.exe' : 'pwsh']);
		return { id: 'powershell', label: 'PowerShell', executable: powershell };
	}

	const bash = await findBash();
	if (bash) {
		return { id: 'bash', label: 'bash', executable: bash };
	}
	return { id: 'system', label: 'the system shell', executable: undefined };
}

/**
 * Looks for bash in the places a Windows student is likely to have it.
 *
 * Git Bash is checked first because it ships with the Git install that most students
 * already have, and MSYS2 and Cygwin come after.
 */
async function findBash(): Promise<string | undefined> {
	if (process.platform !== 'win32') {
		return findOnPath(['bash']);
	}

	const candidates = [
		'C:\\Program Files\\Git\\bin\\bash.exe',
		'C:\\Program Files (x86)\\Git\\bin\\bash.exe',
		'C:\\msys64\\usr\\bin\\bash.exe',
		'C:\\cygwin64\\bin\\bash.exe',
		'C:\\cygwin\\bin\\bash.exe',
	];
	for (const candidate of candidates) {
		if (fs.existsSync(candidate)) {
			return candidate;
		}
	}
	return findOnPath(['bash']);
}

/** Finds an executable on PATH. */
async function findOnPath(names: readonly string[]): Promise<string | undefined> {
	const pathVar = process.env.PATH ?? '';
	const separator = process.platform === 'win32' ? ';' : ':';
	for (const dir of pathVar.split(separator)) {
		if (!dir) {
			continue;
		}
		for (const name of names) {
			const candidate = path.join(dir, name);
			try {
				fs.accessSync(candidate, fs.constants.X_OK);
				return candidate;
			} catch {
				// Not executable or not there: keep looking.
			}
		}
	}
	return undefined;
}

interface RunPlan {
	readonly language: LanguageId;
	/** Arguments that produce the program to run. */
	readonly buildArgs: readonly string[];
	/** Extension of the produced program, empty when nothing is produced. */
	readonly programExtension: string;
}

const LANGUAGE_BY_EXTENSION: Readonly<Record<string, LanguageId>> = {
	'.c': 'c',
	'.cpp': 'cpp',
	'.cc': 'cpp',
	'.cxx': 'cpp',
	'.java': 'java',
	'.py': 'python',
};

const RUNNABLE_LANGUAGES = ['c', 'cpp', 'java', 'python'];

export function activate(context: vscode.ExtensionContext): void {
	const setContext = vscode.commands.executeCommand.bind(vscode.commands, 'setContext');
	void setContext('handcode.runnableLanguages', RUNNABLE_LANGUAGES);
	void resolveShell().then(shell => setContext('handcode.terminal.shell', shell.id));

	// The toolchain module reads the configuration and the application name through
	// small readers, so that it does not need the `vscode` API itself.
	setConfigurationReader(key => vscode.workspace.getConfiguration().get<string>(key)?.trim() || undefined);
	setAppNameReader(() => vscode.env.appName);

	output = vscode.window.createOutputChannel('HandCode');
	context.subscriptions.push(output);

	context.subscriptions.push(
		vscode.commands.registerCommand('handcode.run.c', () => runActiveFile('c')),
		vscode.commands.registerCommand('handcode.run.cpp', () => runActiveFile('cpp')),
		vscode.commands.registerCommand('handcode.run.java', () => runActiveFile('java')),
		vscode.commands.registerCommand('handcode.run.python', () => runActiveFile('python')),
		vscode.commands.registerCommand('handcode.run.activeFile', () => runActiveFile(undefined)),
		vscode.commands.registerCommand('handcode.showToolchainStatus', () => showToolchainStatus()),
	);

	// HandCode offers a bash terminal that is always available. Upstream probes for bash
	// on Windows too, but it marks the MSYS2 and Cygwin candidates unsafe and drops them,
	// so a student on Windows can end up with no bash at all.
	context.subscriptions.push(
		vscode.window.registerTerminalProfileProvider('handcode.bash', {
			provideTerminalProfile: async () => {
				const shell = await resolveShell();
				const executable = shell.executable;
				if (!executable) {
					// Without a shell there is nothing to offer; the system profile
					// stays available instead.
					return undefined;
				}
				return new vscode.TerminalProfile({
					name: 'bash',
					shellPath: executable,
				});
			},
		})
	);
}

export function deactivate(): void {
	// Nothing to clean up: the runner owns no long-lived state.
}

/** The channel the runner reports compile and run results in. */
let output: vscode.OutputChannel;

/**
 * Runs the active file. `language` forces a specific runner; when it is undefined the
 * language is taken from the file extension.
 */
async function runActiveFile(language: LanguageId | undefined): Promise<void> {
	const editor = vscode.window.activeTextEditor;
	if (!editor) {
		void vscode.window.showInformationMessage('HandCode: open a file to run.');
		return;
	}

	const filePath = editor.document.uri.fsPath;
	const detected = language ?? languageOf(filePath);
	if (!detected) {
		void vscode.window.showInformationMessage(
			`HandCode: ${path.basename(filePath)} is not a runnable file. ` +
			`HandCode can run C, C++, Java and Python.`
		);
		return;
	}

	// The output channel is a virtual document, so the active editor can be the
	// channel itself once a run has happened. Falling back to the last real
	// source file keeps the command working from the terminal or the output
	// channel, which is where a student looks after a run.
	const target = resolveRunnableFile(editor, detected);
	if (!target) {
		void vscode.window.showInformationMessage(
			`HandCode: open a ${languageLabel(detected)} file to run.`
		);
		return;
	}

	const toolchain = await findToolchain(target.language);
	if (!toolchain.executable) {
		void vscode.window.showErrorMessage(
			`HandCode: no ${languageLabel(target.language)} toolchain was found. ` +
			`Install the ${languageLabel(target.language)} toolchain, or set ` +
			`${settingFor(target.language)} to point at it.`
		);
		return;
	}

	if (toolchain.broken) {
		void vscode.window.showErrorMessage(
			`HandCode: the ${languageLabel(target.language)} toolchain at ` +
			`${toolchain.executable} is not usable: ${toolchain.broken}. ` +
			`Reinstall the toolchain, or set ${settingFor(target.language)} to a working one.`
		);
		return;
	}

	await write(toolchain, target.filePath, target.language);
}

interface RunnableFile {
	readonly filePath: string;
	readonly language: LanguageId;
}

/**
 * Works out which file a run should use.
 *
 * The active editor is used when it is a real source file. Otherwise the most
 * recently opened editor that holds a file of the requested language is used,
 * so the command still works when the output channel or the terminal has the
 * focus.
 */
function resolveRunnableFile(editor: vscode.TextEditor, language: LanguageId): RunnableFile | undefined {
	const activePath = editor.document.uri.fsPath;
	if (editor.document.uri.scheme === 'file' && languageOf(activePath) === language) {
		return { filePath: activePath, language };
	}

	for (const candidate of vscode.window.tabGroups.all
		.flatMap(group => group.tabs)
		.slice()
		.reverse()) {
		const input = candidate.input as { uri?: vscode.Uri } | undefined;
		const uri = input?.uri;
		if (!uri || uri.scheme !== 'file') {
			continue;
		}
		const candidatePath = uri.fsPath;
		if (languageOf(candidatePath) === language) {
			return { filePath: candidatePath, language };
		}
	}

	return undefined;
}

/**
 * Checks that the toolchain works, once per toolchain.
 *
 * The check is a real compile, so it costs a moment the first time a language is
 * used and nothing after that.
 */
const verified = new Map<string, string | undefined>();

async function verify(toolchain: Toolchain): Promise<string | undefined> {
	const key = toolchain.executable ?? '';
	const cached = verified.get(key);
	if (cached !== undefined) {
		return cached;
	}
	const problem = await verifyCompiler(toolchain.executable as string, toolchain.prefix, toolchain.language);
	verified.set(key, problem);
	return problem;
}

async function write(
	toolchain: Toolchain,
	filePath: string,
	language: LanguageId
): Promise<void> {
	const plan = buildPlan(language);
	const executable = toolchain.executable as string;
	const name = path.basename(filePath);

	output.show(true);
	output.appendLine(`--- HandCode: run ${name} ---`);

	if (language === 'java') {
		// `java Source.java` compiles and runs in one step, so the program output is
		// already part of the result.
		const result = await runProcess(executable, [filePath]);
		report(name, result);
		if (result.code === 0) {
			output.appendLine(`HandCode: ${name} finished.`);
		}
		return;
	}

	if (language === 'python') {
		const result = await runProcess(executable, [filePath]);
		report(name, result);
		await runProgram(executable, [filePath], name);
		return;
	}

	// C and C++ need a separate compile step, then the produced program runs.
	const problem = await verify(toolchain);
	if (problem) {
		output.appendLine(`HandCode: the ${languageLabel(language)} toolchain at ${executable} is not usable.`);
		output.appendLine(`HandCode: ${problem}`);
		void vscode.window.showErrorMessage(
			`HandCode: the ${languageLabel(language)} toolchain is not usable: ${problem}. ` +
			`Reinstall the toolchain, or set ${settingFor(language)} to a working one.`
		);
		return;
	}

	const programPath = path.join(
		path.dirname(filePath),
		`${path.basename(filePath, path.extname(filePath))}${plan.programExtension}`
	);

	// `-B` tells the compiler where its own tools live. Without it a compiler that
	// was moved to a different folder looks for its linker at a relative path that
	// no longer exists, and the run fails with
	// "/../../x86_64-w64-mingw32/bin/ld.exe: cannot find".
	const compiled = await runProcess(
		executable,
		[...prefixArguments(toolchain.prefix), ...plan.buildArgs, filePath, '-o', programPath],
		toolchain.prefix
	);
	if (compiled.code !== 0) {
		report(name, compiled);
		void vscode.window.showErrorMessage(`HandCode: ${name} did not compile. See the HandCode output for the compiler messages.`);
		return;
	}

	report(name, compiled);
	await runProgram(programPath, [], name);
}

/**
 * Runs the program in a bash terminal.
 *
 * The program is started inside the terminal rather than as a child process, so the
 * student sees the output live and can type at the program when it asks for input.
 */
async function runProgram(executable: string, args: readonly string[], name: string): Promise<void> {
	const shell = await resolveShell();
	const terminal = shell.executable
		? vscode.window.createTerminal({ name: `HandCode: ${name}`, shellPath: shell.executable })
		: vscode.window.createTerminal(`HandCode: ${name}`);
	terminal.show(true);

	const command = [quoteForShell(executable, shell.id), ...args.map(a => quoteForShell(a, shell.id))].join(' ');
	await terminal.sendText(command, true);
	output.appendLine(`HandCode: ${name} is running in ${shell.label}.`);
}

/** Quotes a path so a shell treats it as one argument. */
function quoteForShell(value: string, shell: ShellId): string {
	if (shell === 'powershell') {
		return `'${value.replace(/'/g, "''")}'`;
	}
	return `"${value.replace(/(["\\$`])/g, '\\$1')}"`;
}

/** Writes a result to the output channel and tells the student how it went. */
function report(name: string, result: { readonly code: number; readonly output: string }): void {
	if (result.output.trim()) {
		output.append(result.output.endsWith('\n') ? result.output : `${result.output}\n`);
	}
	if (result.code === 0) {
		void vscode.window.showInformationMessage(`HandCode: ${name} ran successfully.`);
	} else {
		output.appendLine(`HandCode: ${name} exited with code ${result.code}.`);
	}
}

function buildPlan(language: LanguageId): RunPlan {
	switch (language) {
		case 'c':
			return { language, buildArgs: ['-std=c11', '-Wall', '-g'], programExtension: '.exe' };
		case 'cpp':
			return { language, buildArgs: ['-std=c++17', '-Wall', '-g'], programExtension: '.exe' };
		case 'java':
			return { language, buildArgs: [], programExtension: '.class' };
		case 'python':
			return { language, buildArgs: [], programExtension: '' };
	}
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

/** Reports which toolchains are available and where they were found. */
async function showToolchainStatus(): Promise<void> {
	const lines: string[] = [];
	for (const language of RUNNABLE_LANGUAGES) {
		const toolchain = await findToolchain(language as LanguageId);
		if (!toolchain.executable) {
			lines.push(`${languageLabel(language as LanguageId)}: not found -- set ${settingFor(language as LanguageId)}`);
			continue;
		}
		if (toolchain.broken) {
			lines.push(`${languageLabel(language as LanguageId)}: ${toolchain.executable} (${toolchain.source}) -- broken: ${toolchain.broken}`);
			continue;
		}
		if (toolchain.language === 'c' || toolchain.language === 'cpp') {
			const problem = await verify(toolchain);
			lines.push(problem
				? `${languageLabel(language as LanguageId)}: ${toolchain.executable} (${toolchain.source}) -- broken: ${problem}`
				: `${languageLabel(language as LanguageId)}: ${toolchain.executable} (${toolchain.source})`);
			continue;
		}
		lines.push(`${languageLabel(language as LanguageId)}: ${toolchain.executable} (${toolchain.source})`);
	}
	void vscode.window.showInformationMessage(`HandCode toolchains\n${lines.join('\n')}`);
}
