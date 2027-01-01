<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api, call, type Library, type SearchHit } from '#lib/api/client.ts';
	import { documentName } from '#lib/format.ts';
	import { latestOnly } from '#lib/latest.ts';
	import { withQuery } from '#lib/links.ts';
	import { getLogger } from '#lib/logger.ts';
	import { addHits, groupHits } from '#lib/results.ts';
	import { snippetParts } from '#lib/snippet.ts';
	import Thumbnail from '#lib/Thumbnail.svelte';

	const log = getLogger('search');
	const PAGE_SIZE = 50;

	let query = $state(page.url.searchParams.get('q') ?? '');
	let libraryId = $state(page.url.searchParams.get('library') ?? '');
	let libraries = $state<Library[]>([]);
	let hits = $state<SearchHit[]>([]);
	let searched = $state('');
	let error = $state('');
	let busy = $state(false);
	let more = $state(false);

	// What the results on the page were searched with. The form may say something else by now.
	let search = { q: '', library: '' };
	let received = 0;
	const begin = latestOnly();

	const groups = $derived(groupHits(hits));

	void call(api.GET('/api/v1/libraries')).then((data) => (libraries = data));

	function start(): void {
		const q = query.trim();
		if (!q) return;
		search = { q, library: libraryId };
		void load(0);
	}

	async function load(offset: number): Promise<void> {
		const { q, library } = search;
		const current = begin();
		busy = true;
		error = '';
		try {
			const started = performance.now();
			const result = await call(
				api.GET('/api/v1/search', {
					params: {
						query: {
							q,
							library_id: library ? Number(library) : undefined,
							offset,
							limit: PAGE_SIZE
						}
					}
				})
			);
			if (!current()) return;
			hits = addHits(offset === 0 ? [] : hits, result.hits);
			received = offset + result.hits.length;
			more = result.hits.length === PAGE_SIZE;
			searched = q;
			log.debug('search done', {
				q,
				hits: result.hits.length,
				ms: Math.round(performance.now() - started)
			});
		} catch (cause) {
			if (current()) error = cause instanceof Error ? cause.message : String(cause);
		} finally {
			if (current()) busy = false;
		}
	}

	function submit(event: SubmitEvent): void {
		event.preventDefault();
		const params = new URLSearchParams(
			libraryId ? { q: query.trim(), library: libraryId } : { q: query.trim() }
		);
		void goto(`?${params}`, { replace: true, shallow: true });
		start();
	}

	function documentLink(hit: SearchHit): string {
		return withQuery(resolve('/document'), {
			id: hit.document.id,
			page: hit.page,
			q: searched,
			library: search.library
		});
	}

	if (page.url.searchParams.get('q')) start();
</script>

<main>
	<form class="search" onsubmit={submit} role="search">
		<!-- svelte-ignore a11y_autofocus -->
		<input
			type="search"
			bind:value={query}
			placeholder="Search the documents…"
			aria-label="Search terms"
			autofocus
		/>
		<select bind:value={libraryId} aria-label="Library">
			<option value="">All libraries</option>
			{#each libraries as library (library.id)}
				<option value={String(library.id)}>{library.name}</option>
			{/each}
		</select>
		<button disabled={busy}>Search</button>
	</form>
	<p class="muted hint">
		Words are found in all their forms. Use <code>"exact phrase"</code>, <code>or</code> and
		<code>-exclude</code>.
	</p>

	{#if error}<p role="alert">{error}</p>{/if}

	<!-- Read out by screen readers when it changes. -->
	<p role="status" class="muted">
		{#if busy}
			Searching…
		{:else if searched && !error}
			{#if hits.length === 0}
				No pages contain “{searched}”.
			{:else}
				{hits.length}{more ? ' or more' : ''}
				{hits.length === 1 ? 'page' : 'pages'} in {groups.length}
				{groups.length === 1 ? 'document' : 'documents'}
			{/if}
		{/if}
	</p>

	<ol class="results">
		{#each groups as group (group.document.id)}
			<li>
				<a
					href={documentLink(group.hits[0])}
					class="cover"
					tabindex="-1"
					aria-hidden="true"
				>
					<Thumbnail documentId={group.document.id} />
				</a>
				<div class="body">
					<h2>
						<a href={documentLink(group.hits[0])}>{documentName(group.document)}</a>
					</h2>
					<p class="muted path">
						{group.document.library_name} · {group.document.path}
						{#if group.document.page_count}· {group.document.page_count} pages{/if}
					</p>
					{#each group.hits as hit (hit.page)}
						<a class="hit" href={documentLink(hit)}>
							<span class="page">p. {hit.page}</span>
							<span>
								{#each snippetParts(hit.snippet) as part, i (i)}{#if part.match}<mark>
											{part.text}
										</mark>{:else}{part.text}{/if}{/each}
								{#if hit.match === 'semantic'}
									<span
										class="related"
										title="Found by meaning, not by its words"
									>
										related
									</span>
								{/if}
							</span>
						</a>
					{/each}
				</div>
			</li>
		{/each}
	</ol>
	{#if more}
		<button class="secondary" disabled={busy} onclick={() => load(received)}>
			More results
		</button>
	{/if}
</main>

<style>
	.search {
		display: flex;
		gap: 0.5rem;
	}
	.search input {
		flex: 1;
		font-size: 1.1rem;
	}
	.hint {
		font-size: 0.85rem;
		margin-top: 0.4rem;
	}
	.results {
		list-style: none;
		padding: 0;
	}
	.results > li {
		margin: 1.4rem 0;
		display: flex;
		gap: 1rem;
		align-items: flex-start;
	}
	.body {
		flex: 1;
		min-width: 0;
	}
	h2 {
		font-size: 1.1rem;
		margin: 0;
	}
	.path {
		margin: 0.1rem 0 0.4rem;
		font-size: 0.85rem;
	}
	.hit {
		display: flex;
		gap: 0.7rem;
		color: inherit;
		text-decoration: none;
		padding: 0.3rem 0.4rem;
		border-radius: 4px;
		line-height: 1.4;
	}
	.hit:hover {
		background: var(--accent-light);
	}
	.related {
		font-size: 0.75rem;
		color: var(--muted);
		border: 1px solid var(--border);
		border-radius: 3px;
		padding: 0 0.3rem;
		margin-left: 0.3rem;
		white-space: nowrap;
	}
	.page {
		flex: none;
		width: 3.5rem;
		color: var(--accent);
		font-variant-numeric: tabular-nums;
	}
	@media (max-width: 40rem) {
		.search {
			flex-wrap: wrap;
		}
		.search input {
			flex: 1 0 100%;
			box-sizing: border-box;
		}
		.search select {
			flex: 1;
			min-width: 0;
		}
		.results > li {
			gap: 0.6rem;
		}
		.path {
			overflow-wrap: anywhere;
		}
		.hit {
			display: block;
			padding: 0.3rem 0;
		}
		.page {
			margin-right: 0.3rem;
		}
	}
</style>
