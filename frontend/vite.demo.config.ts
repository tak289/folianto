import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

// Build of the public demo (`make demo`): the same interface, but its requests are answered in
// the browser by src/demo/, and it lives in a folder of the documentation site.
const base = (process.env.DEMO_BASE ?? '/folianto/demo') as `/${string}`;

export default defineConfig({
	plugins: [sveltekit({ adapter: adapter({ pages: `build-demo${base}` }), paths: { base } })],
	resolve: {
		alias: {
			'#lib/api/transport.ts': fileURLToPath(
				new URL('src/demo/transport.ts', import.meta.url)
			)
		}
	},
	// SQLite finds its WebAssembly file next to its own code.
	optimizeDeps: { exclude: ['@sqlite.org/sqlite-wasm'] }
});
