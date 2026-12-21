<script lang="ts">
	import { page } from '$app/state';
	import { api, call, type Group, type Library, type User } from '#lib/api/client.ts';
	import { formatDate } from '#lib/format.ts';
	import { getLogger } from '#lib/logger.ts';
	import { session } from '#lib/session.svelte.ts';

	const log = getLogger('admin');
	const welcome = page.url.searchParams.has('welcome');

	let libraries = $state<Library[]>([]);
	let users = $state<User[]>([]);
	let groups = $state<Group[]>([]);
	let error = $state('');
	let notice = $state('');

	// Library form (create or edit)
	let libraryEdit = $state<number | null>(null);
	let libraryName = $state('');
	let libraryDescription = $state('');
	let libraryFolders = $state('');
	let libraryGroups = $state<number[]>([]);

	// New user and group forms
	let userName = $state('');
	let userDisplay = $state('');
	let userPassword = $state('');
	let userAdmin = $state(false);
	let userGroups = $state<number[]>([]);
	let groupName = $state('');

	async function attempt(action: () => Promise<unknown>, done?: string): Promise<boolean> {
		error = '';
		notice = '';
		try {
			await action();
			if (done) {
				notice = done;
				log.info(done);
			}
			await reload();
			return true;
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
			return false;
		}
	}

	async function reload(): Promise<void> {
		[libraries, users, groups] = await Promise.all([
			call(api.GET('/api/v1/libraries')),
			call(api.GET('/api/v1/users')),
			call(api.GET('/api/v1/groups'))
		]);
	}

	function editLibrary(library: Library | null): void {
		libraryEdit = library?.id ?? null;
		libraryName = library?.name ?? '';
		libraryDescription = library?.description ?? '';
		libraryFolders = library?.folders?.map((f) => f.path).join('\n') ?? '';
		libraryGroups = library?.groups?.map((g) => g.id) ?? [];
	}

	async function saveLibrary(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		const body = {
			name: libraryName,
			description: libraryDescription,
			folders: libraryFolders
				.split('\n')
				.map((f) => f.trim())
				.filter(Boolean),
			group_ids: libraryGroups
		};
		const id = libraryEdit;
		const ok = await attempt(
			() =>
				id === null
					? call(api.POST('/api/v1/libraries', { body }))
					: call(
							api.PUT('/api/v1/libraries/{library_id}', {
								params: { path: { library_id: id } },
								body
							})
						),
			`Library “${body.name}” saved; its folders are being scanned.`
		);
		if (ok) editLibrary(null);
	}

	function scan(library: Library): void {
		void attempt(
			() =>
				call(
					api.POST('/api/v1/libraries/{library_id}/scan', {
						params: { path: { library_id: library.id } }
					})
				),
			`Scan of “${library.name}” queued.`
		);
	}

	function deleteLibrary(library: Library): void {
		if (!confirm(`Delete library “${library.name}” and its index? The files are not touched.`))
			return;
		void attempt(
			() =>
				call(
					api.DELETE('/api/v1/libraries/{library_id}', {
						params: { path: { library_id: library.id } }
					})
				),
			`Library “${library.name}” deleted.`
		);
	}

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

	function updateUser(
		user: User,
		body: Partial<{ is_admin: boolean; is_active: boolean; group_ids: number[] }>
	): void {
		void attempt(
			() =>
				call(
					api.PATCH('/api/v1/users/{user_id}', {
						params: { path: { user_id: user.id } },
						body
					})
				),
			`User “${user.username}” updated.`
		);
	}

	function toggleUserGroup(user: User, groupId: number): void {
		const ids = user.groups.map((g) => g.id);
		updateUser(user, {
			group_ids: ids.includes(groupId)
				? ids.filter((id) => id !== groupId)
				: [...ids, groupId]
		});
	}

	function resetPassword(user: User): void {
		const password = prompt(`New password for ${user.username} (at least 8 characters):`);
		if (!password) return;
		void attempt(
			() =>
				call(
					api.PATCH('/api/v1/users/{user_id}', {
						params: { path: { user_id: user.id } },
						body: { password }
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

	async function createGroup(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (
			await attempt(
				() =>
					call(
						api.POST('/api/v1/groups', { body: { name: groupName, description: '' } })
					),
				`Group “${groupName}” created.`
			)
		) {
			groupName = '';
		}
	}

	function deleteGroup(group: Group): void {
		if (!confirm(`Delete group “${group.name}”? Its members lose access to its libraries.`))
			return;
		void attempt(
			() =>
				call(
					api.DELETE('/api/v1/groups/{group_id}', {
						params: { path: { group_id: group.id } }
					})
				),
			`Group “${group.name}” deleted.`
		);
	}

	void attempt(async () => {});
</script>

<main>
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

		<section>
			<h2>Libraries</h2>
			<table>
				<thead>
					<tr><th>Name</th><th>Folders</th><th>Groups</th><th>Documents</th><th></th></tr>
				</thead>
				<tbody>
					{#each libraries as library (library.id)}
						<tr>
							<td>
								{library.name}
								<div class="muted small">{library.description}</div>
							</td>
							<td>
								{#each library.folders ?? [] as folder (folder.path)}
									<div><code>{folder.path}</code></div>
									<div class="muted small">
										last scan: {formatDate(folder.last_scan_at)}
									</div>
								{/each}
							</td>
							<td>{library.groups?.map((g) => g.name).join(', ') || '–'}</td>
							<td>{library.document_count}</td>
							<td class="actions">
								<button class="secondary" onclick={() => scan(library)}>
									Scan
								</button>
								<button class="secondary" onclick={() => editLibrary(library)}>
									Edit
								</button>
								<button class="danger" onclick={() => deleteLibrary(library)}>
									Delete
								</button>
							</td>
						</tr>
					{:else}
						<tr><td colspan="5" class="muted">No libraries yet.</td></tr>
					{/each}
				</tbody>
			</table>

			<h3>{libraryEdit === null ? 'New library' : `Edit “${libraryName}”`}</h3>
			<form class="stack" onsubmit={saveLibrary}>
				<label>Name <input bind:value={libraryName} required /></label>
				<label>Description <input bind:value={libraryDescription} /></label>
				<label>
					Folders <span class="muted">
						(absolute paths on the server, one per line; read only)
					</span>
					<textarea
						bind:value={libraryFolders}
						rows="3"
						required
						placeholder="/srv/documents/manuals"></textarea>
				</label>
				<fieldset>
					<legend>Readable for the groups</legend>
					{#each groups as group (group.id)}
						<label class="inline">
							<input type="checkbox" value={group.id} bind:group={libraryGroups} />
							{group.name}
						</label>
					{:else}
						<span class="muted">
							No groups yet. Administrators can always read all libraries.
						</span>
					{/each}
				</fieldset>
				<div class="actions">
					<button>Save library</button>
					{#if libraryEdit !== null}
						<button type="button" class="secondary" onclick={() => editLibrary(null)}>
							Cancel
						</button>
					{/if}
				</div>
			</form>
		</section>

		<section>
			<h2>Users</h2>
			<table>
				<thead>
					<tr>
						<th>User</th><th>Groups</th><th>Administrator</th><th>Active</th><th></th>
					</tr>
				</thead>
				<tbody>
					{#each users as user (user.id)}
						<tr>
							<td>
								{user.username}
								<div class="muted small">{user.display_name}</div>
							</td>
							<td>
								{#each groups as group (group.id)}
									<label class="inline small">
										<input
											type="checkbox"
											checked={user.groups.some((g) => g.id === group.id)}
											onchange={() => toggleUserGroup(user, group.id)}
										/>
										{group.name}
									</label>
								{/each}
							</td>
							<td>
								<input
									type="checkbox"
									checked={user.is_admin}
									disabled={user.id === session.user?.id}
									onchange={() => updateUser(user, { is_admin: !user.is_admin })}
									aria-label="Administrator"
								/>
							</td>
							<td>
								<input
									type="checkbox"
									checked={user.is_active}
									disabled={user.id === session.user?.id}
									onchange={() =>
										updateUser(user, { is_active: !user.is_active })}
									aria-label="Active"
								/>
							</td>
							<td class="actions">
								<button class="secondary" onclick={() => resetPassword(user)}>
									Password
								</button>
								{#if user.id !== session.user?.id}
									<button class="danger" onclick={() => deleteUser(user)}>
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

		<section>
			<h2>Groups</h2>
			<p class="muted">
				Groups get read access to libraries; users can be in several groups.
			</p>
			<ul>
				{#each groups as group (group.id)}
					<li>
						{group.name}
						<button class="link" onclick={() => deleteGroup(group)}>delete</button>
					</li>
				{/each}
			</ul>
			<form class="row" onsubmit={createGroup}>
				<input
					bind:value={groupName}
					required
					placeholder="Group name"
					aria-label="Group name"
				/>
				<button>Create group</button>
			</form>
		</section>
	{/if}
</main>

<style>
	section {
		margin-top: 2.5rem;
	}
	.notice {
		background: var(--accent-light);
		padding: 0.6rem 0.8rem;
		border-radius: 4px;
	}
	.small {
		font-size: 0.8rem;
	}
	.actions {
		display: flex;
		gap: 0.4rem;
		flex-wrap: wrap;
	}
	.actions button {
		padding: 0.2rem 0.6rem;
	}
	label.inline {
		display: inline-flex !important;
		align-items: center;
		gap: 0.3rem;
		margin-right: 0.8rem;
	}
	fieldset {
		border: 1px solid var(--border);
		border-radius: 4px;
	}
	.row {
		display: flex;
		gap: 0.5rem;
	}
</style>
