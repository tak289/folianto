// Copy the Swagger UI assets into the build output, so the API documentation at /api/docs
// works without loading anything from a third-party CDN.
import { copyFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const source = dirname(require.resolve('swagger-ui-dist/package.json'));
const target = join('build', 'swagger-ui');
const files = ['swagger-ui-bundle.js', 'swagger-ui.css', 'favicon-32x32.png', 'LICENSE', 'NOTICE'];

mkdirSync(target, { recursive: true });
for (const file of files) {
	copyFileSync(join(source, file), join(target, file));
}
console.log(`Copied Swagger UI assets to ${target}`);
