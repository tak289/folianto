import { chapters } from '../lib.js';

// A loud edition in black and orange; each aphorism has its number in the margin.
export default {
	path: 'philosophy/nietzsche-goetzen-daemmerung.pdf',
	title: 'Götzen-Dämmerung',
	author: 'Friedrich Nietzsche',
	language: 'de',
	fonts: ['bebas-neue/400', 'bodoni-moda/400', 'bodoni-moda/400-italic'],
	css: `
		@page { size: 130mm 200mm; margin: 17mm 15mm 17mm 9mm; @bottom-right { content: counter(page); font: 13pt 'Bebas Neue'; color: #f25c05 } } @page :first { margin: 0; @bottom-right { content: none } }
		body { font: 9.2pt/1.52 'Bodoni Moda' } .cover { height: 200mm; background: #111; color: #f25c05; padding: 12mm; break-after: page; display: flex; flex-direction: column; justify-content: space-between } .cover h1 { font: 68pt/.86 'Bebas Neue' } .cover p { font: 20pt 'Bebas Neue'; color: #fff } .cover svg { height: 74mm }
		section { padding-left: 11mm } section + section { break-before: page } h2 { font: 30pt/1 'Bebas Neue'; color: #f25c05; border-bottom: 1.4mm solid #111; padding-bottom: 2mm; margin-bottom: 6mm } p { text-align: justify; margin-bottom: 1.5mm } h3 { font: 13pt 'Bebas Neue'; color: #f25c05; float: left; margin-left: -11mm; width: 9mm; text-align: right; break-after: avoid } .inset { text-align: right; font-style: italic }`,
	body: `<div class="cover"><p>Friedrich Nietzsche</p><svg viewBox="0 0 160 120"><g transform="rotate(-32 80 60)"><rect x="74" y="30" width="12" height="100" fill="#fff"/><rect x="40" y="8" width="80" height="30" fill="#f25c05"/></g><path d="M20 112l14 -12l-4 14zM44 116l18 -8l-8 10z" fill="#fff"/></svg><h1>Götzen-Dämmerung</h1><p>oder Wie man mit dem Hammer philosophirt</p></div>${chapters('goetzen-daemmerung.txt').replace(/<p>(\d+)\.<\/p>/g, '<h3>$1</h3>')}`
};
