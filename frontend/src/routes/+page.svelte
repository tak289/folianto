<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { api, call, type Library, type SearchHit } from '#lib/api/client.ts';
	import { documentName } from '#lib/format.ts';
	import { getLogger } from '#lib/logger.ts';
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

	const groups = $derived.by(() => {
		const byDocument: { document: SearchHit['document']; hits: SearchHit[] }[] = [];
		for (const hit of hits) {
			const group = byDocument.find((g) => g.document.id === hit.document.id);
			if (group) group.hits.push(hit);
			else byDocument.push({ document: hit.document, hits: [hit] });
		}
		return byDocument;
	});

	void call(api.GET('/api/v1/libraries')).then((data) => (libraries = data));

	async function run(offset = 0): Promise<void> {
		const q = query.trim();
		if (!q) return;
		busy = true;
		error = '';
		try {
			const started = performance.now();
			const result = await call(
				api.GET('/api/v1/search', {
					params: {
						query: {
							q,
							library_id: libraryId ? Number(libraryId) : undefined,
							offset,
							limit: PAGE_SIZE
						}
					}
				})
			);
			hits = offset === 0 ? result.hits : [...hits, ...result.hits];
			more = result.hits.length === PAGE_SIZE;
			searched = q;
			log.debug('search done', {
				q,
				hits: result.hits.length,
				ms: Math.round(performance.now() - started)
			});
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
		} finally {
			busy = false;
		}
	}

	function submit(event: SubmitEvent): void {
		event.preventDefault();
		const params = new URLSearchParams(
			libraryId ? { q: query.trim(), library: libraryId } : { q: query.trim() }
		);
		void goto(`?${params}`, { replace: true, shallow: true });
		void run();
	}

	function documentLink(hit: SearchHit): string {
		const params = new URLSearchParams({
			id: String(hit.document.id),
			page: String(hit.page),
			q: searched
		});
		return `${resolve('/document')}?${params}`;
	}

	if (page.url.searchParams.get('q')) void run();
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

	{#if searched && !busy && hits.length === 0 && !error}
		<p>No pages contain “{searched}”.</p>
	{/if}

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
		<button class="secondary" disabled={busy} onclick={() => run(hits.length)}>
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
</style>
