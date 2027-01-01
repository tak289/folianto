import js from '@eslint/js';
import prettier from 'eslint-config-prettier';
import svelte from 'eslint-plugin-svelte';
import globals from 'globals';
import ts from 'typescript-eslint';

export default ts.config(
	js.configs.recommended,
	...ts.configs.recommended,
	...svelte.configs.recommended,
	prettier,
	...svelte.configs.prettier,
	{
		languageOptions: { globals: { ...globals.browser, ...globals.node } }
	},
	{
		files: ['**/*.svelte', '**/*.svelte.ts'],
		languageOptions: {
			parserOptions: {
				projectService: true,
				extraFileExtensions: ['.svelte'],
				parser: ts.parser
			}
		}
	},
	{
		rules: {
			// Log through src/lib/logger.ts so that messages reach the debug panel.
			'no-console': 'error',
			// Links carry query strings (resolve('/document') + '?id=…'), which this rule cannot follow.
			'svelte/no-navigation-without-resolve': 'off'
		}
	},
	{
		files: ['src/lib/logger.ts', 'src/**/*.test.ts', 'scripts/**'],
		rules: { 'no-console': 'off' }
	},
	{
		ignores: [
			'build/',
			'build-demo/',
			'.svelte-kit/',
			'coverage/',
			'static/pdfjs/',
			'src/lib/api/schema.d.ts'
		]
	}
);
