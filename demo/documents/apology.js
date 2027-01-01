import { chapters } from '../lib.js';

// A speech in the colours of a Greek vase.
const meander = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 20"><path d="M0 18H26V3H7V13H18V8" fill="none" stroke="#b5502b" stroke-width="2.4"/><path d="M26 18H30" stroke="#b5502b" stroke-width="2.4"/></svg>';
export default {
	path: 'philosophy/plato-apology.pdf',
	title: 'Apology of Socrates',
	author: 'Plato',
	language: 'en',
	fonts: ['gfs-didot/400', 'alegreya/400', 'alegreya/400-italic'],
	css: `
		@page { size: 150mm 220mm; margin: 24mm 20mm; background: #fbf1e6; @bottom-center { content: counter(page); font: 10pt 'GFS Didot'; color: #b5502b } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 11pt/1.5 Alegreya; color: #24150d } .cover { height: 220mm; background: url('data:image/svg+xml,${encodeURIComponent(meander)}') 0 14mm / 15mm 10mm repeat-x, url('data:image/svg+xml,${encodeURIComponent(meander)}') 0 196mm / 15mm 10mm repeat-x, #1a1210; color: #e08a4f; break-after: page; text-align: center; padding-top: 72mm } .cover h1 { font: 46pt/1.1 'GFS Didot' } .cover p { font: 19pt 'GFS Didot'; margin-top: 8mm; text-indent: 0; text-align: center }
		p { text-align: justify; text-indent: 5mm } section > p:first-child { text-indent: 0 } section > p:first-child::first-letter { font: 46pt/.8 'GFS Didot'; color: #b5502b; float: left; padding-right: 2mm }`,
	body: `<div class="cover"><h1>Apology</h1><p>Ἀπολογία Σωκράτους</p><p>Plato</p></div>${chapters('apology.txt')}`
};
