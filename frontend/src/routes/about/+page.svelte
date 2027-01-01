<script lang="ts">
	import { onDestroy } from 'svelte';
	import { api, call, type SystemInfo } from '#lib/api/client.ts';
	import { apiUrl } from '#lib/api/transport.ts';
	import {
		clearEntries,
		debugEnabled,
		recentEntries,
		setDebug,
		subscribe,
		type LogEntry
	} from '#lib/logger.ts';
	import { session } from '#lib/session.svelte.ts';

	let info = $state<SystemInfo | null>(null);
	let infoError = $state('');
	let debug = $state(debugEnabled());
	let entries = $state<LogEntry[]>([...recentEntries()]);

	const unsubscribe = subscribe((all) => (entries = [...all]));
	onDestroy(unsubscribe);

	// Versions and counts are only for users who are logged in.
	if (session.user) {
		call(api.GET('/api/v1/info'))
			.then((data) => (info = data))
			.catch(
				(cause: unknown) =>
					(infoError = cause instanceof Error ? cause.message : String(cause))
			);
	} else {
		infoError = 'shown after logging in';
	}

	function toggleDebug(): void {
		setDebug(debug, localStorage);
	}

	function report(): string {
		const lines = [
			`Folianto ${info?.version ?? '?'} – ${info?.database ?? infoError}`,
			`Browser: ${navigator.userAgent}`,
			`Page: ${location.href}`,
			'',
			...entries.map(
				(e) =>
					`${e.time.toISOString()} ${e.level.toUpperCase()} ${e.logger}: ${e.message}` +
					(e.data === undefined ? '' : ` ${JSON.stringify(e.data)}`)
			)
		];
		return lines.join('\n');
	}

	let copied = $state(false);
	// Browsers offer the clipboard only over HTTPS and on localhost. Otherwise the report is
	// shown, to be copied by hand.
	let reportText = $state('');

	async function copy(): Promise<void> {
		copied = false;
		const text = report();
		try {
			await navigator.clipboard.writeText(text);
			copied = true;
			reportText = '';
		} catch {
			reportText = text;
		}
	}
</script>

<main>
	<h1>About Folianto</h1>
	<p>
		A self-hosted library server for PDF documents. Free software under the GNU Affero General
		Public License, version 3 or later.
	</p>
	<dl>
		<dt>Version</dt>
		<dd>{info?.version ?? (infoError || '…')}</dd>
		<dt>Server</dt>
		<dd>{info ? `reachable, ${info.database}` : infoError || '…'}</dd>
		{#if info}
			<dt>Documents</dt>
			<dd>{info.documents} ({info.documents_pending} waiting to be indexed)</dd>
		{/if}
		<dt>API</dt>
		<dd><a href={apiUrl('/api/docs')} rel="external">Interactive API documentation</a></dd>
	</dl>

	<h2>Debug information</h2>
	<p>
		<label>
			<input type="checkbox" bind:checked={debug} onchange={toggleDebug} />
			Record debug messages (also with <code>?debug=1</code> in the address)
		</label>
	</p>
	<p>
		<button class="secondary" onclick={copy}>Copy report</button>
		<button class="secondary" onclick={clearEntries}>Clear</button>
		<span role="status">{copied ? 'Copied.' : ''}</span>
	</p>
	{#if reportText}
		<p>
			<label>
				The browser does not allow access to the clipboard. Please copy the report here:
				<textarea
					class="report"
					readonly
					rows="8"
					value={reportText}
					onfocus={(event) => event.currentTarget.select()}></textarea>
			</label>
		</p>
	{/if}
	<table class="log">
		<thead><tr><th>Time</th><th>Level</th><th>Source</th><th>Message</th></tr></thead>
		<tbody>
			{#each entries.toReversed() as entry, i (i)}
				<tr class={entry.level}>
					<td>{entry.time.toLocaleTimeString()}</td>
					<td>{entry.level}</td>
					<td>{entry.logger}</td>
					<td>
						{entry.message}
						{#if entry.data !== undefined}<code>{JSON.stringify(entry.data)}</code>{/if}
					</td>
				</tr>
			{:else}
				<tr><td colspan="4" class="muted">No messages yet.</td></tr>
			{/each}
		</tbody>
	</table>
</main>

<style>
	dt {
		font-weight: 600;
	}
	dd {
		margin: 0 0 0.5rem;
	}
	.report {
		display: block;
		box-sizing: border-box;
		width: 100%;
		font-family: monospace;
		font-size: 0.85rem;
	}
	.log {
		font-size: 0.85rem;
	}
	.log code {
		display: block;
		color: var(--muted);
		word-break: break-all;
	}
	.warn td {
		background: var(--warn-bg);
	}
	.error td {
		background: var(--error-bg);
	}
</style>
