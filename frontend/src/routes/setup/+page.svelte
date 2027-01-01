<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { api, call } from '#lib/api/client.ts';
	import { setUser } from '#lib/session.svelte.ts';

	let setupCode = $state('');
	let username = $state('admin');
	let displayName = $state('');
	let password = $state('');
	let repeat = $state('');
	let error = $state('');
	let busy = $state(false);

	async function submit(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (password !== repeat) {
			error = 'The passwords do not match.';
			return;
		}
		busy = true;
		error = '';
		try {
			const user = await call(
				api.POST('/api/v1/setup', {
					body: {
						setup_code: setupCode,
						username,
						password,
						display_name: displayName
					}
				})
			);
			setUser(user);
			await goto(`${resolve('/admin')}?welcome=1`);
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
		} finally {
			busy = false;
		}
	}
</script>

<main>
	<h1>Welcome to Folianto</h1>
	<p>Create the administrator account. You can add libraries and further users afterwards.</p>
	<form class="stack" onsubmit={submit}>
		<label>
			Setup code
			<span class="muted">
				(in the server's log, or run <code>folianto setup-code</code> on the server)
			</span>
			<input bind:value={setupCode} required autocomplete="off" spellcheck="false" />
		</label>
		<label>
			User name
			<input
				bind:value={username}
				required
				autocomplete="username"
				pattern="[A-Za-z0-9._@\-]+"
			/>
		</label>
		<label>
			Display name <span class="muted">(optional)</span>
			<input bind:value={displayName} autocomplete="name" />
		</label>
		<label>
			Password <span class="muted">(at least 8 characters)</span>
			<input
				type="password"
				bind:value={password}
				required
				minlength="8"
				autocomplete="new-password"
			/>
		</label>
		<label>
			Repeat password
			<input type="password" bind:value={repeat} required autocomplete="new-password" />
		</label>
		{#if error}<p role="alert">{error}</p>{/if}
		<button disabled={busy}>Create administrator</button>
	</form>
</main>
