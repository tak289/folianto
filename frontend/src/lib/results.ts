/** Search results, as shown on the start page. */

import type { SearchHit } from './api/client.ts';

export interface DocumentHits {
	document: SearchHit['document'];
	hits: SearchHit[];
}

/**
 * Add the next part of a result. A page is shown once, even if the documents changed between
 * the two requests and the server counted it twice.
 */
export function addHits(shown: SearchHit[], next: SearchHit[]): SearchHit[] {
	const key = (hit: SearchHit) => `${hit.document.id}/${hit.page}`;
	const known = new Set(shown.map(key));
	return [...shown, ...next.filter((hit) => !known.has(key(hit)))];
}

/** The hits by document, in the order of each document's best hit. */
export function groupHits(hits: SearchHit[]): DocumentHits[] {
	const groups = new Map<number, DocumentHits>();
	for (const hit of hits) {
		const group = groups.get(hit.document.id);
		if (group) group.hits.push(hit);
		else groups.set(hit.document.id, { document: hit.document, hits: [hit] });
	}
	return [...groups.values()];
}
