import { chapters } from '../lib.js';

// A clear book of advice; its side notes stand in the margin.
export default {
	path: 'household/nightingale-notes-on-nursing.pdf',
	title: 'Notes on Nursing',
	author: 'Florence Nightingale',
	language: 'en',
	fonts: ['libre-baskerville/400', 'libre-baskerville/400-italic', 'source-sans-3/700'],
	css: `
		@page { size: 165mm 220mm; margin: 18mm 18mm 18mm 16mm; @bottom-right { content: counter(page); font: 700 9pt 'Source Sans 3'; color: #157a6e } } @page :first { margin: 0; @bottom-right { content: none } }
		body { font: 8.7pt/1.65 'Libre Baskerville' } .cover { height: 220mm; background: #157a6e; color: #fff; padding: 18mm; display: flex; flex-direction: column; justify-content: space-between; break-after: page } .cover h1 { font: 400 38pt/1.1 'Libre Baskerville' } .cover p { font: 700 14pt 'Source Sans 3'; text-indent: 0; text-align: left } .cover svg { height: 84mm }
		section { padding-left: 36mm } section + section { break-before: page } h2 { font: 700 16pt/1.25 'Source Sans 3'; color: #157a6e; margin: 0 0 7mm -36mm } p { text-align: justify; margin-bottom: 2mm } aside { float: left; clear: left; width: 31mm; margin: .5mm 0 2mm -36mm; font: 700 7.6pt/1.35 'Source Sans 3'; color: #157a6e; text-align: right; hyphens: none } .inset { margin-left: 6mm; font-size: 8pt } .table { font-size: 6pt }`,
	body: `<div class="cover"><h1>Notes on Nursing</h1><svg viewBox="0 0 160 120" fill="#f6d06f"><path d="M78 10q16 20 7 31q-8 8 -16 0q-7 -11 9 -31" fill="#fff3c4"/><path d="M62 44h32l6 12H56z"/><path d="M20 62h104q-6 34 -40 38H62q-32 -4 -42 -38z"/><path d="M124 66q28 -10 26 10q-4 18 -34 14" fill="none" stroke="#f6d06f" stroke-width="6"/><path d="M52 104h44v8H52z"/></svg><p>What it is, and what it is not<br>Florence Nightingale</p></div>${chapters('notes-on-nursing.txt')}`
};
