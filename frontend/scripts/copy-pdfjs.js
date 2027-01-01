// Copy the files PDF.js loads at run time into static/pdfjs/, for the dev server and the build:
// decoders for scanned pages (JBIG2, JPEG 2000) and colour profiles, character maps for Asian
// text, and replacements for standard fonts that a PDF does not embed.
import { cpSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const source = dirname(require.resolve('pdfjs-dist/package.json'));
const target = join('static', 'pdfjs');

rmSync(target, { recursive: true, force: true });
for (const folder of ['wasm', 'cmaps', 'standard_fonts']) {
	cpSync(join(source, folder), join(target, folder), { recursive: true });
}
console.log(`Copied PDF.js files to ${target}`);
