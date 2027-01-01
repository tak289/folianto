<script lang="ts">
	import { onDestroy, untrack } from 'svelte';
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api, call, type DocumentInfo, type Library } from '#lib/api/client.ts';
	import { latestOnly } from '#lib/latest.ts';
	import { withQuery } from '#lib/links.ts';
	import { session } from '#lib/session.svelte.ts';
	import Thumbnail from '#lib/Thumbnail.svelte';
	import { documentName, formatBytes } from '#lib/format.ts';

	const PAGE_SIZE = 100;
	const TYPING_MS = 300;
	const STATUSES = ['indexed', 'pending', 'failed'] as const;
	type Status = (typeof STATUSES)[number];
	let libraryId = $state(page.url.searchParams.get('library') ?? '');
	let filter = $state(page.url.searchParams.get('q') ?? '');
	let status = $state<Status | ''>(
		STATUSES.find((value) => value === page.url.searchParams.get('status')) ?? ''
	);
	let libraries = $state<Library[]>([]);
	let items = $state<DocumentInfo[]>([]);
	let total = $state(0);
	let error = $state('');
	let notice = $state('');
	let loading = $state(true);
	const begin = latestOnly();

	call(api.GET('/api/v1/libraries'))
		.then((data) => (libraries = data))
		.catch(
			(cause: unknown) => (error = cause instanceof Error ? cause.message : String(cause))
		);

	async function load(offset = 0): Promise<void> {
		const current = begin();
		loading = true;
		error = '';
		try {
			const result = await call(
				api.GET('/api/v1/documents', {
					params: {
						query: {
							library_id: libraryId ? Number(libraryId) : undefined,
							status: status || undefined,
							q: filter.trim() || undefined,
							offset,
							limit: PAGE_SIZE
						}
					}
				})
			);
			if (!current()) return;
			items = offset === 0 ? result.items : [...items, ...result.items];
			total = result.total;
		} catch (cause) {
			if (current()) error = cause instanceof Error ? cause.message : String(cause);
		} finally {
			if (current()) loading = false;
		}
	}

	$effect(() => {
		void [libraryId, status];
		untrack(() => void load());
	});

	let typing: ReturnType<typeof setTimeout> | undefined;
	function filterChanged(): void {
		clearTimeout(typing);
		typing = setTimeout(() => void load(), TYPING_MS);
	}
	onDestroy(() => clearTimeout(typing));

	function documentLink(doc: DocumentInfo): string {
		return withQuery(resolve('/document'), { id: doc.id, library: libraryId });
	}

	/** Ask the worker to index the failed documents of the selected libraries once more. */
	async function retryFailed(): Promise<void> {
		notice = error = '';
		try {
			for (const library of libraries) {
				if (libraryId && String(library.id) !== libraryId) continue;
				await call(
					api.POST('/api/v1/libraries/{library_id}/scan', {
						params: { path: { library_id: library.id }, query: { retry_failed: true } }
					})
				);
			}
			notice = 'The failed documents are being indexed again.';
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
		}
	}
</script>

<main>
	<h1>Documents</h1>
	<p class="filters">
		<input
			type="search"
			bind:value={filter}
			oninput={filterChanged}
			maxlength="200"
			placeholder="Title, author or path"
			aria-label="Title, author or path"
		/>
		<select bind:value={libraryId} aria-label="Library">
			<option value="">All libraries</option>
			{#each libraries as library (library.id)}
				<option value={String(library.id)}>
					{library.name} ({library.document_count})
				</option>
			{/each}
		</select>
		<select bind:value={status} aria-label="Status">
			<option value="">Any status</option>
			{#each STATUSES as value (value)}<option {value}>{value}</option>{/each}
		</select>
		<span class="muted" role="status">
			{loading ? 'Loading…' : `${total} ${total === 1 ? 'document' : 'documents'}`}
		</span>
		{#if status === 'failed' && total > 0 && session.user?.is_admin}
			<button class="secondary" onclick={retryFailed}>Try again</button>
		{/if}
	</p>
	{#if error}<p role="alert">{error}</p>{/if}
	{#if notice}<p role="status">{notice}</p>{/if}
	<table>
		<thead>
			<tr><th>Document</th><th>Library</th><th>Pages</th><th>Size</th><th>Status</th></tr>
		</thead>
		<tbody>
			{#each items as doc (doc.id)}
				<tr>
					<td class="document">
						<Thumbnail documentId={doc.id} width={40} />
						<div>
							<a href={documentLink(doc)}>{documentName(doc)}</a>
							<div class="muted small">{doc.path}</div>
						</div>
					</td>
					<td data-label="Library">{doc.library_name}</td>
					<td data-label="Pages">{doc.page_count ?? '–'}</td>
					<td data-label="Size">{formatBytes(doc.size)}</td>
					<td data-label="Status">
						{doc.status}{#if doc.needs_ocr}, needs OCR{/if}
						{#if doc.error}<div class="error small">{doc.error}</div>{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
	{#if items.length < total}
		<p><button class="secondary" onclick={() => load(items.length)}>More</button></p>
	{/if}
</main>

<style>
	.document {
		display: flex;
		gap: 0.7rem;
		align-items: flex-start;
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.6rem;
	}
	.filters input {
		flex: 1;
		min-width: 12rem;
	}
	.filters select {
		max-width: 100%;
	}
	.small {
		font-size: 0.8rem;
	}
	.error {
		color: var(--danger);
		max-width: 20rem;
		overflow-wrap: anywhere;
	}
</style>
