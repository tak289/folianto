<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api, call } from '#lib/api/client.ts';
	import { setUser } from '#lib/session.svelte.ts';

	let username = $state('');
	let password = $state('');
	let error = $state('');
	let busy = $state(false);

	/** Only follow local paths after login. */
	function nextPath(): string {
		const next = page.url.searchParams.get('next') ?? '';
		return next.startsWith('/') && !next.startsWith('//') ? next : resolve('/');
	}

	async function submit(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		busy = true;
		error = '';
		try {
			setUser(await call(api.POST('/api/v1/session', { body: { username, password } })));
			await goto(nextPath());
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
			password = '';
		} finally {
			busy = false;
		}
	}
</script>

<main>
	<h1>Log in</h1>
	<form class="stack" onsubmit={submit}>
		<label>
			User name
			<!-- svelte-ignore a11y_autofocus -->
			<input bind:value={username} required autocomplete="username" autofocus />
		</label>
		<label>
			Password
			<input type="password" bind:value={password} required autocomplete="current-password" />
		</label>
		{#if error}<p role="alert">{error}</p>{/if}
		<button disabled={busy}>Log in</button>
	</form>
</main>
