import { readText } from '../lib.js';

// A journal article in two columns, with formulas.
export default {
	path: 'science/einstein-elektrodynamik-bewegter-koerper-1905.pdf',
	title: 'Zur Elektrodynamik bewegter Körper',
	author: 'Albert Einstein',
	language: 'de',
	fonts: ['stix-two-text/400', 'stix-two-text/400-italic', 'stix-two-text/700', 'stix-two-math/400'],
	css: `
		@page { size: A4; margin: 20mm 16mm; @bottom-center { content: counter(page); font: 9pt 'STIX Two Text' } @top-right { content: 'A. Einstein'; font: italic 9pt 'STIX Two Text' } }
		body { font: 9.6pt/1.35 'STIX Two Text' } math { font-family: 'STIX Two Math' } header { text-align: center; margin-bottom: 7mm } .title { font: 700 20pt/1.3 'STIX Two Text' } .from { font-style: italic }
		main { columns: 2; column-gap: 7mm } h1 { font: 700 12pt 'STIX Two Text'; text-align: center; margin: 4mm 0 } h2 { font: 700 10pt/1.3 'STIX Two Text'; margin: 4mm 0 2mm; break-after: avoid } p { text-align: justify; text-indent: 3mm; margin-bottom: 1mm } p:has(> math:only-child) { text-indent: 0; margin: 2mm 0 }`,
	body: `<header><p class="from" style="text-align:center">Annalen der Physik 17 (1905)</p><div class="title">Zur Elektrodynamik bewegter Körper</div><p style="text-align:center">von A. Einstein</p><p style="text-align:center"><small>Einleitung und kinematischer Teil (§§ 1–5)</small></p></header><main>${readText('einstein-1905.html')}</main>`
};
