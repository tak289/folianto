import { chapters, inline } from '../lib.js';

// A Renaissance book in red and gold.
const title = (heading) => {
	const [number, ...name] = heading.split('. ');
	return `<div class="number">${number}</div><h2>${inline(name.join('. '))}</h2>`;
};
export default {
	path: 'history/machiavelli-the-prince.pdf',
	title: 'The Prince',
	author: 'Niccolò Machiavelli',
	language: 'en',
	fonts: ['spectral/400', 'spectral/400-italic', 'spectral/600', 'cinzel/700'],
	css: `
		@page { size: 140mm 216mm; margin: 20mm 19mm; @bottom-center { content: counter(page, upper-roman); font: 8pt Cinzel; color: #8c1c13 } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 9.6pt/1.55 Spectral } .cover { height: 216mm; background: #8c1c13; color: #e9c46a; text-align: center; padding: 24mm 14mm; display: flex; flex-direction: column; justify-content: space-between; align-items: center; outline: .6mm solid #e9c46a; outline-offset: -8mm; break-after: page } .cover h1 { font: 700 36pt/1.1 Cinzel } .cover p { font: 700 12pt Cinzel } .cover svg { height: 75mm }
		section + section { break-before: page } .number { font: 700 30pt Cinzel; color: #8c1c13; text-align: center; margin: 8mm 0 3mm } h2 { font: 600 11pt/1.5 Spectral; text-align: center; letter-spacing: .06em; margin: 0 6mm 8mm; color: #8c1c13 } p { text-align: justify; text-indent: 4mm } h2 + p { text-indent: 0 } .inset { text-indent: 0; margin: 3mm 8mm; font-style: italic; text-align: left }`,
	body: `<div class="cover"><p>Niccolò Machiavelli</p><svg viewBox="0 0 120 150" fill="#e9c46a"><path d="M10 40h100v45q0 40 -50 62q-50 -22 -50 -62z" fill="none" stroke="#e9c46a" stroke-width="3"/><path d="M28 32l-8 -24l20 12l20 -18l20 18l20 -12l-8 24z"/><circle cx="60" cy="60" r="9"/><circle cx="32" cy="74" r="9"/><circle cx="88" cy="74" r="9"/><circle cx="38" cy="103" r="9"/><circle cx="82" cy="103" r="9"/><circle cx="60" cy="123" r="9"/></svg><h1>The Prince</h1></div>${chapters('the-prince.txt', title)}`
};
