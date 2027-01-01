<!--
	Asks an administrator for a new password of another user. The password is typed hidden and
	twice; `onsave` gets it together with the choice to revoke the user's access tokens.
-->
<script lang="ts">
	import { onMount } from 'svelte';

	interface Props {
		username: string;
		onsave: (password: string, revokeTokens: boolean) => void;
		onclose: () => void;
	}

	let { username, onsave, onclose }: Props = $props();

	let dialog: HTMLDialogElement;
	let password = $state('');
	let repeat = $state('');
	let revokeTokens = $state(true);
	let error = $state('');

	onMount(() => dialog.showModal());

	function submit(event: SubmitEvent): void {
		event.preventDefault();
		if (password !== repeat) {
			error = 'The passwords do not match.';
			return;
		}
		onsave(password, revokeTokens);
		dialog.close();
	}
</script>

<dialog bind:this={dialog} {onclose} aria-labelledby="password-dialog-title">
	<h3 id="password-dialog-title">New password for {username}</h3>
	<form class="stack" onsubmit={submit}>
		<label>
			New password <span class="muted">(at least 8 characters)</span>
			<input
				type="password"
				bind:value={password}
				required
				minlength="8"
				autocomplete="new-password"
			/>
		</label>
		<label>
			Repeat new password
			<input type="password" bind:value={repeat} required autocomplete="new-password" />
		</label>
		<label class="inline">
			<input type="checkbox" bind:checked={revokeTokens} />
			Also revoke the user's access tokens
		</label>
		<p class="muted">The user is logged out everywhere.</p>
		{#if error}<p role="alert">{error}</p>{/if}
		<div class="actions">
			<button>Set password</button>
			<button type="button" class="secondary" onclick={() => dialog.close()}>Cancel</button>
		</div>
	</form>
</dialog>

<style>
	dialog {
		width: min(26rem, 90vw);
		border: 1px solid var(--border);
		border-radius: 6px;
		background: var(--surface);
		color: inherit;
	}
	dialog::backdrop {
		background: rgb(0 0 0 / 50%);
	}
	h3 {
		margin-top: 0;
	}
	label.inline {
		display: flex !important;
		align-items: baseline;
		gap: 0.4rem;
	}
	.actions {
		display: flex;
		gap: 0.5rem;
	}
</style>
