<script lang="ts">
	import { thumbnailUrl } from '#lib/format.ts';

	/** First-page thumbnail of a document; hidden when the document has none. */
	let { documentId, width = 60 }: { documentId: number; width?: number } = $props();
	let failed = $state(false);
</script>

{#if !failed}
	<img
		class="thumbnail"
		src={thumbnailUrl(documentId)}
		alt=""
		{width}
		loading="lazy"
		onerror={() => (failed = true)}
	/>
{:else}
	<span class="thumbnail placeholder" style:width="{width}px"></span>
{/if}

<style>
	.thumbnail {
		display: block;
		flex: none;
		border: 1px solid var(--border);
		border-radius: 3px;
		background: white;
		height: auto;
	}
	.placeholder {
		aspect-ratio: 1 / 1.414;
		background: var(--accent-light);
	}
</style>
