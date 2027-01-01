<!--
	Shows a PDF with PDF.js: pages render lazily while scrolling, text can be selected, and the
	search terms are highlighted. The file is fetched from the API with the session cookie.
-->
<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import * as pdfjs from 'pdfjs-dist';
	import type { PDFDocumentLoadingTask } from 'pdfjs-dist';
	import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
	import {
		EventBus,
		PDFFindController,
		PDFLinkService,
		PDFViewer
	} from 'pdfjs-dist/web/pdf_viewer.mjs';
	import 'pdfjs-dist/web/pdf_viewer.css';
	import { resolve } from '$app/paths';
	import { api } from '#lib/api/client.ts';
	import { getLogger } from '#lib/logger.ts';

	interface Props {
		url: string;
		page?: number;
		terms?: string[];
		onpagechange?: (page: number, pages: number) => void;
	}

	let { url, page = 1, terms = [], onpagechange }: Props = $props();

	const log = getLogger('pdf');
	pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;
	const pdfjsFolder = (name: string) => `${resolve('/')}pdfjs/${name}/`;

	let container: HTMLDivElement;
	let error = $state('');
	let loading = $state(true);
	let task: PDFDocumentLoadingTask | null = null;
	let viewer: PDFViewer | null = null;
	let linkService: PDFLinkService | null = null;
	let eventBus: EventBus | null = null;

	// Fit the page to the new width, for example after turning a phone, unless the visitor zoomed.
	const resizes = new ResizeObserver(() => {
		if (viewer?.pagesCount && viewer.currentScaleValue === 'page-width') {
			viewer.currentScaleValue = 'page-width';
		}
	});

	onMount(async () => {
		eventBus = new EventBus();
		linkService = new PDFLinkService({ eventBus });
		const findController = new PDFFindController({ eventBus, linkService });
		viewer = new PDFViewer({
			container,
			eventBus,
			linkService,
			findController,
			// Phones have no room to spare beside the page.
			removePageBorders: matchMedia('(max-width: 40rem)').matches
		});
		linkService.setViewer(viewer);

		eventBus.on('pagesinit', () => {
			if (!viewer) return;
			viewer.currentScaleValue = 'page-width';
			viewer.currentPageNumber = Math.min(Math.max(page, 1), viewer.pagesCount);
			if (terms.length > 0) {
				eventBus?.dispatch('find', {
					source: null,
					type: '',
					query: terms,
					caseSensitive: false,
					entireWord: false,
					highlightAll: true,
					findPrevious: false,
					matchDiacritics: false
				});
			}
		});
		eventBus.on('pagechanging', (event: { pageNumber: number }) => {
			onpagechange?.(event.pageNumber, viewer?.pagesCount ?? 0);
		});

		resizes.observe(container);

		try {
			const started = performance.now();
			task = pdfjs.getDocument({
				url,
				withCredentials: true,
				// Copied from pdfjs-dist by scripts/copy-pdfjs.js. Without the decoders in wasm/,
				// scans stored as JBIG2 or JPEG 2000 stay blank.
				wasmUrl: pdfjsFolder('wasm'),
				cMapUrl: pdfjsFolder('cmaps'),
				standardFontDataUrl: pdfjsFolder('standard_fonts')
			});
			const pdf = await task.promise;
			log.debug('document loaded', {
				pages: pdf.numPages,
				ms: Math.round(performance.now() - started)
			});
			viewer.setDocument(pdf);
			linkService.setDocument(pdf);
		} catch (cause) {
			error = cause instanceof Error ? cause.message : String(cause);
			log.error('cannot open document', cause);
			// PDF.js fetches the file itself. Ask the API too: if the session has ended, that leads
			// to the login page.
			if (cause instanceof pdfjs.ResponseException && cause.status === 401) {
				void api.GET('/api/v1/session');
			}
		} finally {
			loading = false;
		}
	});

	onDestroy(() => {
		resizes.disconnect();
		viewer?.cleanup();
		void task?.destroy();
	});

	/** Jump to a page (used by the page navigation of the document page). */
	export function goTo(target: number): void {
		if (viewer) viewer.currentPageNumber = target;
	}

	export function zoom(factor: number): void {
		if (viewer) viewer.currentScale = Math.min(Math.max(viewer.currentScale * factor, 0.25), 5);
	}
</script>

<div class="frame">
	{#if loading}<p class="status" role="status">Loading document…</p>{/if}
	{#if error}<p class="status" role="alert">The document cannot be shown: {error}</p>{/if}
	<div class="viewer-container" bind:this={container}>
		<div class="pdfViewer"></div>
	</div>
</div>

<style>
	.frame {
		position: relative;
		flex: 1;
		min-height: 0;
		background: var(--viewer-bg);
	}
	.viewer-container {
		position: absolute;
		inset: 0;
		overflow: auto;
	}
	.status {
		position: absolute;
		z-index: 1;
		top: 1rem;
		left: 50%;
		transform: translateX(-50%);
		background: var(--surface);
		padding: 0.5rem 1rem;
		border-radius: 4px;
	}
</style>
