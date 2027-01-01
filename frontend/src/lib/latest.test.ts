import { expect, test } from 'vitest';
import { latestOnly } from './latest.ts';

test('only the answer to the newest request is wanted', () => {
	const begin = latestOnly();
	const first = begin();
	expect(first()).toBe(true);
	const second = begin();
	expect(first()).toBe(false);
	expect(second()).toBe(true);
});
