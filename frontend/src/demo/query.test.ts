import { describe, expect, test } from 'vitest';
import { ftsQuery, tidySnippet } from './query.ts';

const none = (): string[] => [];

describe('ftsQuery', () => {
	test('needs all words, in any of their forms', () => {
		const forms = (word: string) => (word === 'house' ? ['house', 'houses'] : []);
		expect(ftsQuery('House garden', forms)).toBe(
			'(("House" OR "house" OR "houses") AND ("garden"))'
		);
	});

	test('keeps phrases together, also without the closing quotation mark', () => {
		expect(ftsQuery('"we the people"', none)).toBe('(("we the people"))');
		expect(ftsQuery('"we the', none)).toBe('(("we the"))');
	});

	test('knows or and exclusion', () => {
		expect(ftsQuery('a OR b -c -"d e"', none)).toBe(
			'(("a")) OR ((("b")) NOT (("c") OR ("d e")))'
		);
	});

	test('finds nothing without words to look for', () => {
		expect(ftsQuery('-a', none)).toBeNull();
		expect(ftsQuery(' "" * or', none)).toBeNull();
	});
});

test('tidySnippet joins lines and shortens dot leaders', () => {
	expect(tidySnippet('Chapter 1 . . . . . . 7\n\n next')).toBe('Chapter 1 … 7 next');
});
