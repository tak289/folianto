// A slide deck in landscape format, about the time around the texts of the demo.
const SLIDES = [
	['title', 'A short history<br>of the book', 'From clay tablets to the PDF'],
	['number', '3000 BC', 'Clay tablets in Mesopotamia record grain, beer and sheep. The first libraries are archives.'],
	['number', 'c. 300 BC', 'The Library of Alexandria collects papyrus scrolls. A scroll has to be unrolled to find a passage.'],
	['number', '1st–4th c.', 'The codex replaces the scroll: pages can be turned, numbered and looked up.'],
	['number', 'c. 1450', 'Johannes Gutenberg prints with movable type in Mainz. Books become affordable.'],
	['bars', 'How you find a passage', [['Scroll', 15], ['Codex', 40], ['Printed index', 65], ['Full-text search', 100]]],
	['number', '1993', 'The Portable Document Format keeps the look of a page on every device.'],
	['title', 'Thank you', 'Questions?']
];
const render = {
	title: ([, title, sub]) => `<section class="title"><h1>${title}</h1><p>${sub}</p></section>`,
	number: ([, year, text]) => `<section><h2>${year}</h2><p>${text}</p></section>`,
	bars: ([, title, bars]) => `<section class="bars"><h1>${title}</h1><div>${bars.map(([name, size]) => `<div class="bar"><span>${name}</span><i style="width:${size * 1.9}mm"></i></div>`).join('')}</div><small>Comfort, estimated freely</small></section>`
};

export default {
	path: 'special/slides-history-of-the-book.pdf',
	title: 'A short history of the book',
	author: 'Folianto demo',
	language: 'en',
	fonts: ['space-grotesk/400', 'space-grotesk/700'],
	css: `
		@page { size: 320mm 180mm; margin: 0 } section { height: 180mm; padding: 22mm 26mm; break-after: page; display: flex; flex-direction: column; justify-content: center; background: #f6f5ff; color: #1b1464; font: 26pt/1.4 'Space Grotesk' }
		section:last-child { break-after: auto } .title { background: linear-gradient(120deg, #1b1464, #7b2ff7 60%, #f107a3); color: #fff } h1 { font: 700 58pt/1.05 'Space Grotesk'; margin-bottom: 8mm }
		h2 { font: 700 92pt/1.1 'Space Grotesk'; color: #f107a3 } .bars h1 { font-size: 40pt } .bar { display: flex; align-items: center; margin: 3mm 0 } .bar span { width: 78mm } .bar i { height: 13mm; background: linear-gradient(90deg, #7b2ff7, #f107a3) } small { font-size: 13pt; margin-top: 6mm }`,
	body: SLIDES.map((slide) => render[slide[0]](slide)).join('')
};
