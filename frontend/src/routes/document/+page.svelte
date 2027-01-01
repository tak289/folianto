<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api, call, fileUrl, type DocumentInfo } from '#lib/api/client.ts';
	import PdfViewer from '#lib/components/PdfViewer.svelte';
	import { documentName, formatBytes, formatDate } from '#lib/format.ts';
	import { withQuery } from '#lib/links.ts';
	import { queryTerms } from '#lib/snippet.ts';

	const id = Number(page.url.searchParams.get('id'));
	const startPage = Number(page.url.searchParams.get('page') ?? 1) || 1;
	const query = page.url.searchParams.get('q') ?? '';
	const library = page.url.searchParams.get('library') ?? '';
	const back = backLink();

	let current = $state(startPage);
	let pages = $state(0);
	let pageInput = $state(String(startPage));
	let viewer = $state<ReturnType<typeof PdfViewer>>();
	let showInfo = $state(false);

	const info: Promise<DocumentInfo> = call(
		api.GET('/api/v1/documents/{document_id}', { params: { path: { document_id: id } } })
	);

	/** Back to the search results or the list of documents, for the same library. */
	function backLink(): string {
		return withQuery(query ? resolve('/') : resolve('/documents'), { q: query, library });
	}

	function pageChanged(number: number, count: number): void {
		current = number;
		pages = count;
		pageInput = String(number);
		const url = new URL(location.href);
		url.searchParams.set('page', String(number));
		history.replaceState(history.state, '', url);
	}

	function jump(event: SubmitEvent): void {
		event.preventDefault();
		viewer?.goTo(Number(pageInput));
	}
</script>

<svelte:head>
	{#await info then doc}<title>{documentName(doc)} – Folianto</title>{/await}
</svelte:head>

<div class="document">
	{#await info}
		<p class="bar">Loading…</p>
	{:then doc}
		<div class="bar">
			<a href={back}>← Back</a>
			<strong class="title" title={doc.path}>{documentName(doc)}</strong>
			<form onsubmit={jump} class="pager">
				<button
					type="button"
					class="secondary"
					aria-label="Previous page"
					disabled={current <= 1}
					onclick={() => viewer?.goTo(current - 1)}
				>
					‹
				</button>
				<input bind:value={pageInput} aria-label="Page" size="4" />
				<span class="muted">/ {pages || doc.page_count || '?'}</span>
				<button
					type="button"
					class="secondary"
					aria-label="Next page"
					disabled={pages > 0 && current >= pages}
					onclick={() => viewer?.goTo(current + 1)}
				>
					›
				</button>
			</form>
			<button
				type="button"
				class="secondary"
				aria-label="Zoom out"
				onclick={() => viewer?.zoom(1 / 1.2)}
			>
				−
			</button>
			<button
				type="button"
				class="secondary"
				aria-label="Zoom in"
				onclick={() => viewer?.zoom(1.2)}
			>
				+
			</button>
			<button
				type="button"
				class="secondary"
				aria-expanded={showInfo}
				onclick={() => (showInfo = !showInfo)}
			>
				Info
			</button>
			<a href={fileUrl(doc.id)} download>Download</a>
		</div>
		{#if showInfo}
			<dl class="info">
				<dt>Library</dt>
				<dd>{doc.library_name}</dd>
				<dt>File</dt>
				<dd>{doc.path}</dd>
				<dt>Author</dt>
				<dd>{doc.author ?? '–'}</dd>
				<dt>Size</dt>
				<dd>{formatBytes(doc.size)}</dd>
				<dt>Modified</dt>
				<dd>{formatDate(doc.modified)}</dd>
				<dt>Language</dt>
				<dd>{doc.language ?? 'unknown'}</dd>
				<dt>Indexed</dt>
				<dd>
					{formatDate(doc.indexed_at)}{doc.text_source === 'ocr'
						? ' (text recognised by OCR)'
						: ''}{doc.needs_ocr ? ' (no text layer: needs OCR)' : ''}
				</dd>
			</dl>
		{/if}
		<PdfViewer
			bind:this={viewer}
			url={fileUrl(doc.id)}
			page={startPage}
			terms={queryTerms(query)}
			onpagechange={pageChanged}
		/>
	{:catch error}
		<p class="bar" role="alert">{error.message}</p>
	{/await}
</div>

<style>
	.document {
		flex: 1;
		display: flex;
		flex-direction: column;
		min-height: 0;
	}
	.bar {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		padding: 0.4rem 1rem;
		margin: 0;
		border-bottom: 1px solid var(--border);
		background: var(--surface);
	}
	.bar button {
		padding: 0.2rem 0.6rem;
	}
	.title {
		flex: 1;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.pager {
		display: flex;
		align-items: center;
		gap: 0.3rem;
	}
	.pager input {
		width: 3.5rem;
		text-align: center;
		padding: 0.2rem;
	}
	.info {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 0.2rem 1rem;
		margin: 0;
		padding: 0.6rem 1rem;
		background: var(--accent-light);
		font-size: 0.9rem;
	}
	.info dt {
		font-weight: 600;
	}
	.info dd {
		margin: 0;
		overflow-wrap: anywhere;
	}
	@media (max-width: 40rem) {
		.bar {
			flex-wrap: wrap;
			gap: 0.4rem;
			padding: 0.4rem 0.6rem;
		}
		/* The title is between the two links on the first line, the controls are on the second. */
		.title {
			flex: 1 0 calc(100% - 9.5rem);
			width: 0;
		}
		.bar button {
			order: 1;
			padding: 0.4rem 0.7rem;
		}
		.pager {
			order: 1;
			flex: 1;
			white-space: nowrap;
		}
		.pager button {
			order: 0;
		}
		.pager input {
			width: 2.5rem;
			padding: 0.4rem 0.2rem;
		}
	}
</style>
