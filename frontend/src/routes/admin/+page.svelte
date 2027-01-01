<script lang="ts">
	import { page } from '$app/state';
	import {
		api,
		call,
		type Backup,
		type BackupOverview,
		type BackupSchedule,
		type Group,
		type Library,
		type SystemInfo,
		type User
	} from '#lib/api/client.ts';
	import PasswordDialog from '#lib/components/PasswordDialog.svelte';
	import { formatBytes, formatDate } from '#lib/format.ts';
	import { getLogger } from '#lib/logger.ts';
	import { session } from '#lib/session.svelte.ts';

	const log = getLogger('admin');
	const welcome = page.url.searchParams.has('welcome');

	let libraries = $state<Library[]>([]);
	let users = $state<User[]>([]);
	let groups = $state<Group[]>([]);
	let backups = $state<BackupOverview | null>(null);
	let oauthEnabled = $state(false);
	let schedule = $state<BackupSchedule | null>(null);
	const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
	const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const timezones = Intl.supportedValuesOf('timeZone');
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
	// The user whose password is being reset
	let passwordUser = $state<User | null>(null);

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
		let info: SystemInfo;
		[libraries, users, groups, backups, info] = await Promise.all([
			call(api.GET('/api/v1/libraries')),
			call(api.GET('/api/v1/users')),
			call(api.GET('/api/v1/groups')),
			call(api.GET('/api/v1/backups')),
			call(api.GET('/api/v1/info'))
		]);
		oauthEnabled = info.oauth_enabled;
		schedule = { ...backups.schedule };
		// Suggest the browser's time zone while scheduled backups have never been switched on.
		if (!schedule.enabled && schedule.timezone === 'UTC') schedule.timezone = browserZone;
	}

	function saveSchedule(event: SubmitEvent): void {
		event.preventDefault();
		const body = schedule;
		if (!body) return;
		void attempt(
			() => call(api.PUT('/api/v1/backups/schedule', { body })),
			body.enabled ? 'Backup schedule saved.' : 'Scheduled backups switched off.'
		);
	}

	// Backups are written by the job worker; watch the list until the new one is there.
	const BACKUP_POLL_MS = 3000;
	const BACKUP_POLL_LIMIT = 100;
	let backupTimer: ReturnType<typeof setTimeout> | undefined;

	function watchBackups(since: string | null | undefined, round = 0): void {
		clearTimeout(backupTimer);
		backupTimer = setTimeout(async () => {
			try {
				backups = await call(api.GET('/api/v1/backups'));
			} catch (cause) {
				log.warn(`backup status not available: ${String(cause)}`);
				return;
			}
			const finished = !backups.running && backups.last_attempt !== since;
			if (!finished && round < BACKUP_POLL_LIMIT) watchBackups(since, round + 1);
		}, BACKUP_POLL_MS);
	}

	$effect(() => () => clearTimeout(backupTimer));

	function createBackup(): void {
		const since = backups?.last_attempt;
		void attempt(async () => {
			const result = await call(api.POST('/api/v1/backups'));
			if (!result.queued) throw new Error('A backup is already waiting to be made.');
			watchBackups(since);
		}, 'Backup queued. It appears in the list when the worker has written it.');
	}

	function deleteBackup(backup: Backup): void {
		if (!confirm(`Delete the backup “${backup.name}”?`)) return;
		void attempt(
			() =>
				call(
					api.DELETE('/api/v1/backups/{name}', {
						params: { path: { name: backup.name } }
					})
				),
			`Backup “${backup.name}” deleted.`
		);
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

	function scan(library: Library, allowEmpty = false): void {
		void attempt(
			() =>
				call(
					api.POST('/api/v1/libraries/{library_id}/scan', {
						params: {
							path: { library_id: library.id },
							query: { allow_empty: allowEmpty }
						}
					})
				),
			`Scan of “${library.name}” queued.`
		);
	}

	function confirmEmpty(library: Library): void {
		if (!confirm('Remove the documents of the empty folder from the index?')) return;
		scan(library, true);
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
		body: Partial<{
			is_admin: boolean;
			is_active: boolean;
			oauth_login: boolean;
			group_ids: number[];
		}>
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
									{#if folder.scan_problem}
										<div class="problem small">
											{folder.scan_problem}
											{#if folder.scan_needs_confirmation}
												<button
													class="danger"
													onclick={() => confirmEmpty(library)}
												>
													It is empty on purpose
												</button>
											{/if}
										</div>
									{/if}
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
			{#if users.some((user) => user.source === 'ldap')}
				<p class="muted small">
					LDAP users get their memberships of groups that are named like LDAP groups from
					the directory at every login and in the regular synchronisation.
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
					{#each users as user (user.id)}
						<tr>
							<td>
								{user.username}
								{#if user.source !== 'local'}
									<span class="muted small">({user.source.toUpperCase()})</span>
								{/if}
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
							{#if oauthEnabled}
								<td>
									{#if user.source === 'local' || user.is_admin || user.oauth_identity}
										<input
											type="checkbox"
											checked={user.oauth_login ||
												Boolean(user.oauth_identity)}
											onchange={() =>
												updateUser(user, {
													oauth_login: !(
														user.oauth_login || user.oauth_identity
													)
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
									<button class="secondary" onclick={() => (passwordUser = user)}>
										Password
									</button>
								{/if}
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

		<section>
			<h2>Backups</h2>
			{#if backups}
				<p class="muted">
					Backups of the database are written to <code>{backups.directory}</code> on the
					server. Backups made with <strong>Back up now</strong> are kept until you delete
					them. Restore a backup on the server with <code>folianto restore</code>.
				</p>
				{#if backups.last_error}
					<p role="alert">
						The last backup on {formatDate(backups.last_attempt)} failed: {backups.last_error}
					</p>
				{/if}
				<table>
					<thead>
						<tr><th>Backup</th><th>Made</th><th>Size</th><th></th></tr>
					</thead>
					<tbody>
						{#if backups.running}
							<tr><td colspan="4" class="muted">A backup is being written…</td></tr>
						{/if}
						{#each backups.backups as backup (backup.name)}
							<tr>
								<td>
									<code>{backup.name}</code>
									<div class="muted small">{backup.kind}</div>
								</td>
								<td>{formatDate(backup.created)}</td>
								<td>{formatBytes(backup.size)}</td>
								<td class="actions">
									<a
										class="button secondary"
										href={`/api/v1/backups/${encodeURIComponent(backup.name)}`}
										download={backup.name}
									>
										Download
									</a>
									<button class="danger" onclick={() => deleteBackup(backup)}>
										Delete
									</button>
								</td>
							</tr>
						{:else}
							<tr><td colspan="4" class="muted">No backups yet.</td></tr>
						{/each}
					</tbody>
				</table>
			{/if}
			<button onclick={createBackup}>Back up now</button>

			{#if schedule}
				<h3>Scheduled backups</h3>
				<form class="stack" onsubmit={saveSchedule}>
					<label class="inline">
						<input type="checkbox" bind:checked={schedule.enabled} />
						Make backups automatically
					</label>
					<div class="row">
						<label>
							Every
							<select bind:value={schedule.frequency} disabled={!schedule.enabled}>
								<option value="daily">day</option>
								<option value="weekly">week</option>
							</select>
						</label>
						{#if schedule.frequency === 'weekly'}
							<label>
								on
								<select bind:value={schedule.weekday} disabled={!schedule.enabled}>
									{#each WEEKDAYS as day, index (day)}
										<option value={index}>{day}</option>
									{/each}
								</select>
							</label>
						{/if}
						<label>
							at
							<input
								type="time"
								bind:value={schedule.time}
								required
								disabled={!schedule.enabled}
							/>
						</label>
						<label>
							time zone
							<select bind:value={schedule.timezone} disabled={!schedule.enabled}>
								{#if !timezones.includes(schedule.timezone)}
									<option value={schedule.timezone}>{schedule.timezone}</option>
								{/if}
								{#each timezones as zone (zone)}
									<option value={zone}>{zone}</option>
								{/each}
							</select>
						</label>
					</div>
					<label>
						Keep the newest
						<input
							type="number"
							min="1"
							max="1000"
							bind:value={schedule.keep}
							required
							disabled={!schedule.enabled}
						/>
						scheduled backups; older ones are deleted.
					</label>
					<div><button>Save schedule</button></div>
				</form>
			{/if}
		</section>
	{/if}
	{#if passwordUser}
		{@const user = passwordUser}
		<PasswordDialog
			username={user.username}
			onsave={(password, revokeTokens) => resetPassword(user, password, revokeTokens)}
			onclose={() => (passwordUser = null)}
		/>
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
	.problem {
		color: var(--danger);
	}
	.actions {
		display: flex;
		gap: 0.4rem;
		flex-wrap: wrap;
	}
	.actions button,
	.actions .button {
		padding: 0.2rem 0.6rem;
	}
	a.button {
		border: 1px solid var(--accent);
		border-radius: 4px;
		background: var(--surface);
		text-decoration: none;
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
