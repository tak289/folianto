import { chapters } from '../lib.js';

// A small book for the pocket with a wreath of laurel.
const laurel = Array.from({ length: 30 }, (_, i) => {
	const side = i % 2 ? 1 : -1;
	return `<path transform="rotate(${side * (20 + Math.floor(i / 2) * 10)} 100 100) translate(100 184) rotate(${side * (i % 4 < 2 ? -35 : -75)})" d="M0 0q9 -11 26 0q-17 11 -26 0"/>`;
}).join('');
export default {
	path: 'philosophy/marcus-aurelius-meditations.pdf',
	title: 'Meditations',
	author: 'Marcus Aurelius',
	language: 'en',
	fonts: ['eb-garamond/400', 'eb-garamond/400-italic', 'cinzel/400'],
	css: `
		@page { size: 110mm 170mm; margin: 15mm 13mm; @bottom-center { content: counter(page); font: 8pt Cinzel; color: #6b705c } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 9.6pt/1.42 'EB Garamond' } .cover { height: 170mm; background: #e9e5d8; text-align: center; display: flex; flex-direction: column; justify-content: center; align-items: center; break-after: page } .cover svg { width: 76mm } .cover h1 { font: 400 20pt Cinzel; margin-top: -47mm; padding-bottom: 42mm } .cover p { font: 400 11pt Cinzel; letter-spacing: .15em; text-indent: 0 }
		section + section { break-before: page } h2 { font: 400 15pt Cinzel; text-align: center; color: #6b705c; margin: 12mm 0 8mm } p { text-align: justify; margin-bottom: 1.6mm } b { font: 400 7pt Cinzel; color: #6b705c; padding-right: 1mm }`,
	body: `<div class="cover"><svg viewBox="0 0 200 200" fill="#6b705c">${laurel}</svg><h1>Meditations</h1><p>Marcus Aurelius</p></div>${chapters('meditations.txt').replace(/<p>([IVXL]+\.) /g, '<p><b>$1</b> ')}`
};
