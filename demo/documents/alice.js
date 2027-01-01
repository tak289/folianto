import { blocks, inline, readText, sections } from '../lib.js';

// A playful children's book; the tale of the mouse is set in the shape of its tail.
const COLOURS = ['#e4572e', '#17bebb', '#7b4fa3'];
function tail(text) {
	const words = text.replace(/\s+/g, ' ').trim().split(' ');
	const lines = [];
	for (let i = 0; i < words.length; i += 3) lines.push(words.slice(i, i + 3).join(' '));
	return `<div class="tail">${lines.map((line, i) => `<div style="margin-left:${38 + 30 * Math.sin(i / 2.6)}mm;font-size:${14 - i * 0.33}pt">${inline(line)}</div>`).join('')}</div>`;
}
const block = (text) => (/^\s*“Fury said/.test(text) ? tail(text) : /^ {3,}/.test(text) && text.includes('\n') ? `<p class="verse">${text.split('\n').map((line) => inline(line.trim())).join('<br>')}</p>` : `<p>${inline(text.replace(/\s+/g, ' ').trim())}</p>`);
const rabbit = `<svg viewBox="0 0 100 130"><g fill="#fff" stroke="#333" stroke-width="2"><ellipse cx="38" cy="28" rx="8" ry="26"/><ellipse cx="62" cy="28" rx="8" ry="26" transform="rotate(12 62 28)"/><circle cx="50" cy="68" r="22"/><path d="M28 128q0 -40 22 -40t22 40z" fill="#17bebb"/><circle cx="62" cy="108" r="9" fill="#ffd166"/><path d="M62 108v-6M62 108h4"/></g><circle cx="43" cy="65" r="2.5"/><circle cx="58" cy="65" r="2.5"/><path d="M47 75q3 4 6 0" fill="none" stroke="#333" stroke-width="2"/></svg>`;
export default {
	path: 'literature/alice-in-wonderland-chapters-1-3.pdf',
	title: 'Alice’s Adventures in Wonderland, Chapters I–III',
	author: 'Lewis Carroll',
	language: 'en',
	fonts: ['emilys-candy/400', 'andika/400', 'andika/400-italic'],
	css: `
		@page { size: 200mm 200mm; margin: 18mm 24mm; background: #fffbe9; @bottom-center { content: '✿ ' counter(page) ' ✿'; font: 11pt Andika; color: #e4572e } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 12pt/1.6 Andika; hyphens: none } .cover { height: 200mm; background: repeating-conic-gradient(#17bebb 0 15deg, #76e0dd 0 30deg); text-align: center; padding: 16mm; break-after: page } .cover h1 { font: 42pt/1.1 'Emilys Candy'; background: #fffbe9; border-radius: 50%; padding: 14mm 8mm; color: #e4572e } .cover svg { height: 90mm }
		section { break-before: page } section:first-of-type { break-before: auto } h2 { font: 27pt/1.2 'Emilys Candy' } h3 { font: 15pt 'Emilys Candy' } p { margin: 2.5mm 0 } .verse { text-align: center; font-style: italic; color: #7b4fa3 } .tail { break-inside: avoid; line-height: 1.45; color: #7b4fa3 }`,
	body: `<div class="cover"><h1>Alice’s Adventures in Wonderland</h1>${rabbit}</div>${sections(readText('alice-chapters-1-3.txt'), /^CHAPTER [IVX]+\.$/).map(({ heading, text }, i) => {
		const [title, ...rest] = text.split('\n');
		return `<section><h3 style="color:${COLOURS[i]}">${heading}</h3><h2 style="color:${COLOURS[i]}">${title}</h2>${blocks(`.\n\n${rest.join('\n')}`).slice(1).map(block).join('')}</section>`;
	}).join('')}`
};
