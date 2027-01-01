import { chapters } from '../lib.js';

// A large book in two columns with Roman capitals.
const roman = (number) => ['', 'X', 'XX', 'XXX', 'XL'][Math.floor(number / 10)] + ['', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX'][number % 10];
export default {
	path: 'history/tacitus-germania.pdf',
	title: 'Die Germania',
	author: 'Cornelius Tacitus',
	language: 'de',
	fonts: ['cinzel/400', 'cinzel/700', 'eb-garamond/400', 'eb-garamond/400-italic'],
	css: `
		@page { size: 210mm 260mm; margin: 22mm 20mm; @bottom-center { content: counter(page); font: 10pt Cinzel } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 11pt/1.45 'EB Garamond' } .cover { height: 260mm; background: linear-gradient(135deg, #d9d4c7, #f3f0e6 30%, #c9c2b0 55%, #ebe7da); display: flex; flex-direction: column; justify-content: center; align-items: center; break-after: page; color: #4a3f2c } .cover h1 { font: 700 54pt Cinzel; text-shadow: .4mm .4mm 0 #fff; letter-spacing: .08em } .cover p { font: 400 18pt Cinzel; letter-spacing: .2em; text-indent: 0 } .cover hr { width: 110mm; border: 0; border-top: .6mm solid; margin: 9mm }
		main { columns: 2; column-gap: 9mm; column-rule: .2mm solid #b8ae95 } h2 { font: 700 17pt Cinzel; color: #8a6d3b; text-align: center; margin: 5mm 0 2mm; break-after: avoid } p { text-align: justify; text-indent: 4mm; orphans: 2; widows: 2 } h2 + p { text-indent: 0 }`,
	body: `<div class="cover"><p>P · Cornelius · Tacitus</p><hr><h1>Germania</h1><hr><p>De origine et situ Germanorum</p></div><main>${chapters('germania.txt', (number) => `<h2>${roman(Number(number))}</h2>`)}</main>`
};
