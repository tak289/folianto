import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [
		sveltekit({
			// Build plain static files; the backend serves them next to the API.
			adapter: adapter()
		})
	],
	server: {
		// During development, forward API calls to the backend (`make dev-backend`).
		proxy: { '/api': 'http://127.0.0.1:8000' }
	},
	test: {
		include: ['src/**/*.test.ts'],
		coverage: {
			provider: 'v8',
			include: ['src/lib/**/*.ts'],
			exclude: ['src/lib/**/*.test.ts', 'src/lib/**/*.d.ts', 'src/lib/**/*.svelte.ts'],
			reporter: ['text', 'html', 'lcov', 'json-summary'],
			reportsDirectory: 'coverage'
		}
	}
});
