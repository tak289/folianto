<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { api, call, type ApiToken, type CreatedToken } from '#lib/api/client.ts';
	import { claudeCodeCommand, mcpJsonConfig, mcpUrl } from '#lib/agents.ts';
	import { formatDate } from '#lib/format.ts';
	import { getLogger } from '#lib/logger.ts';
	import { session, setUser } from '#lib/session.svelte.ts';
	import { THEMES, themeController, type Theme } from '#lib/theme.ts';

	const log = getLogger('tokens');
	const endpoint = mcpUrl(location.origin);

	let tokens = $state<ApiToken[]>([]);
	let tokenName = $state('');
	let tokenDays = $state('90');
	let created = $state<CreatedToken | null>(null);
	let tokenError = $state('');

	async function loadTokens(): Promise<void> {
		tokens = await call(api.GET('/api/v1/session/tokens'));
	}

	async function createToken(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		tokenError = '';
		try {
			created = await call(
				api.POST('/api/v1/session/tokens', {
					body: {
						name: tokenName,
						scopes: ['documents:read'],
						expires_days: tokenDays ? Number(tokenDays) : null
					}
				})
			);
			log.info(`token “${tokenName}” created`);
			tokenName = '';
			await loadTokens();
		} catch (cause) {
			tokenError = cause instanceof Error ? cause.message : String(cause);
		}
	}

	async function revoke(token: ApiToken): Promise<void> {
		if (!confirm(`Revoke the token “${token.name}”? Agents using it lose access at once.`))
			return;
		await call(
			api.DELETE('/api/v1/session/tokens/{token_id}', {
				params: { path: { token_id: token.id } }
			})
		);
		log.info(`token “${token.name}” revoked`);
		await loadTokens();
	}

	void loadTokens();

	const themeLabels: Record<Theme, string> = {
		system: 'Same as the browser',
		light: 'Light',
		dark: 'Dark'
	};
	let theme = $state<Theme>(session.user?.theme ?? themeController().theme);
	let themeError = $state('');

	async function chooseTheme(): Promise<void> {
		themeError = '';
		const previous = themeController().theme;
		themeController().set(theme);
		try {
			session.user = await call(api.PUT('/api/v1/session/preferences', { body: { theme } }));
		} catch (cause) {
			themeError = cause instanceof Error ? cause.message : String(cause);
			theme = previous;
			themeController().set(previous);
		}
	}

	let current = $state('');
	let next = $state('');
	let revokeTokens = $state(true);
	let error = $state('');

	async function submit(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		error = '';
		try {
			await call(
				api.PUT('/api/v1/session/password', {
					body: {
						current_password: current,
						new_password: next,
						revoke_tokens: revokeTokens
					}
				})
			);
			// Changing the password ends all sessions, so log in again.
			setUser(null);
			await goto(resolve('/login'));
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
		}
	}
</script>

