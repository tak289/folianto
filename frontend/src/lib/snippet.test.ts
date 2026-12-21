import { describe, expect, it } from 'vitest';
import { queryTerms, snippetParts } from './snippet';

describe('snippetParts', () => {
	it('splits a snippet into plain and matched text', () => {
		expect(snippetParts('Die \u0002Waschmaschine\u0003 und \u0002Trommel\u0003.')).toEqual([
			{ text: 'Die ', match: false },
			{ text: 'Waschmaschine', match: true },
			{ text: ' und ', match: false },
			{ text: 'Trommel', match: true },
			{ text: '.', match: false }
		]);
	});

	it('keeps markup as plain text', () => {
		expect(snippetParts('<b>x</b>')).toEqual([{ text: '<b>x</b>', match: false }]);
	});

	it('handles empty snippets', () => {
		expect(snippetParts('')).toEqual([]);
	});
});

describe('queryTerms', () => {
	it('drops operators, exclusions, punctuation and short words', () => {
		expect(queryTerms('"Coffee machine" or -tea to Akku-Pack, Akku-Pack')).toEqual([
			'coffee',
			'machine',
			'akku-pack'
		]);
	});
});
