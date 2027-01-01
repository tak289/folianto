import { defineConfig, devices } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

// End-to-end smoke test against the built frontend served by the backend. Needs PostgreSQL
// and an empty database whose name ends in _e2e (see CONTRIBUTING.md).
const port = Number(process.env.E2E_PORT ?? 8765);
export const library = process.env.E2E_LIBRARY ?? join(tmpdir(), 'folianto-e2e-library');

export const setupCode = 'e2e-setup-code';

export default defineConfig({
	testDir: 'e2e',
	timeout: 60_000,
	forbidOnly: !!process.env.CI,
	retries: process.env.CI ? 1 : 0,
	reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
	use: {
		baseURL: `http://127.0.0.1:${port}`,
		trace: 'retain-on-failure'
	},
	projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
	webServer: {
		command: 'e2e/serve.sh',
		url: `http://127.0.0.1:${port}/api/v1/health`,
		timeout: 120_000,
		reuseExistingServer: false,
		stdout: process.env.CI ? 'pipe' : 'ignore',
		env: {
			FOLIANTO_DATABASE_URL:
				process.env.E2E_DATABASE_URL ??
				'postgresql+psycopg://folianto:folianto@localhost:5432/folianto_e2e',
			FOLIANTO_STATIC_DIR: join(import.meta.dirname, 'build'),
			FOLIANTO_HOST: '127.0.0.1',
			FOLIANTO_PORT: String(port),
			FOLIANTO_SETUP_CODE: setupCode,
			E2E_LIBRARY: library
		}
	}
});
