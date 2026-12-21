<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api, call, type DocumentInfo, type Library } from '#lib/api/client.ts';
	import Thumbnail from '#lib/Thumbnail.svelte';
	import { documentName, formatBytes } from '#lib/format.ts';

	const PAGE_SIZE = 100;
	let libraryId = $state(page.url.searchParams.get('library') ?? '');
	let libraries = $state<Library[]>([]);
	let items = $state<DocumentInfo[]>([]);
	let total = $state(0);
	let error = $state('');

	void call(api.GET('/api/v1/libraries')).then((data) => (libraries = data));

	async function load(offset = 0): Promise<void> {
		try {
			const result = await call(
				api.GET('/api/v1/documents', {
					params: {
						query: {
							library_id: libraryId ? Number(libraryId) : undefined,
							offset,
							limit: PAGE_SIZE
						}
					}
				})
			);
			items = offset === 0 ? result.items : [...items, ...result.items];
			total = result.total;
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
		}
	}

	$effect(() => {
		void libraryId;
		void load();
	});
</script>

<main>
	<h1>Documents</h1>
	<p>
		<select bind:value={libraryId} aria-label="Library">
			<option value="">All libraries</option>
			{#each libraries as library (library.id)}
				<option value={String(library.id)}>
					{library.name} ({library.document_count})
				</option>
			{/each}
		</select>
		<span class="muted">{total} documents</span>
	</p>
	{#if error}<p role="alert">{error}</p>{/if}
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
							<a href={`${resolve('/document')}?id=${doc.id}`}>{documentName(doc)}</a>
							<div class="muted small">{doc.path}</div>
						</div>
					</td>
					<td>{doc.library_name}</td>
					<td>{doc.page_count ?? '–'}</td>
					<td>{formatBytes(doc.size)}</td>
					<td>
						{doc.status}{#if doc.needs_ocr}, needs OCR{/if}
						{#if doc.error}<div class="muted small" title={doc.error}>error</div>{/if}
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
	.small {
		font-size: 0.8rem;
	}
</style>
