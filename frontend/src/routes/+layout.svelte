<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api } from '#lib/api/client.ts';
	import { captureGlobalErrors, getLogger, initLogging } from '#lib/logger.ts';
	import { loadSession, session, setUser } from '#lib/session.svelte.ts';

	let { children } = $props();

	const log = getLogger('app');
	const PUBLIC = ['/setup/', '/login/', '/about/'];
	let failure = $state('');

	// Pages are shown only where the visitor may be; otherwise the redirect below runs first.
	const allowed = $derived(
		session.setupRequired
			? page.url.pathname === '/setup/'
			: session.user !== null || PUBLIC.includes(page.url.pathname)
	);

	initLogging(new URL(location.href), localStorage);
	captureGlobalErrors(window);

	const ready = loadSession().catch((cause: unknown) => {
		failure = cause instanceof Error ? cause.message : String(cause);
		log.error('cannot reach the server', cause);
	});

	// Send visitors to the setup wizard or the login page when needed.
	$effect(() => {
		if (!session.loaded) return;
		const path = page.url.pathname;
		if (session.setupRequired && path !== '/setup/') {
			void goto(resolve('/setup'), { replace: true });
		} else if (!session.setupRequired && !session.user && !PUBLIC.includes(path)) {
			const next = path + page.url.search;
			void goto(`${resolve('/login')}?next=${encodeURIComponent(next)}`, {
				replace: true
			});
		}
	});

	async function logout(): Promise<void> {
		await api.DELETE('/api/v1/session');
		setUser(null);
		await goto(resolve('/login'));
	}
</script>

<div class="app">
	<header>
		<a class="brand" href={resolve('/')}>Folianto</a>
		{#if session.user}
			<nav>
				<a
					href={resolve('/')}
					aria-current={page.url.pathname === '/' ? 'page' : undefined}
				>
					Search
				</a>
				<a href={resolve('/documents')}>Documents</a>
				{#if session.user.is_admin}<a href={resolve('/admin')}>Administration</a>{/if}
				<a href={resolve('/about')}>About</a>
			</nav>
			<div class="user">
				<a href={resolve('/account')}>
					{session.user.display_name || session.user.username}
				</a>
				<button type="button" class="link" onclick={logout}>Log out</button>
			</div>
		{:else}
			<nav><a href={resolve('/about')}>About</a></nav>
		{/if}
	</header>

	{#await ready}
		<p class="center">Loading…</p>
	{:then}
		{#if failure}
			<p class="center" role="alert">The server cannot be reached: {failure}</p>
		{:else if allowed}
			{@render children()}
		{/if}
	{/await}
</div>

<style>
	:global(:root) {
		--accent: #8a4b14;
		--accent-light: #f6ebe0;
		--border: #d9d4cc;
		--muted: #6b6560;
		--danger: #a4262c;
		color-scheme: light;
		font-family: system-ui, sans-serif;
		color: #222;
		background: #fbfaf8;
	}
	:global(body) {
		margin: 0;
	}
	:global(main) {
		max-width: 64rem;
		margin: 0 auto;
		padding: 1.5rem 1rem 4rem;
	}
	:global(a) {
		color: var(--accent);
	}
	:global(input, select, textarea, button) {
		font: inherit;
	}
	/* Form fields get both colours explicitly: browsers draw them with system colours, which
	   can be light text from a dark desktop theme on the background set here. */
	:global(input:not([type='checkbox']), select, textarea) {
		padding: 0.45rem 0.6rem;
		border: 1px solid var(--border);
		border-radius: 4px;
		background: white;
		color: #222;
	}
	:global(option, optgroup) {
		background: white;
		color: #222;
	}
	:global(button) {
		padding: 0.45rem 0.9rem;
		border: 1px solid var(--accent);
		border-radius: 4px;
		background: var(--accent);
		color: white;
		cursor: pointer;
	}
	:global(button.secondary) {
		background: white;
		color: var(--accent);
	}
	:global(button.link) {
		border: none;
		background: none;
		color: var(--accent);
		padding: 0;
		text-decoration: underline;
	}
	:global(button.danger) {
		border-color: var(--danger);
		background: white;
		color: var(--danger);
	}
	:global(button:disabled) {
		opacity: 0.5;
		cursor: default;
	}
	:global([role='alert']) {
		color: var(--danger);
	}
	:global(.muted) {
		color: var(--muted);
	}
	:global(table) {
		border-collapse: collapse;
		width: 100%;
	}
	:global(th, td) {
		text-align: left;
		padding: 0.4rem 0.5rem;
		border-bottom: 1px solid var(--border);
		vertical-align: top;
	}
	:global(form.stack) {
		display: grid;
		gap: 0.8rem;
		max-width: 24rem;
	}
	:global(form.stack label) {
		display: grid;
		gap: 0.25rem;
	}
	:global(mark) {
		background: #ffe08a;
		padding: 0 1px;
	}
	.app {
		min-height: 100vh;
		display: flex;
		flex-direction: column;
	}
	header {
		display: flex;
		align-items: center;
		gap: 1.5rem;
		padding: 0.6rem 1rem;
		border-bottom: 1px solid var(--border);
		background: white;
	}
	.brand {
		font-weight: 700;
		font-size: 1.15rem;
		text-decoration: none;
	}
	nav {
		display: flex;
		gap: 1rem;
		flex: 1;
	}
	nav a {
		text-decoration: none;
	}
	nav a[aria-current='page'] {
		font-weight: 600;
	}
	.user {
		display: flex;
		gap: 0.8rem;
	}
	.center {
		text-align: center;
		margin-top: 4rem;
	}
</style>
