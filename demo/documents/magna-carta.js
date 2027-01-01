import { blocks, inline, readText } from '../lib.js';

// A medieval manuscript with coloured initials and a border of leaves.
const leaf = (x, y, turn, colour) => `<path transform="translate(${x} ${y}) rotate(${turn})" d="M0 0C4 -5 10 -5 13 0C10 5 4 5 0 0Z" fill="${colour}"/>`;
const vine = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 560"><path d="M15 0${Array.from({ length: 14 }, (_, i) => `q${i % 2 ? -14 : 14} 20 0 40`).join('')}" fill="none" stroke="#7a5a1e" stroke-width="2"/>
	${Array.from({ length: 28 }, (_, i) => leaf(15 + (i % 4 < 2 ? 5 : -5), 12 + i * 20, i % 2 ? 150 : 25, ['#1f4f8b', '#a3201d', '#b8892b', '#2f6b3a'][i % 4])).join('')}</svg>`;
const [opening, ...articles] = blocks(readText('magna-carta.txt')).map((block) => inline(block.replace(/^\d+\. /, '').replace(/\s+/g, ' ')));
export default {
	path: 'history/magna-carta.pdf',
	title: 'Magna Carta',
	author: 'King John of England',
	language: 'en',
	fonts: ['texturina/400', 'texturina/700', 'unifrakturcook/700'],
	css: `
		@page { size: 210mm 280mm; margin: 0 } body { font: 11pt/1.5 Texturina; color: #2c1a0b }
		main { padding: 20mm 20mm 20mm 34mm; background: url('data:image/svg+xml,${encodeURIComponent(vine)}') 12mm 15mm / 14mm 250mm no-repeat #f3e6c8; min-height: 280mm; -webkit-box-decoration-break: clone; box-decoration-break: clone }
		h1 { font: 700 42pt/1.1 UnifrakturCook; color: #a3201d; margin-bottom: 7mm } p { text-align: justify; margin-bottom: 2.5mm }
		.opening::first-letter { font: 700 62pt/.75 UnifrakturCook; color: #fff; background: #1f4f8b; float: left; padding: 3mm 4mm; margin: 1mm 3mm 0 0; outline: .8mm solid #b8892b } .number { font: 700 13pt UnifrakturCook; color: #a3201d; padding-right: 1.5mm } p:nth-of-type(even) .number { color: #1f4f8b }`,
	body: `<main><h1>Magna Carta</h1><p class="opening">${opening}</p>${articles.map((text, i) => `<p><span class="number">${i + 1}.</span>${text}</p>`).join('')}</main>`
};
