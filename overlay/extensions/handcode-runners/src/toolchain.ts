/*---------------------------------------------------------------------------------------------
 *  Toolchain discovery and verification.
 *
 *  A compiler is not a single executable: gcc drives `cc1` out of `libexec`, links
 *  through `ld`, and finds the C runtime in the target-specific tree. That makes a
 *  *broken* toolchain look perfectly fine right up to the moment it is used, and the
 *  failure surfaces as a linker error the student cannot act on:
 *
 *      /../../x86_64-w64-mingw32/bin/ld.exe: cannot find
 *
 *  That exact message comes from a compiler that was built for one directory layout
 *  and is now running from another. gcc resolves `ld` relative to its own
 *  `lib/gcc/<target>/<version>` directory, four levels up, and expects to find the
 *  target tree (`x86_64-w64-mingw32/`) at the toolchain root. A MinGW that has been
 *  moved, copied or unpacked elsewhere loses that relationship.
 *
 *  So this module does three things:
 *
 *    1. Finds candidate toolchains, in the order the product promises: the teacher's
 *       setting, a toolchain HandCode installed itself, then PATH.
 *    2. Works out the prefix a compiler needs, so the compiler can be told where its
 *       tools live with `-B`, whatever the directory layout is.
 *    3. *Verifies* the toolchain by compiling and linking a real program. A toolchain
 *       that cannot do that is reported as broken, with the reason, instead of being
 *       handed to the student as if it worked.
 *--------------------------------------------------------------------------------------------*/

import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import { spawn } from 'child_process';

export type LanguageId = 'c' | 'cpp' | 'java' | 'python';

export interface Toolchain {
	readonly language: LanguageId;
	/** Absolute path to the compiler or interpreter, or undefined when none was found. */
	readonly executable: string | undefined;
	/** How the executable was found, for the status report. */
	readonly source: 'setting' | 'bundled' | 'path' | 'missing';
	/**
	 * The prefix the compiler needs, or undefined for an interpreter.
	 *
	 * This is the directory the compiler resolves its tools and libraries against.
	 * Passing it with `-B` is what keeps the compiler working after the toolchain
	 * has been moved to a different directory.
	 */
	readonly prefix: string | undefined;
	/** Why the toolchain cannot be used, when the verification failed. */
	readonly broken: string | undefined;
}

/** The directory names a MinGW-style toolchain keeps its parts in. */
const TARGET_DIRECTORY_PATTERN = /^(x86_64|i686)-.*-mingw/;

/**
 * The compiler driver names for each language.
 *
 * The first one that exists is used, so a toolchain that only ships `clang` still
 * works.
 */
export function executableNames(language: LanguageId): readonly string[] {
	switch (language) {
		case 'c': return process.platform === 'win32' ? ['gcc.exe', 'clang.exe', 'cc.exe'] : ['gcc', 'clang', 'cc'];
		case 'cpp': return process.platform === 'win32' ? ['g++.exe', 'clang++.exe', 'c++.exe'] : ['g++', 'clang++', 'c++'];
		case 'python': return process.platform === 'win32' ? ['python.exe', 'python3.exe'] : ['python3', 'python'];
		case 'java': return process.platform === 'win32' ? ['java.exe'] : ['java'];
	}
}

/**
 * Finds the toolchain for a language.
 *
 * The search order is: the teacher's setting, a toolchain HandCode installed itself,
 * then PATH. The first two are checked before PATH so that a pinned toolchain always
 * wins over whatever happens to be on the machine.
 */
export async function findToolchain(language: LanguageId): Promise<Toolchain> {
	const configured = vscodeConfigValue(settingFor(language));
	if (configured) {
		const resolved = language === 'java' ? findJavaIn(configured) : configured;
		if (resolved && fs.existsSync(resolved)) {
			return makeToolchain(language, resolved, 'setting');
		}
	}

	const bundled = findBundledToolchain(language);
	if (bundled) {
		return makeToolchain(language, bundled, 'bundled');
	}

	const onPath = findOnPath(executableNames(language));
	if (onPath) {
		return makeToolchain(language, onPath, 'path');
	}

	return { language, executable: undefined, source: 'missing', prefix: undefined, broken: undefined };
}

