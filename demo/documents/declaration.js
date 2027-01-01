import { paragraphs, readText } from '../lib.js';

// A parchment in the style of the engrossed copy.
const [preamble, ...rest] = readText('declaration-of-independence.txt').split('\n\n\n');
export default {
	path: 'history/declaration-of-independence.pdf',
	title: 'The Declaration of Independence',
	author: 'Thomas Jefferson et al.',
	language: 'en',
	fonts: ['im-fell-english/400', 'im-fell-english/400-italic', 'pinyon-script/400'],
	css: `
		@page { size: 250mm 320mm; margin: 0 }
		body { font: 12.5pt/1.5 'IM Fell English'; color: #3a2412 }
		main { min-height: 320mm; padding: 20mm 22mm;
			background: radial-gradient(ellipse at 40% 35%, #f8ecd0 30%, #ecd6a6 75%, #c9a468 110%);
			-webkit-box-decoration-break: clone; box-decoration-break: clone }
		.date { text-align: center; font: 24pt 'Pinyon Script' }
		h1 { text-align: center; font: 400 31pt/1.15 'Pinyon Script'; margin: 2mm 0 7mm }
		p { text-align: justify; margin-bottom: 2.5mm }
		.first::first-letter { font: 46pt/0.8 'Pinyon Script'; float: left; padding: 2mm 9mm 0 0 }
		.grievances p { padding-left: 8mm; text-indent: -8mm }
		.signers { columns: 4; margin-top: 6mm; font: 15pt/1.5 'Pinyon Script' }`,
	body: `<main><p class="date">In Congress, July 4, 1776</p>
		<h1>The unanimous Declaration of the thirteen united States of America</h1>
		<div>${paragraphs(preamble).replace('<p>', '<p class="first">')}</div>
		<div class="grievances">${paragraphs(rest[0])}</div>
		<div>${paragraphs(rest[1])}</div>
		<div class="signers">${rest[2].trim().split('\n').join('<br>')}</div></main>`
};
