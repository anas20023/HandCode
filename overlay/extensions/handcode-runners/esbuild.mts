/*---------------------------------------------------------------------------------------------
 *  HandCode runner extension bundle.
 *
 *  The runner is plain Node code with no native dependencies, so it is bundled into a
 *  single CommonJS file. `build/lib/extensions.ts` picks this script up automatically for
 *  any extension that has one, which is what puts a compiled extension into the package
 *  instead of the TypeScript sources.
 *--------------------------------------------------------------------------------------------*/
import * as path from 'node:path';
import { run } from '../esbuild-extension-common.mts';

const extensionRoot = import.meta.dirname;

await run({
	platform: 'node',
	entryPoints: {
		extension: path.join(extensionRoot, 'src', 'extension.ts'),
	},
	srcDir: path.join(extensionRoot, 'src'),
	outdir: path.join(extensionRoot, 'dist'),
}, process.argv);
