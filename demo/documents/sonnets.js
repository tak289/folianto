import { inline, readText, sections } from '../lib.js';

// A small book of poems with wide margins, one sonnet on each page.
const sonnets = sections(readText('sonnets.txt'), /^[IVXLC]+$/).filter(({ heading }) => heading);
const ornament = `<svg viewBox="0 0 120 12" fill="none" stroke="#8a6d3b"><path d="M0 6h40q10 -9 20 0q10 9 20 0h40"/><circle cx="60" cy="6" r="2" fill="#8a6d3b"/></svg>`;
export default {
	path: 'literature/shakespeare-sonnets.pdf',
	title: 'Sonnets',
	author: 'William Shakespeare',
	language: 'en',
	fonts: ['cormorant-garamond/400', 'cormorant-garamond/500-italic'],
	css: `
		@page { size: 105mm 148mm; margin: 0 } body { font: 11.5pt/1.5 'Cormorant Garamond'; color: #2b2320; hyphens: none } section { height: 148mm; padding: 15mm 11mm; break-after: page; display: flex; flex-direction: column; justify-content: center; background: #fffdf8 } section:last-child { break-after: auto }
		h2 { font: 500 italic 20pt 'Cormorant Garamond'; text-align: center; color: #8a6d3b; margin-bottom: 4mm } .couplet { padding-left: 6mm } svg { width: 40mm; margin: 5mm auto 0; display: block } .cover { text-align: center; background: #f1e9e4 } .cover h1 { font: 500 italic 40pt 'Cormorant Garamond' }`,
	body: `<section class="cover"><p>William Shakespeare</p><h1>Sonnets</h1>${ornament}</section>${sonnets.map(({ heading, text }) => `<section><h2>${heading}</h2><div>${text.split('\n').filter((line) => line.trim()).map((line) => `<div class="${/^\s/.test(line) ? 'couplet' : ''}">${inline(line.trim())}</div>`).join('')}</div>${ornament}</section>`).join('')}`
};