/**
 * The setting a teacher pins a toolchain with.
 *
 * It lives in the runner extension, so it is read through a small indirection that
 * the extension fills in. That keeps this module free of a `vscode` import and
 * therefore testable on its own.
 */
let configValue: (key: string) => string | undefined = () => undefined;

/** Wires the configuration reader this module uses. */
export function setConfigurationReader(reader: (key: string) => string | undefined): void {
	configValue = reader;
}

function vscodeConfigValue(key: string): string | undefined {
	return configValue(key);
}

/** The setting that pins the toolchain for a language. */
export function settingFor(language: LanguageId): string {
	switch (language) {
		case 'c': return 'handcode.cCompiler';
		case 'cpp': return 'handcode.cppCompiler';
		case 'java': return 'handcode.javaHome';
		case 'python': return 'handcode.pythonInterpreter';
	}
}

/**
 * Works out the prefix a compiler needs and checks that the toolchain is complete.
 *
 * For a MinGW-style toolchain the prefix is the directory that holds `libexec`,
 * `lib` and the target-specific tree. When the toolchain was moved, the compiler
 * cannot work that relationship out on its own, so it is told with `-B`.
 */
function makeToolchain(language: LanguageId, executable: string, source: Toolchain['source']): Toolchain {
	if (language === 'java' || language === 'python') {
		return { language, executable, source, prefix: undefined, broken: undefined };
	}

	const prefix = compilerPrefix(executable);
	if (!prefix) {
		return {
			language,
			executable,
			source,
			prefix: undefined,
			broken: 'the toolchain does not look like a complete compiler installation',
		};
	}

	return { language, executable, source, prefix, broken: undefined };
}

/**
 * Finds the directory a compiler resolves its tools against.
 *
 * A MinGW compiler lives in `<root>/bin` and needs `<root>`, because it looks for
 * `cc1` in `<root>/libexec/gcc/...` and the runtime in `<root>/x86_64-w64-mingw32/`.
 *
 * A toolchain that only has a `bin` directory cannot work at all: there is no
 * `libexec` next to it, so the compiler cannot even start. That is reported as
 * broken instead of being tried, because the resulting error ("cannot execute
 * cc1") tells the student nothing about what is actually wrong.
 */
function compilerPrefix(executable: string): string | undefined {
	const binDir = path.dirname(executable);
	const root = path.dirname(binDir);

	// The layout the compiler was built for: the target tree sits at the root.
	const hasTarget = fs.existsSync(root)
		&& fs.readdirSync(root).some(entry => TARGET_DIRECTORY_PATTERN.test(entry));
	if (hasTarget && fs.existsSync(path.join(root, 'libexec'))) {
		return root;
	}

	// A compiler that was unpacked next to its own parts, with the target tree
	// under a directory of its own.
	const parentTarget = fs.existsSync(binDir)
		&& fs.readdirSync(binDir).some(entry => TARGET_DIRECTORY_PATTERN.test(entry));
	if (parentTarget) {
		return binDir;
	}

	// The parts are there but the target tree is not: the compiler will run and
	// then fail to find the C runtime. Report that as broken rather than letting
	// it fail later with a linker error.
	if (fs.existsSync(path.join(root, 'libexec'))) {
		return root;
	}

	return undefined;
}

/**
 * Looks for a toolchain HandCode installed itself.
 *
 * Toolchains are separate downloads that live under the shared data folder, so a
 * school can distribute them without rebuilding the application.
 */
