/** Turns what people type into the search field into a query for SQLite's full-text index. */

export const MATCH_START = '\u0002';
export const MATCH_END = '\u0003';

const LEADERS = /(?:\s*[.·…_-]){4,}/g;

/** Put a snippet on one line and shorten dot leaders (tables of contents), as the server does. */
export function tidySnippet(snippet: string): string {
	return snippet.replace(LEADERS, ' … ').split(/\s+/).filter(Boolean).join(' ');
}

const quote = (text: string): string => `"${text.replaceAll('"', '""')}"`;
const hasWord = (text: string): boolean => /[\p{L}\p{N}]/u.test(text);

/**
 * The FTS5 expression for a query with words, "exact phrases", `or` and `-exclusion`; null if
 * nothing can be searched for. `forms` returns all forms of a word that occur in the documents.
 */
export function ftsQuery(query: string, forms: (word: string) => string[]): string | null {
	const branches: { wanted: string[]; excluded: string[] }[] = [{ wanted: [], excluded: [] }];
	for (const [token, minus, phrase, word] of query.matchAll(/(-?)(?:"([^"]*)"?|([^\s"]+))/g)) {
		if (token.toLowerCase() === 'or') {
			branches.push({ wanted: [], excluded: [] });
			continue;
		}
		const text = phrase ?? word;
		if (!hasWord(text)) continue;
		const terms = phrase === undefined ? [text, ...forms(text.toLowerCase())] : [text];
		const expression = `(${[...new Set(terms)].map(quote).join(' OR ')})`;
		const branch = branches[branches.length - 1];
		(minus ? branch.excluded : branch.wanted).push(expression);
	}
	const parts = branches
		.filter((branch) => branch.wanted.length > 0)
		.map(({ wanted, excluded }) => {
			const all = wanted.join(' AND ');
			return excluded.length > 0 ? `((${all}) NOT (${excluded.join(' OR ')}))` : `(${all})`;
		});
	return parts.length > 0 ? parts.join(' OR ') : null;
}
