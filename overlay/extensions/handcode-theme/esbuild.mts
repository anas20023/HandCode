/*---------------------------------------------------------------------------------------------
 *  HandCode theme extension bundle.
 *
 *  The theme and the font are contributed through the manifest, so this bundle only has to
 *  exist and activate. It is bundled the same way as the other HandCode extensions so the
 *  package carries compiled JavaScript rather than TypeScript sources.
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
