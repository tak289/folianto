<!--
	Administration: the users with their groups and rights, and the form for a new one.
-->
<script lang="ts">
	import { api, call, type Group, type User } from '#lib/api/client.ts';
	import type { Attempt } from '#lib/attempt.ts';
	import { SvelteSet } from 'svelte/reactivity';
	import PasswordDialog from '#lib/components/PasswordDialog.svelte';
	import { session } from '#lib/session.svelte.ts';

	interface Props {
		users: User[];
		groups: Group[];
		oauthEnabled: boolean;
		attempt: Attempt;
	}

	let { users, groups, oauthEnabled, attempt }: Props = $props();

	let userName = $state('');
	let userDisplay = $state('');
	let userPassword = $state('');
	let userAdmin = $state(false);
	let userGroups = $state<number[]>([]);
	// The user whose password is being reset
	let passwordUser = $state<User | null>(null);
	// The users whose change is being saved; their rows are locked until the answer is there.
	const saving = new SvelteSet<number>();
	// Counts failed changes, to draw the checkboxes again with what is stored.
	let failures = $state(0);

	async function createUser(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		const ok = await attempt(
			() =>
				call(
					api.POST('/api/v1/users', {
						body: {
							username: userName,
							display_name: userDisplay,
							password: userPassword,
							is_admin: userAdmin,
							group_ids: userGroups
						}
					})
				),
			`User “${userName}” created.`
		);
		if (ok) {
			userName = userDisplay = userPassword = '';
			userAdmin = false;
			userGroups = [];
		}
	}

	async function updateUser(
		user: User,
		body: Partial<{
			is_admin: boolean;
			is_active: boolean;
			oauth_login: boolean;
			group_ids: number[];
		}>
	): Promise<void> {
		saving.add(user.id);
		const ok = await attempt(
			() =>
				call(
					api.PATCH('/api/v1/users/{user_id}', {
						params: { path: { user_id: user.id } },
						body
					})
				),
			`User “${user.username}” updated.`
		);
		saving.delete(user.id);
		if (!ok) failures++;
	}

	function toggleUserGroup(user: User, groupId: number): void {
		const ids = user.groups.map((g) => g.id);
		void updateUser(user, {
			group_ids: ids.includes(groupId)
				? ids.filter((id) => id !== groupId)
				: [...ids, groupId]
		});
	}

	function resetPassword(user: User, password: string, revokeTokens: boolean): void {
		void attempt(
			() =>
				call(
					api.PATCH('/api/v1/users/{user_id}', {
						params: { path: { user_id: user.id } },
						body: { password, revoke_tokens: revokeTokens }
					})
				),
			`Password of “${user.username}” changed.`
		);
	}

	function deleteUser(user: User): void {
		if (!confirm(`Delete user “${user.username}”?`)) return;
		void attempt(
			() =>
				call(
					api.DELETE('/api/v1/users/{user_id}', {
						params: { path: { user_id: user.id } }
					})
				),
			`User “${user.username}” deleted.`
		);
	}
</script>

<section>
	<h2>Users</h2>
	{#if users.some((user) => user.source === 'ldap')}
		<p class="muted small">
			LDAP users get their memberships of groups that are named like LDAP groups from the
			directory at every login and in the regular synchronisation.
		</p>
	{/if}
	<table>
		<thead>
			<tr>
				<th>User</th><th>Groups</th><th>Administrator</th><th>Active</th>
				{#if oauthEnabled}<th>OAuth login</th>{/if}
				<th></th>
			</tr>
		</thead>
		<tbody>
			{#each users as user (`${user.id} ${failures}`)}
				{@const locked = saving.has(user.id)}
				<tr>
					<td>
						{user.username}
						{#if user.source !== 'local'}
							<span class="muted small">({user.source.toUpperCase()})</span>
						{/if}
						<div class="muted small">{user.display_name}</div>
					</td>
					<td data-label="Groups">
						{#each groups as group (group.id)}
							<label class="inline small">
								<input
									type="checkbox"
									checked={user.groups.some((g) => g.id === group.id)}
									disabled={locked}
									onchange={() => toggleUserGroup(user, group.id)}
								/>
								{group.name}
							</label>
						{/each}
					</td>
					<td data-label="Administrator">
						<input
							type="checkbox"
							checked={user.is_admin}
							disabled={locked || user.id === session.user?.id}
							onchange={() => updateUser(user, { is_admin: !user.is_admin })}
							aria-label="Administrator"
						/>
					</td>
					<td data-label="Active">
						<input
							type="checkbox"
							checked={user.is_active}
							disabled={locked || user.id === session.user?.id}
							onchange={() => updateUser(user, { is_active: !user.is_active })}
							aria-label="Active"
						/>
					</td>
					{#if oauthEnabled}
						<td data-label="OAuth login">
							{#if user.source === 'local' || user.is_admin || user.oauth_identity}
								<input
									type="checkbox"
									checked={user.oauth_login || Boolean(user.oauth_identity)}
									onchange={() =>
										updateUser(user, {
											oauth_login: !(user.oauth_login || user.oauth_identity)
										})}
									aria-label="OAuth login"
								/>
							{/if}
							<span class="muted small" title={user.oauth_identity}>
								{user.oauth_identity ? 'linked' : 'not linked'}
							</span>
						</td>
					{/if}
					<td class="actions">
						{#if user.source === 'local'}
							<button
								class="secondary"
								disabled={locked}
								onclick={() => (passwordUser = user)}
							>
								Password
							</button>
						{/if}
						{#if user.id !== session.user?.id}
							<button
								class="danger"
								disabled={locked}
								onclick={() => deleteUser(user)}
							>
								Delete
							</button>
						{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>

	<h3>New user</h3>
	<form class="stack" onsubmit={createUser}>
		<label>
			User name <input
				bind:value={userName}
				required
				pattern="[A-Za-z0-9._@\-]+"
				autocomplete="off"
			/>
		</label>
		<label>Display name <input bind:value={userDisplay} autocomplete="off" /></label>
		<label>
			Password <span class="muted">(at least 8 characters)</span>
			<input
				type="password"
				bind:value={userPassword}
				required
				minlength="8"
				autocomplete="new-password"
			/>
		</label>
		<label class="inline">
			<input type="checkbox" bind:checked={userAdmin} /> Administrator
		</label>
		{#if groups.length}
			<fieldset>
				<legend>Groups</legend>
				{#each groups as group (group.id)}
					<label class="inline">
						<input type="checkbox" value={group.id} bind:group={userGroups} />
						{group.name}
					</label>
				{/each}
			</fieldset>
		{/if}
		<button>Create user</button>
	</form>
</section>

{#if passwordUser}
	{@const user = passwordUser}
	<PasswordDialog
		username={user.username}
		onsave={(password, revokeTokens) => resetPassword(user, password, revokeTokens)}
		onclose={() => (passwordUser = null)}
	/>
{/if}
