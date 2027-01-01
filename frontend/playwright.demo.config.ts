import { defineConfig, devices } from '@playwright/test';

// Browser test of the demo as it is published (`make demo test-demo`): only static files.
const port = Number(process.env.E2E_PORT ?? 8766);

export default defineConfig({
	testDir: 'e2e-demo',
	timeout: 60_000,
	forbidOnly: !!process.env.CI,
	retries: process.env.CI ? 1 : 0,
	reporter: 'list',
	use: {
		baseURL: `http://127.0.0.1:${port}/folianto/demo/`,
		trace: 'retain-on-failure',
		launchOptions: { executablePath: process.env.CHROMIUM || undefined }
	},
	projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
	webServer: {
		command: `python3 -m http.server ${port} --bind 127.0.0.1 --directory build-demo`,
		url: `http://127.0.0.1:${port}/folianto/demo/`,
		reuseExistingServer: false,
		stderr: 'ignore'
	}
});
