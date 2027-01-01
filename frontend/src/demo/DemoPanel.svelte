<!--
	The demo's own corner of the page: says that this is a demo, logs in as one of its users and
	resets it.
-->
<script lang="ts">
	import { DEMO_PASSWORD, USERS } from './seed.ts';

	interface Props {
		login: (username: string, password: string) => Promise<boolean>;
		reset: () => Promise<void>;
	}

	let { login, reset }: Props = $props();

	const KEY = 'folianto.demo-panel';
	// Open for new visitors; it gets out of the way after a login.
	let open = $state(sessionStorage.getItem(KEY) !== 'closed');
	let error = $state('');

	function show(value: boolean): void {
		open = value;
		sessionStorage.setItem(KEY, value ? 'open' : 'closed');
	}

	async function loginAs(username: string): Promise<void> {
		error = '';
		show(false);
		try {
			if (!(await login(username, DEMO_PASSWORD))) {
				error = `“${username}” has been changed or deleted. Reset the demo to get it back.`;
				show(true);
			}
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
			show(true);
		}
	}

	function confirmReset(): void {
		if (!confirm('Forget all your changes and start the demo again?')) return;
		show(true);
		void reset();
	}
</script>

<aside aria-label="About this demo">
	{#if open}
		<div class="panel">
			<p>
				<strong>This is a demo.</strong> It runs completely in your browser. What you change is
				stored only there, and nobody else sees it.
			</p>
			<p>Log in as:</p>
			<ul>
				{#each USERS as user (user.username)}
					<li>
						<button class="secondary" onclick={() => loginAs(user.username)}>
							{user.username}
						</button>
						<span class="muted">{user.hint}</span>
					</li>
				{/each}
			</ul>
			<p class="muted">The password of all of them is <code>{DEMO_PASSWORD}</code>.</p>
			{#if error}<p role="alert">{error}</p>{/if}
			<p class="links">
				<button class="link" onclick={confirmReset}>Reset the demo</button>
				<a href="https://github.com/tak289/folianto/blob/main/demo/SOURCES.md">
					Sources of the documents
				</a>
				<a href="https://github.com/tak289/folianto">Project</a>
			</p>
		</div>
	{/if}
	<button class="toggle" aria-expanded={open} onclick={() => show(!open)}>
		{open ? 'Close' : 'Demo'}
	</button>
</aside>

<style>
	aside {
		position: fixed;
		z-index: 10;
		right: 1rem;
		bottom: 1rem;
		display: flex;
		flex-direction: column;
		align-items: flex-end;
		gap: 0.5rem;
		max-width: min(24rem, calc(100vw - 2rem));
	}
	.panel {
		padding: 0.4rem 1rem;
		border: 1px solid var(--accent);
		border-radius: 6px;
		background: var(--surface);
		box-shadow: 0 4px 16px rgb(0 0 0 / 25%);
		font-size: 0.9rem;
	}
	p {
		margin: 0.6rem 0;
	}
	ul {
		display: grid;
		gap: 0.4rem;
		margin: 0;
		padding: 0;
		list-style: none;
	}
	li {
		display: grid;
		grid-template-columns: 5rem 1fr;
		gap: 0.6rem;
		align-items: center;
	}
	li button {
		padding: 0.25rem 0.5rem;
	}
	.links {
		display: flex;
		flex-wrap: wrap;
		gap: 0.3rem 1rem;
	}
	.toggle {
		box-shadow: 0 2px 8px rgb(0 0 0 / 25%);
	}
</style>
