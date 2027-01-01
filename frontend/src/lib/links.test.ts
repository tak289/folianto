import { expect, test } from 'vitest';
import { withQuery } from './links.ts';

test('links carry the parameters that are set', () => {
	expect(withQuery('/document/', { id: 7, q: 'a&b', library: '' })).toBe(
		'/document/?id=7&q=a%26b'
	);
	expect(withQuery('/documents/', { library: '' })).toBe('/documents/');
});