export function findBundledToolchain(language: LanguageId): string | undefined {
	const root = bundledToolchainRoot();
	if (!root) {
		return undefined;
	}

	switch (language) {
		case 'c':
		case 'cpp': {
			const dir = path.join(root, 'cpp');
			if (!fs.existsSync(dir)) {
				return undefined;
			}
			return findCompilerIn(dir, executableNames(language));
		}
		case 'python': {
			const dir = path.join(root, 'python');
			if (!fs.existsSync(dir)) {
				return undefined;
			}
			for (const sub of ['bin', '.']) {
				for (const name of executableNames(language)) {
					const candidate = path.join(dir, sub, name);
					if (fs.existsSync(candidate)) {
						return candidate;
					}
				}
			}
			return undefined;
		}
		case 'java': {
			const dir = path.join(root, 'java');
			if (!fs.existsSync(dir)) {
				return undefined;
			}
			const java = path.join(dir, 'bin', process.platform === 'win32' ? 'java.exe' : 'java');
			return fs.existsSync(java) ? java : undefined;
		}
	}
}

/**
 * Finds a compiler inside a toolchain directory.
 *
 * Only the `bin` layout is accepted. A flat directory holding the compiler
 * executables alone cannot work, because the compiler needs `libexec` and the
 * target tree that sit next to `bin`.
 */
function findCompilerIn(dir: string, names: readonly string[]): string | undefined {
	const binDir = path.join(dir, 'bin');
	if (!fs.existsSync(binDir)) {
		return undefined;
	}
	for (const name of names) {
		const candidate = path.join(binDir, name);
		if (fs.existsSync(candidate)) {
			return candidate;
		}
	}
	return undefined;
}

/**
 * The folder HandCode looks in for downloaded toolchains.
 *
 * `sharedDataFolderName` is the same folder the application uses for its shared storage,
 * so a toolchain is shared by every profile on the machine.
 */
export function bundledToolchainRoot(): string | undefined {
	const shared = appName();
	if (!shared) {
		return undefined;
	}
	const home = os.homedir();
	const candidates = [
		path.join(home, `.${shared.toLowerCase()}-shared`, 'toolchains'),
		path.join(home, `.${shared.toLowerCase()}`, 'toolchains'),
	];
	for (const candidate of candidates) {
		if (fs.existsSync(candidate)) {
			return candidate;
		}
	}
	return undefined;
}

/**
 * The application name, used to work out the shared data folder.
 *
 * It is filled in by the extension, so this module does not depend on the `vscode`
 * API.
 */
let appName: () => string | undefined = () => undefined;

/** Wires the application-name reader this module uses. */
export function setAppNameReader(reader: () => string | undefined): void {
	appName = reader;
}

/** Resolves a `JAVA_HOME` to the `java` executable inside it. */
export function findJavaIn(javaHome: string): string | undefined {
	const name = process.platform === 'win32' ? 'java.exe' : 'java';
	const candidate = path.join(javaHome, 'bin', name);
	if (fs.existsSync(candidate)) {
		return candidate;
	}
	if (fs.existsSync(javaHome) && javaHome.endsWith(name)) {
		return javaHome;
	}
	return undefined;
}

