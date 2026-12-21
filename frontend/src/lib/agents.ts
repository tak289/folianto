/** Connection settings for AI agents (MCP clients), shown when a token is created. */

export function mcpUrl(origin: string): string {
	return `${origin.replace(/\/+$/, '')}/mcp`;
}

/** Command that registers Folianto in Claude Code. */
export function claudeCodeCommand(url: string, token: string): string {
	return `claude mcp add --transport http folianto ${url} --header "Authorization: Bearer ${token}"`;
}

/** `mcpServers` entry for clients configured with JSON (e.g. a project's `.mcp.json`). */
export function mcpJsonConfig(url: string, token: string): string {
	const config = {
		mcpServers: {
			folianto: { type: 'http', url, headers: { Authorization: `Bearer ${token}` } }
		}
	};
	return JSON.stringify(config, null, 2);
}
