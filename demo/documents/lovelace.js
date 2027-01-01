import { readText } from '../lib.js';

// A technical report from a typewriter, with punched cards.
const card = Array.from({ length: 5 }, (_, row) => Array.from({ length: 24 }, (_, column) => `<rect x="${8 + column * 11}" y="${8 + row * 13}" width="5" height="8" fill="${(row * 7 + column * column * 3) % 5 < 2 ? '#3b3b3b' : 'none'}" stroke="#aaa" stroke-width=".5"/>`).join('')).join('');
export default {
	path: 'science/lovelace-notes-analytical-engine.pdf',
	title: 'Notes on the Analytical Engine',
	author: 'Ada Lovelace',
	language: 'en',
	fonts: ['special-elite/400', 'courier-prime/400', 'courier-prime/400-italic', 'courier-prime/700', 'stix-two-math/400'],
	css: `
		@page { size: letter; margin: 24mm 24mm 22mm 32mm; @top-right { content: 'REPORT No. 1843   PAGE ' counter(page); font: 9pt 'Special Elite' } }
		body { font: 10pt/1.6 'Courier Prime'; hyphens: none } math { font-family: 'STIX Two Math'; font-size: 11pt } .cover { height: 225mm; break-after: page; display: flex; flex-direction: column; justify-content: space-between; border: .6mm solid #333; padding: 14mm }
		.cover h1 { font: 400 27pt/1.3 'Special Elite' } .stamp { align-self: flex-end; border: 1mm solid #a33; color: #a33; font: 15pt 'Special Elite'; padding: 2mm 4mm; transform: rotate(-6deg) } svg { background: #f3e2b3; width: 100% }
		h2 { font: 400 15pt 'Special Elite'; text-decoration: underline; margin: 6mm 0 4mm; break-after: avoid } p { margin-bottom: 3mm }`,
	body: `<div class="cover"><div><p>TECHNICAL REPORT</p><h1>NOTES ON THE ANALYTICAL ENGINE</h1><p>by the translator of L. F. Menabrea’s memoir<br>Augusta Ada, Countess of Lovelace</p></div><div class="stamp">PUBLISHED 1843</div><svg viewBox="0 0 272 76">${card}</svg></div>${readText('lovelace-notes.html')}`
};
