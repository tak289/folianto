import { paragraphs, readText, sections } from '../lib.js';

// A modern paperback.
const legs = Array.from({ length: 6 }, (_, i) => `<path d="M${60 + i * 16} ${100 + (i % 2) * 2}l${(i - 2.5) * 9} -34l${(i - 2.5) * 6} 14M${60 + i * 16} 124l${(i - 2.5) * 9} 34l${(i - 2.5) * 6} -12"/>`).join('');
export default {
	path: 'literature/kafka-die-verwandlung.pdf',
	title: 'Die Verwandlung',
	author: 'Franz Kafka',
	language: 'de',
	fonts: ['josefin-sans/300', 'josefin-sans/700', 'libre-baskerville/400', 'libre-baskerville/400-italic'],
	css: `
		@page { size: 115mm 185mm; margin: 17mm 14mm 18mm; @bottom-right { content: counter(page); font: 8pt 'Josefin Sans' } } @page :first { margin: 0; @bottom-right { content: none } }
		body { font: 8.4pt/1.62 'Libre Baskerville' } .cover { height: 185mm; background: #ffd400; padding: 14mm 12mm; display: flex; flex-direction: column; justify-content: space-between; break-after: page } .cover h1 { font: 700 33pt/1 'Josefin Sans' } .cover p { font: 300 17pt 'Josefin Sans' } .cover svg { width: 100%; transform: rotate(-24deg) }
		section { break-before: page } section:first-of-type { break-before: auto } h2 { font: 300 40pt 'Josefin Sans'; margin: 12mm 0 8mm } section p { text-align: justify; text-indent: 4mm } section h2 + p { text-indent: 0 }`,
	body: `<div class="cover"><p>Franz Kafka</p><svg viewBox="0 20 200 190" fill="none" stroke="#111" stroke-width="4" stroke-linecap="round">${legs}<ellipse cx="100" cy="112" rx="58" ry="21" fill="#111"/><path d="M158 106q20 -12 24 -30M158 118q24 2 34 -10"/></svg><h1>Die Verwandlung</h1></div>
		${sections(readText('die-verwandlung.txt'), /^# /).map(({ heading, text }) => `<section><h2>${heading.slice(2, -1)}</h2>${paragraphs(text)}</section>`).join('')}`
};
