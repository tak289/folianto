<script lang="ts">
	import { page } from '$app/state';
	import {
		api,
		call,
		type BackupOverview,
		type Group,
		type Library,
		type User
	} from '#lib/api/client.ts';
	import { runAndReload, type Attempt } from '#lib/attempt.ts';
	import BackupsSection from '#lib/components/admin/BackupsSection.svelte';
	import GroupsSection from '#lib/components/admin/GroupsSection.svelte';
	import LibrariesSection from '#lib/components/admin/LibrariesSection.svelte';
	import UsersSection from '#lib/components/admin/UsersSection.svelte';
	import { latestOnly } from '#lib/latest.ts';
	import { getLogger } from '#lib/logger.ts';
	import { session } from '#lib/session.svelte.ts';

	const log = getLogger('admin');
	const welcome = page.url.searchParams.has('welcome');

	let libraries = $state<Library[]>([]);
	let users = $state<User[]>([]);
	let groups = $state<Group[]>([]);
	let backups = $state<BackupOverview | null>(null);
	let oauthEnabled = $state(false);
	let error = $state('');
	let notice = $state('');

	const attempt: Attempt = async (action, done) => {
		error = '';
		notice = '';
		const outcome = await runAndReload(action, reload);
		error = outcome.error;
		if (outcome.ok && done) {
			notice = done;
			log.info(done);
		}
		return outcome.ok;
	};

	// Changes can overlap; an older answer must not replace a newer one.
	const beginReload = latestOnly();

	async function reload(): Promise<void> {
		const current = beginReload();
		const answers = await Promise.all([
			call(api.GET('/api/v1/libraries')),
			call(api.GET('/api/v1/users')),
			call(api.GET('/api/v1/groups')),
			call(api.GET('/api/v1/backups')),
			call(api.GET('/api/v1/info'))
		]);
		if (!current()) return;
		[libraries, users, groups, backups] = answers;
		oauthEnabled = answers[4].oauth_enabled;
	}

	void attempt(async () => {});
</script>

<main class="admin">
	<h1>Administration</h1>
	{#if !session.user?.is_admin}
		<p role="alert">Only administrators can see this page.</p>
	{:else}
		{#if welcome}
			<p class="notice">
				Setup is complete. Add a library with the folders that hold your documents; they are
				scanned and indexed in the background.
			</p>
		{/if}
		{#if notice}<p class="notice">{notice}</p>{/if}
		{#if error}<p role="alert">{error}</p>{/if}

		<LibrariesSection {libraries} {groups} {attempt} />
		<UsersSection {users} {groups} {oauthEnabled} {attempt} />
		<GroupsSection {groups} {attempt} />
		<BackupsSection bind:backups {attempt} />
	{/if}
</main>

<style>
	.notice {
		background: var(--accent-light);
		padding: 0.6rem 0.8rem;
		border-radius: 4px;
	}
	/* Shared by the sections, which are components of their own */
	.admin :global(section) {
		margin-top: 2.5rem;
	}
	.admin :global(section .small) {
		font-size: 0.8rem;
	}
	.admin :global(section .actions) {
		display: flex;
		gap: 0.4rem;
		flex-wrap: wrap;
	}
	.admin :global(section .actions button),
	.admin :global(section .actions .button) {
		padding: 0.2rem 0.6rem;
	}
	.admin :global(section label.inline) {
		display: inline-flex !important;
		align-items: center;
		gap: 0.3rem;
		margin-right: 0.8rem;
	}
	.admin :global(section fieldset) {
		min-width: 0;
		border: 1px solid var(--border);
		border-radius: 4px;
	}
	.admin :global(section .row) {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem;
	}
</style>
