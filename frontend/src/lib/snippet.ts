/**
 * Search snippets mark matched words with U+0002 (start) and U+0003 (end). Splitting them into
 * parts lets components render the marks without ever inserting HTML.
 */

export interface SnippetPart {
	text: string;
	match: boolean;
}

export const MATCH_START = '\u0002';
export const MATCH_END = '\u0003';

export function snippetParts(snippet: string): SnippetPart[] {
	const parts: SnippetPart[] = [];
	let match = false;
	let text = '';
	const flush = (): void => {
		if (text) parts.push({ text, match });
		text = '';
	};
	for (const char of snippet) {
		if (char === MATCH_START || char === MATCH_END) {
			flush();
			match = char === MATCH_START;
		} else {
			text += char;
		}
	}
	flush();
	return parts;
}

/** The words of a query worth highlighting in a document (no operators, no short words). */
export function queryTerms(query: string): string[] {
	const terms = query
		.toLowerCase()
		.split(/[\s"]+/)
		.filter((term) => term && !term.startsWith('-') && term !== 'or')
		.map((term) => term.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, ''))
		.filter((term) => term.length >= 3);
	return [...new Set(terms)];
}
