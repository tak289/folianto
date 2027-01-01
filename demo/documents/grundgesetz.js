import { blocks, inline, readText } from '../lib.js';

// A law gazette: two columns, no decoration.
const body = blocks(readText('grundgesetz-1949.txt'))
	.map((block) => {
		const [, level, text] = /^(#*) ?([^]*)$/.exec(block);
		return level ? `<h${level.length + 1}>${inline(text)}</h${level.length + 1}>` : `<p>${inline(text)}</p>`;
	})
	.join('\n');
export default {
	path: 'history/grundgesetz-1949.pdf',
	title: 'Grundgesetz für die Bundesrepublik Deutschland (Fassung vom 23. Mai 1949)',
	author: 'Parlamentarischer Rat',
	language: 'de',
	fonts: ['old-standard-tt/400', 'old-standard-tt/400-italic', 'old-standard-tt/700'],
	css: `
		@page { size: A4; margin: 24mm 18mm 18mm; @top-left { content: counter(page); font: 10pt 'Old Standard TT' } @top-center { content: 'Grundgesetz für die Bundesrepublik Deutschland'; font: 10pt 'Old Standard TT'; border-bottom: .2mm solid } }
		@page :first { margin-top: 16mm; @top-left { content: none } @top-center { content: none } }
		body { font: 10pt/1.32 'Old Standard TT' } .head { text-align: center; border-bottom: 1mm double; padding-bottom: 4mm; margin-bottom: 6mm } h1 { font: 700 34pt 'Old Standard TT'; letter-spacing: .06em }
		.issue { display: flex; justify-content: space-between; border-top: .3mm solid; margin-top: 3mm; padding-top: 1.5mm } .title { font: 700 17pt/1.3 'Old Standard TT'; margin-top: 5mm }
		main { columns: 2; column-gap: 8mm; column-rule: .2mm solid #777 } h2 { font: 700 11.5pt/1.3 'Old Standard TT'; text-align: center; margin: 4mm 0 2mm; break-after: avoid } h3 { font: 700 10pt 'Old Standard TT'; text-align: center; margin: 3mm 0 1mm; break-after: avoid } p { text-align: justify; text-indent: 4mm; margin-bottom: 1mm }`,
	body: `<div class="head"><h1>Grundgesetz</h1><div class="issue"><span>1949</span><span>Fassung vom 23. Mai 1949</span><span>Bonn</span></div><div class="title">für die Bundesrepublik Deutschland</div></div><main>${body}</main>`
};
