<!--
	Administration: the libraries with their folders, groups and scans, and the form for them.
-->
<script lang="ts">
	import { api, call, type Group, type Library } from '#lib/api/client.ts';
	import type { Attempt } from '#lib/attempt.ts';
	import { formatDate } from '#lib/format.ts';

	interface Props {
		libraries: Library[];
		groups: Group[];
		attempt: Attempt;
	}

	let { libraries, groups, attempt }: Props = $props();

	// Library form (create or edit)
	let libraryEdit = $state<number | null>(null);
	let libraryName = $state('');
	let libraryDescription = $state('');
	let libraryFolders = $state('');
	let libraryGroups = $state<number[]>([]);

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
</script>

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
					<td data-label="Folders">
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
					<td data-label="Groups">
						{library.groups?.map((g) => g.name).join(', ') || '–'}
					</td>
					<td data-label="Documents">{library.document_count}</td>
					<td class="actions">
						<button class="secondary" onclick={() => scan(library)}> Scan </button>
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

<style>
	.problem {
		color: var(--danger);
	}
</style>
