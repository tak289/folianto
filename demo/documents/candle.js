import { chapters, inline } from '../lib.js';

// Lectures with a flame on a dark cover.
const title = (heading) => {
	const [lecture, ...topics] = heading.split('. ');
	return `<div class="lecture">${lecture}</div><h2>${inline(topics.join('. ')).replaceAll('—', ' — ')}</h2>`;
};
export default {
	path: 'science/faraday-chemical-history-of-a-candle.pdf',
	title: 'The Chemical History of a Candle',
	author: 'Michael Faraday',
	language: 'en',
	fonts: ['old-standard-tt/400', 'old-standard-tt/400-italic', 'old-standard-tt/700'],
	css: `
		@page { size: 135mm 205mm; margin: 18mm 16mm; @top-right { content: counter(page); font: 9pt 'Old Standard TT' } @top-left { content: 'The Chemical History of a Candle'; font: italic 9pt 'Old Standard TT' } } @page :first { margin: 0; @top-right { content: none } @top-left { content: none } }
		body { font: 9.8pt/1.45 'Old Standard TT' } .cover { height: 205mm; background: radial-gradient(circle at 50% 60%, #7a4a12, #1c1410 55%); color: #f8d99b; text-align: center; padding-top: 18mm; break-after: page } .cover h1 { font: 400 29pt/1.2 'Old Standard TT' } .cover p { font-size: 14pt; margin-top: 4mm; text-indent: 0; text-align: center } .cover svg { height: 104mm; margin-top: 8mm }
		section + section { break-before: page } .lecture { text-align: center; font-size: 17pt; letter-spacing: .15em; margin: 9mm 0 4mm } h2 { font: 400 8.6pt/1.5 'Old Standard TT'; text-align: center; margin-bottom: 7mm; hyphens: none } p { text-align: justify; text-indent: 4mm } h2 + p { text-indent: 0 }`,
	body: `<div class="cover"><h1>The Chemical History<br>of a Candle</h1><p>Six lectures by Michael Faraday</p><svg viewBox="0 0 80 170"><path d="M40 4q26 38 15 58q-15 20 -30 0q-11 -20 15 -58" fill="#ffb627"/><path d="M40 28q13 22 7 33q-7 9 -14 0q-6 -11 7 -33" fill="#fff3c4"/><path d="M40 58v20" stroke="#222" stroke-width="2"/><path d="M24 78q16 7 32 0v92H24z" fill="#f4ead2"/><path d="M24 78q-3 24 3 34v-30z" fill="#fff"/></svg></div>${chapters('candle.txt', title)}`
};