<main>
	<h1>Account</h1>
	{#if session.user}
		<p>
			Logged in as <strong>{session.user.username}</strong>{#if session.user.is_admin}
				(administrator){/if}.
			{#if session.user.groups.length}Groups: {session.user.groups
					.map((g) => g.name)
					.join(', ')}.{/if}
		</p>
	{/if}
	<h2>Appearance</h2>
	<fieldset class="themes">
		<legend>Colour theme</legend>
		{#each THEMES as value (value)}
			<label>
				<input
					type="radio"
					name="theme"
					{value}
					bind:group={theme}
					onchange={chooseTheme}
				/>
				{themeLabels[value]}
			</label>
		{/each}
	</fieldset>
	<p class="muted">
		“Same as the browser” follows the light or dark setting of your browser or system.
	</p>
	{#if themeError}<p role="alert">{themeError}</p>{/if}

	<h2>Access tokens for agents</h2>
	<p>
		AI agents and scripts read your libraries with a personal access token through the MCP
		endpoint <code>{endpoint}</code> or the API. A token can only read what you can read, and cannot
		change anything.
	</p>
	{#if created}
		<div class="created">
			<p><strong>Copy the token now; it is not shown again.</strong></p>
			<pre>{created.token}</pre>
			<p>Claude Code:</p>
			<pre>{claudeCodeCommand(endpoint, created.token)}</pre>
			<p>Other MCP clients (JSON configuration):</p>
			<pre>{mcpJsonConfig(endpoint, created.token)}</pre>
			<button class="secondary" onclick={() => (created = null)}>Done</button>
		</div>
	{/if}
	<table>
		<thead>
			<tr>
				<th>Name</th><th>Token</th><th>Created</th><th>Expires</th><th>Last used</th><th
				></th>
			</tr>
		</thead>
		<tbody>
			{#each tokens as token (token.id)}
				<tr>
					<td>{token.name}</td>
					<td data-label="Token"><code>{token.prefix}…</code></td>
					<td data-label="Created">{formatDate(token.created_at)}</td>
					<td data-label="Expires">
						{token.expires_at ? formatDate(token.expires_at) : 'never'}
					</td>
					<td data-label="Last used">{formatDate(token.last_used_at)}</td>
					<td><button class="danger" onclick={() => revoke(token)}>Revoke</button></td>
				</tr>
			{:else}
				<tr><td colspan="6" class="muted">No tokens yet.</td></tr>
			{/each}
		</tbody>
	</table>
	<form class="row" onsubmit={createToken}>
		<input
			bind:value={tokenName}
			required
			maxlength="128"
			placeholder="What is it for?"
			aria-label="Token name"
		/>
		<select bind:value={tokenDays} aria-label="Expiry">
			<option value="30">30 days</option>
			<option value="90">90 days</option>
			<option value="365">1 year</option>
			<option value="">never expires</option>
		</select>
		<button>Create token</button>
	</form>
	{#if tokenError}<p role="alert">{tokenError}</p>{/if}

	<h2>Change password</h2>
	{#if session.user && session.user.source !== 'local'}
		<p class="muted">
			Your password is managed by your organisation's user directory{session.user.source ===
			'ldap'
				? ' (LDAP)'
				: ''}. Change it there.
		</p>
	{:else}
		<form class="stack" onsubmit={submit}>
			<label>
				Current password
				<input
					type="password"
					bind:value={current}
					required
					autocomplete="current-password"
				/>
			</label>
			<label>
				New password <span class="muted">(at least 8 characters)</span>
				<input
					type="password"
					bind:value={next}
					required
					minlength="8"
					autocomplete="new-password"
				/>
			</label>
			<label class="inline">
				<input type="checkbox" bind:checked={revokeTokens} />
				Also revoke all access tokens (recommended if someone else may know the password)
			</label>
			<p class="muted">You are logged out everywhere and log in with the new password.</p>
			{#if error}<p role="alert">{error}</p>{/if}
			<button>Change password</button>
		</form>
	{/if}
</main>

<style>
	.created {
		background: var(--accent-light);
		padding: 0.6rem 1rem;
		border-radius: 4px;
		margin-bottom: 1rem;
	}
	pre {
		white-space: pre-wrap;
		word-break: break-all;
		background: var(--surface);
		padding: 0.5rem;
		border: 1px solid var(--border);
		border-radius: 4px;
	}
	.themes {
		display: flex;
		flex-wrap: wrap;
		gap: 1.2rem;
		border: 1px solid var(--border);
		border-radius: 4px;
		padding: 0.5rem 1rem 0.7rem;
		margin: 0;
	}
	.themes label {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
	}
	label.inline {
		display: flex !important;
		align-items: baseline;
		gap: 0.4rem;
	}
	.row {
		display: flex;
		gap: 0.5rem;
		margin: 0.8rem 0 2rem;
		flex-wrap: wrap;
	}
	.row input {
		flex: 1 1 10rem;
		min-width: 0;
	}
</style>
