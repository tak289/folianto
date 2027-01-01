/** Helpers for the documents in documents/: text to HTML, and fonts. */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);

/** Text with the characters escaped that mean something in HTML. */
export function escape(text) {
	return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
}

/** One line of plain text as HTML; _words_ between underscores become italic. */
export function inline(text) {
	return escape(text).replace(/_([^_]+)_/g, '<em>$1</em>');
}

/** The blocks of a plain text, which are separated by empty lines. */
export function blocks(text) {
	return text
		.trim()
		.split(/\n\s*\n/)
		.map((block) => block.replace(/\s+$/gm, ''));
}

/** Plain text as paragraphs; lines within a paragraph are joined. */
export function paragraphs(text) {
	return blocks(text)
		.map((block) => `<p>${inline(block.split(/\s+/).join(' ').trim())}</p>`)
		.join('\n');
}

/** Plain text as stanzas; the lines stay as they are. */
export function stanzas(text) {
	return blocks(text)
		.map((block) => `<p class="stanza">${block.split('\n').map(inline).join('<br>')}</p>`)
		.join('\n');
}

/**
 * The text of a book as HTML. Indented blocks are set apart (class "inset", or "table" where
 * columns are aligned with spaces), [Sidenote: …] becomes an <aside>, and [1] a raised number.
 */
export function prose(text) {
	return blocks(text)
		.map((block) => {
			const html = inline(block).replace(/\[(\d+)\]/g, '<sup>$1</sup>');
			const note = /^\[Sidenote: ([^]*)\]$/.exec(html);
			if (note) return `<aside>${note[1]}</aside>`;
			const lines = html.split('\n');
			if (lines.some((line) => /\S {3,}\S/.test(line))) return `<pre class="table">${html}</pre>`;
			if (lines.every((line) => /^ {2,}/.test(line)))
				return `<p class="inset">${lines.map((line) => line.trim()).join(lines[0].length < 60 ? '<br>' : ' ')}</p>`;
			return `<p>${html.replace(/\s+/g, ' ').trim()}</p>`;
		})
		.join('\n');
}

/** The chapters of a book from texts/, whose headings start with "# ". */
export function chapters(name, title = (heading) => `<h2>${inline(heading)}</h2>`) {
	return sections(readText(name), /^# /)
		.map(({ heading, text }, i) => `<section>${heading ? title(heading.slice(2), i) : ''}${prose(text)}</section>`)
		.join('\n');
}

/** A file from texts/. */
export function readText(name) {
	return readFileSync(new URL(`texts/${name}`, import.meta.url), 'utf8');
}

/**
 * Split a text at the lines that match `heading`: [{ heading, text }]. What comes before the
 * first heading has the heading null, and is left out if it is empty.
 */
export function sections(text, heading) {
	const result = [{ heading: null, lines: [] }];
	for (const line of text.split('\n')) {
		if (heading.test(line.trim())) result.push({ heading: line.trim(), lines: [] });
		else result.at(-1).lines.push(line);
	}
	return result
		.map(({ heading, lines }) => ({ heading, text: lines.join('\n').trim() }))
		.filter((section) => section.heading !== null || section.text);
}

/** Stylesheets of fonts from Fontsource, e.g. 'eb-garamond/400'. */
export function fontLinks(fonts) {
	return fonts
		.map((font) => pathToFileURL(require.resolve(`@fontsource/${font}.css`)).href)
		.map((href) => `<link rel="stylesheet" href="${href}">`)
		.join('\n');
}

/** The complete HTML page of a document. */
export function page({ title, language, fonts, css, body }) {
	return `<!doctype html>
<html lang="${language}">
<head><meta charset="utf-8"><title>${escape(title ?? '')}</title>
${fontLinks(fonts)}
<style>* { box-sizing: border-box } body, h1, h2, h3, p { margin: 0 }
html { -webkit-print-color-adjust: exact; hyphens: auto }
${css}</style></head>
<body>${body}</body></html>`;
}
