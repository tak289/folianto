import { chapters } from '../lib.js';

// A plain modern edition with a wide margin.
export default {
	path: 'philosophy/kant-zum-ewigen-frieden.pdf',
	title: 'Zum ewigen Frieden',
	author: 'Immanuel Kant',
	language: 'de',
	fonts: ['inter/400', 'inter/600', 'inter/400-italic'],
	css: `
		@page { size: 148mm 210mm; margin: 18mm 14mm; @bottom-left { content: counter(page); font: 600 8pt Inter; color: #2a6fbb } } @page :first { margin: 0; @bottom-left { content: none } }
		body { font: 8.4pt/1.65 Inter; color: #1d2733 } .cover { height: 210mm; background: #dcecf9; padding: 16mm; display: flex; flex-direction: column; justify-content: space-between; break-after: page; color: #2a6fbb } .cover h1 { font: 600 34pt/1.1 Inter; letter-spacing: -.02em } .cover p { font-size: 13pt }
		section { padding-left: 30mm } section + section { break-before: page } h2 { font: 600 16pt/1.25 Inter; color: #2a6fbb; margin: 0 0 9mm -30mm } p { margin-bottom: 2.4mm; hyphens: auto } .inset { font-size: 7.4pt; margin-left: 6mm; color: #41576d } sup { color: #2a6fbb; line-height: 0 }`,
	body: `<div class="cover"><p>Immanuel Kant<br>1795</p><svg viewBox="0 0 200 120" fill="#fff"><path d="M20 62q34 -34 70 -10q10 -46 62 -48q-22 18 -26 48q18 -12 38 -4l16 8l-18 4q-10 36 -52 38q-26 0 -40 -14q-26 10 -50 -22z"/><path d="M176 58q10 12 20 10M182 62q-2 8 4 12M188 66q6 -4 8 -2" stroke="#4f9d69" stroke-width="2.5" fill="none"/><circle cx="160" cy="50" r="1.8" fill="#2a6fbb"/></svg><h1>Zum ewigen Frieden</h1></div>${chapters('zum-ewigen-frieden.txt')}`
};
