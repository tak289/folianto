import { inline, paragraphs, readText, sections } from '../lib.js';

// The very long document: a complete Victorian book with a table of contents.
const chapters = sections(readText('origin-of-species.txt'), /^# /).map(({ heading, text }) => {
	const [title, ...rest] = text.split(/\n\s*\n/);
	const number = heading.slice(2).replace(/\.$/, '');
	return number === 'INTRODUCTION' ? { number, title: '', text } : { number, title: title.replace(/\s+/g, ' ').replace(/\.$/, ''), text: rest.join('\n\n') };
});
export default {
	path: 'science/darwin-origin-of-species.pdf',
	title: 'On the Origin of Species',
	author: 'Charles Darwin',
	language: 'en',
	fonts: ['libre-caslon-text/400', 'libre-caslon-text/400-italic', 'libre-caslon-text/700'],
	css: `
		@page { size: 127mm 203mm; margin: 20mm 15mm 17mm; @bottom-center { content: counter(page); font: 8pt 'Libre Caslon Text' } }
		@page front { margin: 0; @bottom-center { content: none } }
		body { font: 8.6pt/1.5 'Libre Caslon Text' } .front { page: front; height: 203mm; padding: 24mm 14mm; text-align: center; background: #1f4a35; color: #e3c98b; display: flex; flex-direction: column; justify-content: space-between; border: 5mm solid #1f4a35; outline: .5mm solid #e3c98b; outline-offset: -9mm }
		.front h1 { font: 400 25pt/1.3 'Libre Caslon Text' } section { break-before: page } h2 { font: 400 13pt 'Libre Caslon Text'; text-align: center; letter-spacing: .12em; margin: 16mm 0 3mm } h3 { font: italic 400 10pt/1.4 'Libre Caslon Text'; text-align: center; margin-bottom: 7mm }
		p { text-align: justify; text-indent: 4mm; orphans: 2; widows: 2 } .contents { break-before: page } .contents p { text-indent: 0; display: flex; justify-content: space-between; margin: 2.5mm 0 } .contents a { color: inherit; text-decoration: none }`,
	body: `<div class="front"><div><h1>ON<br>THE ORIGIN<br>OF SPECIES</h1><p style="text-align:center">BY MEANS OF NATURAL SELECTION</p></div><p style="text-align:center">CHARLES DARWIN, M.A.</p><p style="text-align:center">1859</p></div>
		<div class="contents"><h2>CONTENTS</h2>${chapters.map(({ number, title }, i) => `<p><a href="#c${i}">${number}${title && ` – ${inline(title)}`}</a></p>`).join('')}</div>
		${chapters.map(({ number, title, text }, i) => `<section id="c${i}"><h2>${number}</h2>${title && `<h3>${inline(title)}</h3>`}${paragraphs(text)}</section>`).join('')}`
};
