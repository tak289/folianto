import { blocks, inline, readText, sections } from '../lib.js';

// A play in blackletter type with marginal page numbers.
const scene = (text) =>
	blocks(text)
		.map((block) => {
			const lines = block.split('\n').map((line) => line.trim());
			const speaker = /^[A-ZÄÖÜ][A-ZÄÖÜ .,()-]{2,}[.:]?$/.test(lines[0]) || /^[A-ZÄÖÜ]{3,}.*[.:]$/.test(lines[0]) ? `<b>${inline(lines.shift().replace(/[.:]$/, ''))}</b>` : '';
			return `<p>${speaker}${lines.map(inline).join('<br>')}</p>`;
		})
		.join('\n');
export default {
	path: 'literature/goethe-faust-1.pdf',
	title: 'Faust. Der Tragödie erster Teil',
	author: 'Johann Wolfgang von Goethe',
	language: 'de',
	fonts: ['unifrakturmaguntia/400', 'unifrakturcook/700'],
	css: `
		@page { size: 120mm 190mm; margin: 17mm 15mm; @bottom-center { content: '– ' counter(page) ' –'; font: 10pt UnifrakturMaguntia } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 11pt/1.35 UnifrakturMaguntia } .cover { height: 190mm; padding: 26mm 12mm; text-align: center; background: #fbf6e9; display: flex; flex-direction: column; justify-content: space-between; border: 3mm double #222; break-after: page }
		.cover h1 { font: 700 70pt/1 UnifrakturCook; color: #8b0000 } .cover p { font-size: 17pt } section { break-before: page } section:first-of-type { break-before: auto } h2 { font: 700 21pt UnifrakturCook; text-align: center; margin: 7mm 0 6mm } section p { margin-bottom: 2.5mm; break-inside: auto; orphans: 3 } b { display: block; font-weight: 400; text-align: center; letter-spacing: .12em; break-after: avoid }`,
	body: `<div class="cover"><p>Johann Wolfgang von Goethe</p><div><h1>Faust</h1><p>Der Tragödie erster Teil</p></div><p>1808</p></div>
		${sections(readText('faust-1.txt'), /^# /).map(({ heading, text }) => `<section><h2>${heading.slice(2)}</h2>${scene(text)}</section>`).join('')}`
};
