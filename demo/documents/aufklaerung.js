import { chapters } from '../lib.js';

// An essay in a magazine, with a quotation pulled out.
const html = chapters('aufklaerung.txt');
const half = html.indexOf('<p>', html.length / 2);
export default {
	path: 'philosophy/kant-was-ist-aufklaerung.pdf',
	title: 'Was ist Aufklärung?',
	author: 'Immanuel Kant',
	language: 'de',
	fonts: ['playfair-display/700', 'source-sans-3/400', 'source-sans-3/400-italic', 'source-sans-3/700'],
	css: `
		@page { size: 215mm 280mm; margin: 16mm; @bottom-right { content: 'Ideen · ' counter(page); font: 700 9pt 'Source Sans 3' } } body { font: 10.6pt/1.45 'Source Sans 3' }
		header { background: radial-gradient(circle at 78% 30%, #fff7c2, #ffd23f 22%, #f08a24 60%, #c44512); margin-bottom: 8mm; padding: 40mm 10mm 10mm; color: #2b0d02 } h1 { font: 700 55pt/1 'Playfair Display' } header p { font-size: 15pt; margin-top: 4mm } main { columns: 3; column-gap: 7mm } main p { text-align: justify; text-indent: 4mm } main section > p:first-child { text-indent: 0 } main section > p:first-child::first-letter { font: 700 52pt/.8 'Playfair Display'; float: left; color: #c44512; padding-right: 2mm }
		blockquote { margin: 6mm 0; padding: 5mm 0; border-block: 1mm solid #f08a24; font: 700 19pt/1.25 'Playfair Display'; column-span: all; text-align: center }`,
	body: `<header><h1>Was ist Aufklärung?</h1><p>Eine Antwort von Immanuel Kant, Königsberg 1784</p></header><main>${html.slice(0, half)}<blockquote>„Habe Mut, dich deines eigenen Verstandes zu bedienen!“</blockquote>${html.slice(half)}</main>`
};
