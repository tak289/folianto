import { expect, test } from 'vitest';
import type { SearchHit } from './api/client.ts';
import { addHits, groupHits } from './results.ts';

function hit(id: number, page: number): SearchHit {
	return { document: { id }, page } as SearchHit;
}

test('a page is shown once', () => {
	const shown = [hit(1, 1), hit(1, 2)];
	expect(addHits(shown, [hit(1, 2), hit(2, 2)])).toEqual([hit(1, 1), hit(1, 2), hit(2, 2)]);
});

test('hits are grouped by document in the order of their best hit', () => {
	const groups = groupHits([hit(2, 5), hit(1, 1), hit(2, 1)]);
	expect(groups.map((group) => group.document.id)).toEqual([2, 1]);
	expect(groups[0].hits.map((found) => found.page)).toEqual([5, 1]);
});
