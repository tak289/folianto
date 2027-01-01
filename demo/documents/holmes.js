import { blocks, inline, readText } from '../lib.js';

// A Victorian newspaper in narrow columns.
const text = blocks(readText('scandal-in-bohemia.txt')).slice(1).map((block) => (/^\s*[IVX]+\.$/.test(block) ? `<h3>${block.trim()}</h3>` : `<p>${inline(block.replace(/\s+/g, ' ').trim())}</p>`)).join('\n');
export default {
	path: 'literature/sherlock-holmes-scandal-in-bohemia.pdf',
	title: 'A Scandal in Bohemia',
	author: 'Arthur Conan Doyle',
	language: 'en',
	fonts: ['unifrakturcook/700', 'old-standard-tt/400', 'old-standard-tt/400-italic', 'old-standard-tt/700'],
	css: `
		@page { size: 280mm 400mm; margin: 14mm; background: #f4f0e4; @bottom-center { content: 'Page ' counter(page); font: 9pt 'Old Standard TT' } } body { font: 10.4pt/1.34 'Old Standard TT' }
		.masthead { text-align: center; border-bottom: 1.2mm double; } .masthead h1 { font: 700 62pt/1.1 UnifrakturCook } .bar { display: flex; justify-content: space-between; border-top: .4mm solid; padding: 1.5mm 0 } .headline { text-align: center; padding: 6mm 0; border-bottom: .3mm solid; margin-bottom: 4mm } .headline h2 { font: 700 42pt/1.1 'Old Standard TT'; text-transform: uppercase } .headline p { font: italic 15pt 'Old Standard TT'; text-indent: 0; text-align: center }
		main { columns: 5; column-gap: 5mm; column-rule: .2mm solid #444 } p { text-align: justify; text-indent: 3mm } h3 { text-align: center; margin: 3mm 0; break-after: avoid } .advert { border: .8mm double; padding: 3mm; margin: 4mm 0; text-align: center; break-inside: avoid } .advert b { font-size: 16pt; display: block }`,
	body: `<div class="masthead"><h1>The Demo Gazette</h1><div class="bar"><span>London</span><span>A story by A. Conan Doyle, first printed in 1891</span><span>Price One Penny</span></div></div><div class="headline"><h2>A Scandal in Bohemia</h2><p>A king, a photograph and “the woman”: an adventure of Mr. Sherlock Holmes</p></div>
		<main><div class="advert"><b>LAMPS!</b>Brilliant light for reading. Ask for the Harbour Brand.</div>${text}<div class="advert"><b>VIOLIN STRINGS</b>for the thoughtful gentleman.</div></main>`
};