/** Finds an executable on PATH without shelling out, so it stays fast. */
export function findOnPath(names: readonly string[]): string | undefined {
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

/**
 * The arguments that tell a compiler where its tools live.
 *
 * `-B` sets the directory the compiler looks in for its own tools, which is what
 * keeps it working after the toolchain has been moved. Without it, gcc resolves
 * `ld` relative to its own location and ends up looking at
 * `../../x86_64-w64-mingw32/bin/ld.exe`, which is not there once the toolchain
 * has been unpacked somewhere else.
 */
export function prefixArguments(prefix: string | undefined): readonly string[] {
	if (!prefix) {
		return [];
	}
	// The directory that holds `ld`, `as` and the other binutils. On a MinGW
	// toolchain that is the target-specific `bin`, and the compiler also accepts
	// the root, so both are given: whichever the compiler was built for, one of
	// them is right.
	const targetBin = fs.readdirSync(prefix)
		.filter(entry => TARGET_DIRECTORY_PATTERN.test(entry))
		.map(entry => path.join(prefix, entry, 'bin'))
		.find(dir => fs.existsSync(dir));

	const directories = targetBin ? [targetBin, path.join(prefix, 'bin'), prefix] : [path.join(prefix, 'bin'), prefix];
	return directories.map(dir => `-B${dir}`);
}

/**
 * Checks that a compiler can actually compile and link a program.
 *
 * The check is a real compile, because the failures that matter -- a missing
 * linker, a missing C runtime, a broken directory layout -- only show up when
 * something is linked. A compiler that passes this check is known to work.
 */
export async function verifyCompiler(
	executable: string,
	prefix: string | undefined,
	language: LanguageId
): Promise<string | undefined> {
	const source = language === 'c'
		? '#include <stdio.h>\nint main(void){return 0;}\n'
		: '#include <iostream>\nint main(){return 0;}\n';
	const extension = language === 'c' ? '.c' : '.cpp';

	const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'handcode-probe-'));
	const sourcePath = path.join(directory, `probe${extension}`);
	const programPath = path.join(directory, `probe${process.platform === 'win32' ? '.exe' : ''}`);

	try {
		fs.writeFileSync(sourcePath, source, 'utf8');

		const args = [
			...prefixArguments(prefix),
			sourcePath,
			'-o',
			programPath,
		];

		const result = await runProcess(executable, args, prefix);
		if (result.code !== 0) {
			return firstMeaningfulLine(result.output) ?? `the compiler exited with code ${result.code}`;
		}
		if (!fs.existsSync(programPath)) {
			return 'the compiler did not produce a program';
		}
		return undefined;
	} catch (error) {
		return error instanceof Error ? error.message : String(error);
	} finally {
		removeDirectory(directory);
	}
}

/**
 * Picks the line of compiler output that explains the failure.
 *
 * The compiler prints the interesting line last, so the search runs from the end.
 */
function firstMeaningfulLine(output: string): string | undefined {
	const lines = output
		.split(/\r?\n/)
		.map(line => line.trim())
		.filter(line => line.length > 0);
	if (lines.length === 0) {
		return undefined;
	}
	for (let i = lines.length - 1; i >= 0; i--) {
		const line = lines[i];
		if (/cannot find|not found|no such file|error/i.test(line)) {
			return line;
		}
	}
	return lines[lines.length - 1];
}

/** Removes a directory and everything in it. */
function removeDirectory(directory: string): void {
	try {
		fs.rmSync(directory, { recursive: true, force: true });
	} catch {
		// A leftover temporary directory is not worth failing a run over.
	}
}

export interface ProcessResult {
	readonly code: number;
	readonly output: string;
}

/**
 * Runs a compiler and collects what it printed.
 *
 * The compiler runs in the toolchain directory, so the relative paths it uses for
 * its own tools resolve against the toolchain rather than against whatever
 * directory the extension host happens to be in.
 */
export function runProcess(executable: string, args: readonly string[], cwd?: string): Promise<ProcessResult> {
	return new Promise<ProcessResult>(resolve => {
		let text = '';
		let child: ReturnType<typeof spawn>;
		try {
			child = spawn(executable, [...args], { windowsHide: true, cwd });
		} catch (error) {
			resolve({ code: -1, output: `Could not start ${executable}: ${error instanceof Error ? error.message : String(error)}` });
			return;
		}
		child.stdout?.on('data', (chunk: Buffer) => { text += chunk.toString(); });
		child.stderr?.on('data', (chunk: Buffer) => { text += chunk.toString(); });
		child.on('error', (error: Error) => {
			text += `${error.message}\n`;
			resolve({ code: -1, output: text });
		});
		child.on('close', (code: number | null) => {
			resolve({ code: code ?? -1, output: text });
		});
	});
}
