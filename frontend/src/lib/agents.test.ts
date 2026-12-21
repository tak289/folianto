import { describe, expect, it } from 'vitest';
import { claudeCodeCommand, mcpJsonConfig, mcpUrl } from './agents';

describe('agent connection settings', () => {
	it('builds the endpoint URL', () => {
		expect(mcpUrl('http://localhost:8000/')).toBe('http://localhost:8000/mcp');
	});

	it('builds a Claude Code command', () => {
		expect(claudeCodeCommand('http://h/mcp', 'fol_x')).toBe(
			'claude mcp add --transport http folianto http://h/mcp --header "Authorization: Bearer fol_x"'
		);
	});

	it('builds a JSON configuration', () => {
		expect(JSON.parse(mcpJsonConfig('http://h/mcp', 'fol_x'))).toEqual({
			mcpServers: {
				folianto: {
					type: 'http',
					url: 'http://h/mcp',
					headers: { Authorization: 'Bearer fol_x' }
				}
			}
		});
	});
});
