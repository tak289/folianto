<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api } from '#lib/api/client.ts';
	import { captureGlobalErrors, getLogger, initLogging } from '#lib/logger.ts';
	import { loadSession, session, setUser } from '#lib/session.svelte.ts';
	import { themeController } from '#lib/theme.ts';

	let { children } = $props();

	const log = getLogger('app');
	const PUBLIC = ['/login', '/about'];
	// The page without the folder the interface may be served from.
	const route = $derived(page.route.id ?? '');
	let failure = $state('');

	// Pages are shown only where the visitor may be; otherwise the redirect below runs first.
	const allowed = $derived(
		session.setupRequired ? route === '/setup' : session.user !== null || PUBLIC.includes(route)
	);

	initLogging(new URL(location.href), localStorage);
	captureGlobalErrors(window);
	themeController();

	const ready = loadSession().catch((cause: unknown) => {
		failure = cause instanceof Error ? cause.message : String(cause);
		log.error('cannot reach the server', cause);
	});

	// Send visitors to the setup wizard or the login page when needed.
	$effect(() => {
		if (!session.loaded) return;
		if (session.setupRequired && route !== '/setup') {
			void goto(resolve('/setup'), { replace: true });
		} else if (!session.setupRequired && !session.user && !PUBLIC.includes(route)) {
			const next = page.url.pathname + page.url.search;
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

<div class="app" class:full={route === '/document'}>
	<header>
		<a class="brand" href={resolve('/')}>Folianto</a>
		{#if session.user}
			<nav>
				<a href={resolve('/')} aria-current={route === '/' ? 'page' : undefined}>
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
	/* All colours of the interface, per theme (data-theme is set by src/lib/theme.ts and the
	   inline script in app.html). Text pairs meet WCAG AA (4.5:1), borders of form fields and
	   focus rings 3:1. */
	:global(:root) {
		color-scheme: light;
		--bg: #fbfaf8;
		--surface: #ffffff;
		--text: #222222;
		--muted: #6b6560;
		--border: #d9d4cc;
		--field-bg: #ffffff;
		--field-border: #8c847a;
		--accent: #8a4b14;
		--accent-light: #f6ebe0;
		--on-accent: #ffffff;
		--danger: #a4262c;
		--focus: #8a4b14;
		--mark-bg: #ffe08a;
		--warn-bg: #fff6e0;
		--error-bg: #fde8e8;
		--viewer-bg: #525659;
		font-family: system-ui, sans-serif;
		color: var(--text);
		background: var(--bg);
	}
	:global(:root[data-theme='dark']) {
		color-scheme: dark;
		--bg: #1b1916;
		--surface: #25221e;
		--text: #ece7df;
		--muted: #aaa39a;
		--border: #45403a;
		--field-bg: #2c2924;
		--field-border: #7d756b;
		--accent: #e6a96b;
		--accent-light: #3d2f21;
		--on-accent: #1b1916;
		--danger: #ff9089;
		--focus: #e6a96b;
		--mark-bg: #6e5a14;
		--warn-bg: #3b3119;
		--error-bg: #452624;
		--viewer-bg: #3a3b3d;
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
	:global(input:not([type='checkbox']):not([type='radio']), select, textarea) {
		padding: 0.45rem 0.6rem;
		border: 1px solid var(--field-border);
		border-radius: 4px;
		background: var(--field-bg);
		color: var(--text);
	}
	:global(option, optgroup) {
		background: var(--field-bg);
		color: var(--text);
	}
	:global(::placeholder) {
		color: var(--muted);
		opacity: 1;
	}
	:global(input[type='checkbox'], input[type='radio']) {
		accent-color: var(--accent);
	}
	:global(:focus-visible) {
		outline: 2px solid var(--focus);
		outline-offset: 2px;
	}
	:global(button) {
		padding: 0.45rem 0.9rem;
		border: 1px solid var(--accent);
		border-radius: 4px;
		background: var(--accent);
		color: var(--on-accent);
		cursor: pointer;
	}
	:global(button.secondary) {
		background: var(--surface);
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
		background: var(--surface);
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
		background: var(--mark-bg);
		color: var(--text);
		padding: 0 1px;
	}
	/* Phones: each row of a table becomes a block, and its cells name their column themselves. */
	@media (max-width: 40rem) {
		:global(main) {
			padding-top: 1rem;
		}
		:global(table, tbody, tr) {
			display: block;
		}
		:global(thead) {
			position: absolute;
			width: 1px;
			height: 1px;
			overflow: hidden;
			clip-path: inset(50%);
		}
		:global(tr) {
			padding: 0.6rem 0;
			border-bottom: 1px solid var(--border);
		}
		:global(td) {
			display: block;
			padding: 0.15rem 0;
			border-bottom: none;
			overflow-wrap: anywhere;
		}
		:global(td[data-label]) {
			display: inline-block;
			max-width: 100%;
			margin-right: 1rem;
		}
		:global(td[data-label]::before) {
			content: attr(data-label) ': ';
			color: var(--muted);
			font-size: 0.85rem;
		}
	}
	.app {
		min-height: 100vh;
		display: flex;
		flex-direction: column;
	}
	/* The document page fills the window and scrolls inside. dvh leaves out the bars of phone
	   browsers. */
	.app.full {
		height: 100vh;
		height: 100dvh;
		min-height: 0;
	}
	header {
		display: flex;
		align-items: center;
		gap: 1.5rem;
		padding: 0.6rem 1rem;
		border-bottom: 1px solid var(--border);
		background: var(--surface);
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
	@media (max-width: 40rem) {
		header {
			flex-wrap: wrap;
			justify-content: space-between;
			gap: 0.5rem 1rem;
		}
		nav {
			order: 1;
			flex: 1 0 100%;
			flex-wrap: wrap;
			gap: 0.3rem 0.7rem;
			font-size: 0.95rem;
		}
		.user {
			min-width: 0;
		}
		.user a {
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
		.user button {
			flex: none;
		}
	}
	.center {
		text-align: center;
		margin-top: 4rem;
	}
</style>
