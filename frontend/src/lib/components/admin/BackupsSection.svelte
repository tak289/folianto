<!--
	Administration: the database backups and their schedule.
-->
<script lang="ts">
	import {
		api,
		call,
		type Backup,
		type BackupOverview,
		type BackupSchedule
	} from '#lib/api/client.ts';
	import { apiUrl } from '#lib/api/transport.ts';
	import type { Attempt } from '#lib/attempt.ts';
	import { formatBytes, formatDate } from '#lib/format.ts';
	import { getLogger } from '#lib/logger.ts';

	interface Props {
		backups: BackupOverview | null;
		attempt: Attempt;
	}

	let { backups = $bindable(), attempt }: Props = $props();

	const log = getLogger('admin');
	const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
	const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const timezones = Intl.supportedValuesOf('timeZone');

	// The form keeps its own copy, so that loading the page's data again after another change
	// does not throw away what has been entered here.
	let schedule = $state<BackupSchedule | null>(null);

	$effect(() => {
		if (backups && !schedule) schedule = suggestZone(backups.schedule);
	});

	/** Suggests the browser's time zone while scheduled backups have never been switched on. */
	function suggestZone(saved: BackupSchedule): BackupSchedule {
		const unused = !saved.enabled && saved.timezone === 'UTC';
		return { ...saved, timezone: unused ? browserZone : saved.timezone };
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
</script>

<section>
	<h2>Backups</h2>
	{#if backups}
		<p class="muted">
			Backups of the database are written to <code>{backups.directory}</code> on the server.
			Backups made with <strong>Back up now</strong> are kept until you delete them. Restore a
			backup on the server with <code>folianto restore</code>.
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
						<td data-label="Made">{formatDate(backup.created)}</td>
						<td data-label="Size">{formatBytes(backup.size)}</td>
						<td class="actions">
							<a
								class="button secondary"
								href={apiUrl(`/api/v1/backups/${encodeURIComponent(backup.name)}`)}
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

<style>
	a.button {
		border: 1px solid var(--accent);
		border-radius: 4px;
		background: var(--surface);
		text-decoration: none;
	}
</style>
